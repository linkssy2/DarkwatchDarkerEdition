// Included in VulkanBackend. Shade only the world pass. The existing "over"
// blend scales destination RGB by (1 - alpha) and preserves guest alpha.
static constexpr const char* kDarkwatchAoHlsl = R"(
cbuffer B : register(b1) {
    int4 bounds;          // inclusive first and last pixel of this player's view
    float2 unpackDepth;
    float2 pixelToView;   // pixel size in view space at z = 1
};
Texture2D<float> depthMap : register(t0);
float4 vs(uint id : SV_VertexID) : SV_Position {
    float2 t = float2((id << 1) & 2, id & 2);
    return float4(t * float2(2, -2) + float2(-1, 1), 0, 1);
}
float viewZ(float d) { return unpackDepth.x / max(unpackDepth.y - d, 1e-7); }
float horizon(int2 pixel, int2 delta, float z) {
    // A sample outside this split must never read another player's depth.
    int2 q = clamp(pixel + delta, bounds.xy, bounds.zw);
    float dz = z - viewZ(depthMap.Load(int3(q, 0)));
    float2 span = float2(q - pixel) * pixelToView * z;
    float d2 = dot(span, span) + dz * dz;
    return dz * rsqrt(max(d2, 1e-10)) * saturate(1.0 - 4.0 * d2);
}
float4 psmain(float4 pos : SV_Position) : SV_Target {
    int2 p = int2(pos.xy);
    float raw = depthMap.Load(int3(p, 0));
    if (raw >= 0.999999 || raw <= 0) return 0;
    float z = viewZ(raw);
    // Opposite slopes cancel on a plane. Sample two radii on four axes,
    // using a half-unit falloff like the desktop world-space effect.
    float2 radius = min(32.0, 0.25 / (pixelToView * z));
    const float2 axes[4] = {float2(1,0), float2(0,1),
                            float2(0.7071,0.7071), float2(-0.7071,0.7071)};
    float ao = 0;
    [unroll] for (int a = 0; a < 4; ++a) {
        [unroll] for (int r = 0; r < 2; ++r) {
            int2 offset = int2(round(axes[a] * radius * (r == 0 ? 0.25 : 1.0)));
            float sum = horizon(p, offset, z) + horizon(p, -offset, z);
            ao += saturate(sum - 0.04);
        }
    }
    return float4(0, 0, 0, ao * (0.5 / 8.0));
}
)";

void AmbientOcclusion(const State& s, const std::array<float, 16>& projection) override {
    if (s.presentation_overlay || s.presentation_safe_area || !s.viewport.w || !s.viewport.h ||
        s.viewport.min_z != 0.0f || s.viewport.max_z != 1.0f) return;
    // The world camera uses a centered left-handed projection and standard Z.
    for (float v : projection) if (!std::isfinite(v)) return;
    if (projection[0] <= 0.00001f || projection[5] <= 0.00001f ||
        projection[10] < 1.0f || projection[14] >= 0.0f ||
        std::fabs(projection[11] - 1.0f) > 0.00001f) return;
    for (uint32_t i : {1u, 2u, 3u, 4u, 6u, 7u, 8u, 9u, 12u, 13u, 15u})
        if (std::fabs(projection[i]) > 0.00001f) return;
    Target* color = FindTarget(s.rt, false);
    Target* depth = FindTarget(s.zs, true);
    if (!color || !depth || !color->drawn || !depth->drawn ||
        color->w != depth->w || color->h != depth->h ||
        color->gw != depth->gw || color->gh != depth->gh ||
        uint64_t(s.viewport.x) + s.viewport.w > color->gw ||
        uint64_t(s.viewport.y) + s.viewport.h > color->gh) return;
    const float sx = float(color->w) / color->gw, sy = float(color->h) / color->gh;
    const int32_t x = int32_t(s.viewport.x * sx), y = int32_t(s.viewport.y * sy);
    const int32_t endX = int32_t((s.viewport.x + s.viewport.w) * sx);
    const int32_t endY = int32_t((s.viewport.y + s.viewport.h) * sy);
    if (endX <= x || endY <= y) return;

    const uint32_t samples = PassSamples(color, nullptr);
    VkPipeline pipe = EnsureBlitPipeline(kBgra, true, false, false, samples,
                                         samples == 1 && color->mv.Valid(), true);
    if (!pipe) return;
    FlushPass();
    EnsureSetRoom();
    ImageRes& src = Resolved(*depth);
    Transition(src, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL);
    DrawTextures stages{};
    stages.view[0] = src.SampleView();
    const std::array<VkSampler, 4> samplers{nullSampler_, nullSampler_, nullSampler_, nullSampler_};
    const struct { int32_t bounds[4]; float unpackDepth[2], pixelToView[2]; } constants{
        {x, y, endX - 1, endY - 1}, {-projection[14], projection[10]},
        {2.0f / ((endX - x) * projection[0]), 2.0f / ((endY - y) * projection[5])}};
    // AllocDrawSet exposes both full uniform ranges, even when UploadAlloc
    // falls back to a separate buffer at the end of the upload ring.
    const size_t vsBytes = sizeof(float) * 4 * 192 * (motion_ ? 2 : 1);
    Alloc cb = UploadAlloc(std::max(vsBytes, sizeof(DrawConstants)), 256);
    if (!cb.cpu) return;
    std::memcpy(cb.cpu, &constants, sizeof(constants));
    VkDescriptorSet set = AllocDrawSet(cb.buffer, cb.off, cb.buffer, cb.off, stages, samplers);
    if (!set) return;
    VkFramebuffer fb;
    BeginTargetPass(color, nullptr, fb);
    vkCmdBindPipeline(Cmd(), VK_PIPELINE_BIND_POINT_GRAPHICS, pipe);
    vkCmdBindDescriptorSets(Cmd(), VK_PIPELINE_BIND_POINT_GRAPHICS, pipelineLayout_, 0, 1, &set, 0, nullptr);
    VkViewport vp{0, float(color->h), float(color->w), -float(color->h), 0, 1};
    VkRect2D rect{{x, y}, {uint32_t(endX - x), uint32_t(endY - y)}};
    vkCmdSetViewport(Cmd(), 0, 1, &vp);
    vkCmdSetScissor(Cmd(), 0, 1, &rect);
    vkCmdDraw(Cmd(), 3, 1, 0, 0);
    InvalidateBinds();
    boundRt_ = boundDs_ = nullptr;
    LOG_FIRST(4, "vulkan: ambient occlusion: viewport=%d,%d-%d,%d samples=%u", x, y, endX, endY, samples);
}
