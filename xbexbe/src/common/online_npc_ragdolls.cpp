#include "cpu/x86_context.h"
#include "kernel/kernel.h"
#include "kernel/memory.h"

#if !defined(XBE_RELEASE) || defined(DARKWATCH_ONLINE)
#include "campaign_npc_names.h"
#include <cstring>
#include <initializer_list>

extern bool DarkwatchOnlineCampaignLoadContext(const X86Context&, const uint8_t*,
                                              uint32_t&, uint32_t&, uint32_t&, uint32_t&);
extern void DarkwatchOnlineEventRecord(const char*, uint32_t, uint32_t, uint32_t);
X86_EXTERN_FUNC(__imp__sub_000693DE);

namespace {
bool Span(const uint8_t* base, uint64_t at, uint32_t size) {
    if (base != kernel::g_base || !at || !size || at + size > (uint64_t(1) << 32)) return false;
    for (auto p = at & ~uint64_t(mem::kPage - 1); p < at + size; p += mem::kPage)
        if (!mem::IsCommitted(uint32_t(p))) return false;
    return true;
}
uint32_t Word(const uint8_t* base, uint64_t at) {
    uint32_t value = 0;
    if (Span(base, at, 4)) std::memcpy(&value, base + at, 4);
    return value;
}
bool Enrolled(const uint8_t* base, uint32_t actor) {
    const auto token = Word(base, uint64_t(actor) + 0x50);
    for (const auto name : darkwatch::campaign::kNpcTemplates) {
        const auto size = uint32_t(std::strlen(name) + 1);
        if (Span(base, uint64_t(token) + 2, size) && !std::memcmp(base + token + 2, name, size)) return true;
    }
    for (const auto name : {"DwOnlineProofReaper", "DwOnlineProofRegulator",
            "DwOnlineCampaignReaper", "DwOnlineCampaignGunslinger",
            "DwOnlineCampaignRifleman", "DwOnlineCampaignAgentCassidy"}) {
        const auto size = uint32_t(std::strlen(name) + 1);
        if (Span(base, uint64_t(token) + 2, size) && !std::memcmp(base + token + 2, name, size)) return true;
    }
    return false;
}
uint32_t Object(const uint8_t* base, uint32_t actor, uint32_t animation) {
    if (!Span(base, actor, 0x9C) || !Enrolled(base, actor)) return 0;
    uint16_t count = 0; std::memcpy(&count, base + actor + 0x60, 2);
    const auto list = Word(base, actor + 0x64);
    if (!count || count > 128 || !Span(base, list, count * 8)) return 0;
    uint32_t object = 0; unsigned animations = 0;
    for (unsigned i = 0; i < count; ++i) {
        const auto part = Word(base, list + i * 8 + 4);
        if (!Span(base, part, 0x10) || Word(base, part + 12) != actor) return 0;
        const auto type = Word(base, part);
        if (type == 0x4227A4) return 0; // Never change player death/respawn.
        if (type == 0x41D258) {
            if (part != animation || ++animations != 1) return 0;
        }
        if (type == 0x4432DC) {
            if (object || !Span(base, part, 0x24)) return 0;
            object = Word(base, part + 0x1C);
            if (!Span(base, object, 0x3F8) || Word(base, object) != 0x425CD0 ||
                Word(base, object + 0x68) != actor || !Word(base, object + 0x2C)) return 0;
        }
    }
    return animations == 1 ? object : 0;
}
uint32_t Rig(const uint8_t* base, uint32_t actor, uint32_t animation) {
    const auto rig = Word(base, uint64_t(animation) + 0x90);
    const auto impl = Word(base, uint64_t(rig) + 4);
    return Word(base, rig) == 0x41D4AC && Span(base, impl, 0x130) &&
        Word(base, impl + 0x12C) == actor ? impl : 0;
}
void RemoveStandingCollision(const X86Context& ctx, uint8_t* base, uint32_t actor, uint32_t scratch) {
    const auto list = Word(base, actor + 0x64);
    uint16_t count = 0; std::memcpy(&count, base + actor + 0x60, 2);
    for (unsigned i = 0; i < count; ++i) {
        const auto part = Word(base, list + i * 8 + 4);
        if (Word(base, part) != 0x41F878 || !Span(base, part, 0xF8)) continue;
        const auto controller = Word(base, part + 0xF4);
        const auto physics = Word(base, controller);
        const auto phantom = Word(base, uint64_t(physics) + 0x9C);
        const auto world = Word(base, uint64_t(physics) + 0xA4);
        if (!Span(base, controller, 4) || !Span(base, physics, 0x118) ||
            !Span(base, phantom, 0xE4) || !Span(base, world, 4)) return;
        // Remote AI skips native death cleanup; remove its standing phantom through Havok.
        X86Context call = ctx; call.esp = scratch - 64; call.ecx = controller;
        kernel::CallGuest(call, 0x860B5, {});
        DarkwatchOnlineEventRecord("campaign-npc-standing-removed", actor, phantom,
                                  Word(base, physics + 0xA4));
        return;
    }
}
}

// Original 693DE ignores channel 2 even though ragdoll on/off publishes it.
// Extend that native component channel only for the private enrolled NPCs.
X86_FUNC(sub_000693DE) {
    const auto animation = ctx.ecx;
    const auto message = Word(base, uint64_t(ctx.esp) + 4);
    const auto stream = Word(base, uint64_t(message) + 8);
    const auto actor = Word(base, uint64_t(animation) + 12);
    uint32_t game = 0, session = 0, local = 0, remote = 0;
    const auto object = Object(base, actor, animation);
    const auto direction = Word(base, uint64_t(stream) + 8);
    if (!object || Word(base, message) != 0x41E948 || Word(base, message + 4) != 0x23 ||
        !Span(base, stream, 0x24) || Word(base, stream + 4) != 2 || direction > 1 ||
        !DarkwatchOnlineCampaignLoadContext(ctx, base, game, session, local, remote) ||
        !local || !remote || local == remote ||
        Word(base, object + 12) != (direction ? local : remote) ||
        ctx.esp < 1024 || !Span(base, uint64_t(ctx.esp) - 1024, 1032)) {
        __imp__sub_000693DE(ctx, base); return;
    }
    const auto rig = Rig(base, actor, animation);
    const auto scratch = (ctx.esp - 128) & ~15u;
    base[scratch] = direction && rig && (Word(base, actor + 0x90) & 2) && base[rig + 0xC1] ? 1 : 0;
    X86Context call = ctx; call.esp = scratch - 64;
    kernel::CallGuest(call, 0x69047, {stream, scratch});
    if (!direction && base[scratch] == 1 && rig && !base[rig + 0xC1] &&
        (Word(base, actor + 0x90) & 2) && (Word(base, animation + 0x84) & 8)) {
        const uint32_t event[]{0x41E948, 0x12, 0};
        std::memcpy(base + scratch + 16, event, sizeof(event));
        call = ctx; call.esp = scratch - 64; call.ecx = animation;
        kernel::CallGuest(call, 0x690E6, {scratch + 16});
        DarkwatchOnlineEventRecord("campaign-npc-ragdoll-activated", actor, object, base[rig + 0xC1]);
    }
    if (!direction && base[scratch] == 1 && rig && base[rig + 0xC1] &&
        (Word(base, actor + 0x90) & 2))
        RemoveStandingCollision(ctx, base, actor, scratch);
    ctx.esp += 8;
}
#endif
