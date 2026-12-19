#include "hit_marker.h"
#include "cheats.h"
#include "controls.h"
#include "cpu/x86_context.h"
#include "kernel/memory.h"
#include <imgui.h>
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstring>

// Observe the native HP subtraction after immunity checks and damage modifiers.
namespace {
constexpr int64_t kShowUs = 180000;  // visible for 180 ms, fading out
std::atomic<int64_t> g_last_hit_us{0};

int64_t NowUs() {
    return std::chrono::duration_cast<std::chrono::microseconds>(
        std::chrono::steady_clock::now().time_since_epoch()).count();
}
bool Span(const uint8_t* base, uint64_t address, uint32_t size) {
    const uint64_t end = address + size;
    if (!base || !address || !size || end > (uint64_t(1) << 32)) return false;
    for (uint64_t page = address & ~(uint64_t(mem::kPage) - 1); page < end; page += mem::kPage)
        if (!mem::IsCommitted(uint32_t(page))) return false;
    return true;
}
uint32_t Read(const uint8_t* base, uint32_t address) {
    uint32_t value = 0;
    if (Span(base, address, sizeof(value))) std::memcpy(&value, base + address, sizeof(value));
    return value;
}
// The only local player's actor in solo play, from the game's player records
// (4AC9A0 +44 count, +50/+54 rows of 0x130: +10C ordinal, +118 actor, +128 local).
uint32_t SoloPlayer(const uint8_t* base) {
    const auto party = darkwatch::cheats::Local(base);
    return party.count == 1 ? party.actors[0] : 0;
}
// The attacker is the player, or an item the player holds: handheld weapon
// components keep their owning actor at +58.
bool PlayerAttack(const uint8_t* base, uint32_t instigator, uint32_t player) {
    if (!instigator || !player) return false;
    if (instigator == player) return true;
    if (!Span(base, uint64_t(instigator) + 0x60, 8)) return false;
    uint16_t count = 0;
    std::memcpy(&count, base + instigator + 0x60, sizeof(count));
    const uint32_t list = Read(base, instigator + 0x64);
    if (!count || count > 128 || !Span(base, list, uint32_t(count) * 8)) return false;
    for (unsigned i = 0; i < count; ++i) {
        const uint32_t component = Read(base, list + i * 8 + 4);
        if (!Span(base, component, 0x5C)) continue;
        const uint32_t type = Read(base, component);
        if ((type == 0x418390 || type == 0x417E90 || type == 0x417F78 ||
             type == 0x418098 || type == 0x418150 || type == 0x418208) &&
            Read(base, component + 0x58) == player) return true;
    }
    return false;
}
}

void DarkwatchDamageEvent(X86Context& ctx, uint8_t* base) {
    if (!darkwatch::ControlsSnapshot().hit_marker || !Span(base, ctx.esi, 0xA0) ||
        Read(base, ctx.esi) != 0x422674 || !Span(base, ctx.edi, 12) || !Span(base, ctx.ebp, 12)) return;
    const uint32_t target = Read(base, ctx.esi + 12), player = SoloPlayer(base);
    if (!player || player == target || !PlayerAttack(base, Read(base, ctx.edi + 8), player) ||
        !darkwatch::cheats::Enemy(base, target)) return;
    float damage, hp;
    std::memcpy(&damage, base + ctx.ebp + 8, sizeof(damage));
    std::memcpy(&hp, base + ctx.esi + 0x9C, sizeof(hp));
    if (!std::isfinite(hp) || hp <= 0 || !(hp - damage < hp)) return;
    // Actor flags (+90): bit 6 a character, bit 1 already down.
    const uint32_t flags = target && Span(base, uint64_t(target) + 0x90, 4) ? Read(base, target + 0x90) : 0;
    if (!std::isfinite(damage) || damage <= 0 || !(flags & 0x40) || (flags & 2)) return;
    g_last_hit_us.store(NowUs(), std::memory_order_relaxed);
}

void DarkwatchHitMarkerDraw() {
    const int64_t hit = g_last_hit_us.load(std::memory_order_relaxed);
    if (!hit) return;
    const int64_t elapsed = NowUs() - hit;
    if (elapsed < 0 || elapsed >= kShowUs || !darkwatch::ControlsSnapshot().hit_marker) return;
    const auto size = ImGui::GetIO().DisplaySize;
    const float scale = std::max(size.y / 720.f, .5f);
    if (!std::isfinite(scale) || size.x <= 0 || size.y <= 0) return;
    const float fade = 1.f - float(elapsed) / float(kShowUs);
    const int alpha = std::clamp(int(255 * fade), 0, 255);
    const ImVec2 center{size.x * .5f, size.y * .5f};
    const float gap = 6 * scale, length = 7 * scale, width = 2 * scale;
    auto* draw = ImGui::GetForegroundDrawList();
    for (int pass = 0; pass < 2; ++pass) {
        const ImU32 color = pass ? IM_COL32(236, 234, 222, alpha) : IM_COL32(0, 0, 0, alpha * 3 / 4);
        const float thickness = pass ? width : width + 2 * scale;
        for (int sx : {-1, 1}) for (int sy : {-1, 1}) {
            const ImVec2 from{center.x + sx * gap, center.y + sy * gap};
            const ImVec2 to{center.x + sx * (gap + length), center.y + sy * (gap + length)};
            draw->AddLine(from, to, color, thickness);
        }
    }
}
