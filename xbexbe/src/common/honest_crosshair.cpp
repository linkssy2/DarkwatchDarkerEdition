#include "honest_crosshair.h"
#include "core/input.h"
#include "cpu/x86_context.h"
#include "kernel/kernel.h"
#include "kernel/memory.h"
#include <array>
#include "carry_all_weapons.h"
#include "cheats.h"
#include <cmath>
#include <cstring>

// Honest Crosshair (keyboard and mouse). D77EF sets the reticle to the HUD's
// normal colour, then to its enemy colour when the targeting slot's pick
// (event 0xAC, B4772) is a hostile actor. That pick is the aim-assist cone over
// the enemy's zone points (B3CE4), so the reticle turns red beside the body and
// can stay normal on an arm or leg. With a mouse the colour is decided here
// instead: enemy only while a ray along the crosshair, cast with the bullet's
// own collision (1DF12B, mask and reach of the current weapon), first hits
// a hitbox of a living hostile actor; normal otherwise. Spread is not part of
// it: this is the line the dot shows. The hook is D7865, where both colour
// paths rejoin. A controller keeps the original reticle: with a stick (and
// often aim assistance) its wider red zone is the hint it was designed to be.
//
// Precise hitboxes are only in the physics world for half a second after the
// game wakes them: event BB to an actor's damage component (B2D61) sets a 0.5 s
// timer and, if asleep, adds its bodies and poses them (B2A69). A shot wakes
// them first: the fire query's 22A2F asks the shooter for its target
// candidates (event BC) and sends BB to each. The check does the same, so it
// sees exactly the hitboxes a shot fired now would see.
namespace {
bool Span(const uint8_t* base, uint64_t address, uint64_t size) {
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
// Actor flags (+90): bit 6 a character, bit 1 down or dead.
uint32_t Flags(const uint8_t* base, uint32_t actor) { return actor ? Read(base, actor + 0x90) : 0; }

}

void DarkwatchHonestCrosshair(X86Context& ctx, uint8_t* base) {
    // The mouse snapshot is active whenever the window has focus; the last
    // device used tells keyboard and mouse play from a controller.
    if (!input::GetMouseSnapshot().active || input::GetLastDevice().controller) return;
    const uint32_t root = ctx.esi;
    if (!Span(base, root, 0x120) || Read(base, root) != 0x427740 || !Span(base, ctx.ebp - 0x24, 0x28)) return;
    const uint32_t widget = Read(base, root + 0x74);
    if (!Span(base, uint64_t(widget) + 0x74, 4)) return;
    const uint32_t enemy_color = Read(base, root + 0x114), normal_color = Read(base, root + 0x118);
    const uint32_t game_color = Read(base, widget + 0x74);
    if ((game_color != enemy_color && game_color != normal_color) || enemy_color == normal_color) return;
    // The game's pick: event +8 (EBP-1C) is the slot's target list, +1C entries.
    const uint32_t list = Read(base, ctx.ebp - 0x1C);
    const uint32_t entries = list && Span(base, uint64_t(list) + 0x1C, 0xC) ? Read(base, list + 0x1C) : 0;
    const uint32_t target = entries && Span(base, entries, 4) ? Read(base, entries) : 0;
    const uint32_t shooter = Read(base, root + 0x54);
    if (!shooter || !Span(base, shooter, 0x100)) return;

    const uint32_t weapon = DarkwatchMouseWeapon(base, shooter);
    if (!weapon) return;

    // Scratch below the guest stack; the guest calls run further below it.
    const uint32_t scratch = (ctx.esp - 0x300) & ~15u;
    if (!Span(base, uint64_t(scratch) - 0x4000, 0x4200)) return;
    std::array<uint8_t, 0x200> saved;
    std::memcpy(saved.data(), base + scratch, saved.size());
    std::memset(base + scratch, 0, saved.size());
    X86Context call = ctx;
    call.esp = scratch - 0x10;
    // The crosshair ray, as the fire query asks for it (1C2EE builds event
    // 0x1B0; the actor answers +8 eye, +14 direction).
    const uint32_t event = scratch + 0x140;
    call.ecx = event;
    kernel::CallGuest(call, 0x1C2EE, {});
    call = ctx; call.esp = scratch - 0x10; call.ecx = shooter;
    kernel::CallGuest(call, 0x216560, {event});
    {
        // Wake the shooter's target candidates' hitboxes, as 22A2F does for a shot.
        const uint32_t ask = scratch + 0x1C0, wake = scratch + 0x1D0;
        const uint32_t ask_event[3] = {0x41E948, 0xBC, 0};
        std::memcpy(base + ask, ask_event, sizeof(ask_event));
        call = ctx; call.esp = scratch - 0x10; call.ecx = shooter;
        kernel::CallGuest(call, 0x216560, {ask});
        const uint32_t candidates = Read(base, ask + 8);
        if (candidates && Span(base, candidates, 8)) {
            uint16_t count = 0;
            std::memcpy(&count, base + candidates, 2);
            const uint32_t rows = Read(base, candidates + 4);
            if (count <= 64 && (!count || Span(base, rows, uint64_t(count) * 0x10)))
                for (unsigned i = 0; i < count; ++i) {
                    const uint32_t actor = Read(base, rows + i * 0x10);
                    if (!actor || !Span(base, actor, 0x100)) continue;
                    const uint32_t wake_event[2] = {0x41E948, 0xBB};
                    std::memcpy(base + wake, wake_event, sizeof(wake_event));
                    call = ctx; call.esp = scratch - 0x10; call.ecx = actor;
                    kernel::CallGuest(call, 0x216560, {wake});
                }
        }
    }
    float eye[3], dir[3];
    std::memcpy(eye, base + event + 8, 12);
    std::memcpy(dir, base + event + 0x14, 12);
    const float length = std::sqrt(dir[0] * dir[0] + dir[1] * dir[1] + dir[2] * dir[2]);
    int verdict = -1;  // -1 unknown (keep the game's colour), 0 not on a hitbox, 1 on one
    if (length > 0.5f && length < 2.f && std::isfinite(eye[0]) && std::isfinite(eye[1]) && std::isfinite(eye[2])) {
        // Match 65AB8: ask the held weapon for event 168 and use its +190 range.
        // Avoid stale data from another shooter, a weapon switch or a new map.
        const uint32_t query[3] = {0x41E948, 0x168, 0};
        std::memcpy(base + scratch, query, sizeof(query));
        call = ctx; call.esp = scratch - 0x10; call.ecx = weapon;
        kernel::CallGuest(call, 0x216560, {scratch});
        const uint32_t info = Read(base, scratch + 8);
        float reach = 300.f;
        if (info && Span(base, uint64_t(info) + 0x190, 4)) {
            float range;
            std::memcpy(&range, base + info + 0x190, 4);
            if (std::isfinite(range) && range > 0 && range < 10000.f) reach = range;
        }
        call = ctx; call.esp = scratch - 0x10;
        const uint32_t mask = kernel::CallGuest(call, 0x228EF, {shooter});
        float end[3];
        for (int k = 0; k < 3; ++k) end[k] = eye[k] + dir[k] / length * reach;
        std::memcpy(base + scratch + 0x00, eye, 12);
        std::memcpy(base + scratch + 0x10, end, 12);
        // +60: the cast's list of see-through actor bodies, a fixed array of
        // 16 entries at +80 (capacity flag bit 31: never freed or grown here).
        const uint32_t array[3] = {scratch + 0x80, 0, 16u | 0x80000000u};
        std::memcpy(base + scratch + 0x60, array, sizeof(array));
        // 1DF12B resets and may set the game's last-ragdoll-hit global 4B4A24; keep the game's value.
        const uint32_t last_ragdoll = Read(base, 0x4B4A24);
        call = ctx; call.esp = scratch - 0x10;
        const uint32_t hit = kernel::CallGuest(call, 0x1DF12B, {
            scratch + 0x00, scratch + 0x10, scratch + 0x20, scratch + 0x30, scratch + 0x40, scratch + 0x44,
            scratch + 0x48, 0, scratch + 0x4C, scratch + 0x60, 0, mask, scratch + 0x50, 0, 1}) & 0xFF;
        if (Span(base, 0x4B4A24, 4)) std::memcpy(base + 0x4B4A24, &last_ragdoll, 4);
        verdict = 0;
        if (hit) {
            const uint32_t owner = Read(base, scratch + 0x4C);
            if (owner && owner != shooter && (Flags(base, owner) & 0x42) == 0x40 &&
                (owner == target || darkwatch::cheats::Enemy(base, owner))) verdict = 1;
        }
    }
    std::memcpy(base + scratch, saved.data(), saved.size());
    if (verdict == 0) std::memcpy(base + widget + 0x74, &normal_color, 4);
    if (verdict == 1) std::memcpy(base + widget + 0x74, &enemy_color, 4);
}
