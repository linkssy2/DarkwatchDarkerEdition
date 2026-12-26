#pragma once
// Portable subset of the pinned render extension used by the title.
#include "gpu/texture.h"
#include "gpu/shaders.h"
#include <memory>

namespace gpu {
struct TextureReplacement {
    uint64_t id = 0;
    uint32_t width = 0, height = 0;
    std::vector<uint8_t> bgra;
    std::vector<std::vector<uint8_t>> mips;
};
class Extension {
public:
    virtual ~Extension() = default;
    virtual const ShaderHooks* Shaders() const = 0;
    virtual uint64_t TextureRevision() const = 0;
    virtual bool ReplaceTexture(const TextureDesc&, const FormatInfo&, const uint8_t*, uint32_t,
                                const uint32_t*, TextureReplacement&) = 0;
};
inline std::unique_ptr<Extension> g_extension;
inline void SetExtension(std::unique_ptr<Extension> extension) {
    g_extension = std::move(extension);
    g_shader_hooks = g_extension ? g_extension->Shaders() : nullptr;
}
} // namespace gpu
