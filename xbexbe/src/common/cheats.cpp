#include "cheats.h"
#include "carry_all_weapons.h"
#include "cpu/x86_context.h"
#include "kernel/kernel.h"
#include <array>
#include <bit>
#include <cmath>

namespace {
using namespace darkwatch::cheats;
uint32_t Part(const uint8_t* base, uint32_t actor, uint32_t type) {
    if (!Span(base, actor, 0x9C)) return 0;
    const auto n = Word(base, actor + 0x60) & 0xffff, parts = Word(base, actor + 0x64);
    if (!n || n > 128 || !Span(base, parts, n * 8)) return 0;
    for (unsigned i = 0; i < n; ++i) {
        auto part = Word(base, parts + i * 8 + 4);
        if (Word(base, part) == type && Word(base, uint64_t(part) + 12) == actor) return part;
    }
    return 0;
}
void Store(uint8_t* base, uint32_t at, float value) {
    if (Span(base, at, sizeof(value))) std::memcpy(base + at, &value, sizeof(value));
}
float Number(const uint8_t* base, uint32_t at) { return std::bit_cast<float>(Word(base, at)); }

void Grant(const X86Context& ctx, uint8_t* base, uint32_t inventory, const char* name) {
    // 95FB7 constructs the named actor and delegates acceptance and cleanup
    // to the same inventory handler as the game's starting loadout.
    const uint32_t msg = ctx.esp - 128;
    std::array<uint8_t,128> saved;
    std::memcpy(saved.data(), base + msg, saved.size());
    std::memset(base + msg, 0, saved.size());
    std::memcpy(base + msg + 32, name, std::strlen(name) + 1);
    auto call = ctx;
    call.esp = msg - 32;
    call.ecx = msg + 8;
    kernel::CallGuest(call, 0x138FA, {msg + 32});
    if (Word(base, msg + 8)) {
        call.ecx = inventory;
        kernel::CallGuest(call, 0x95FB7, {msg});
        call.ecx = msg + 8;
        kernel::CallGuest(call, 0x11C1A, {});
    }
    std::memcpy(base + msg, saved.data(), saved.size());
}
}

void DarkwatchCheatTick(X86Context& ctx, uint8_t* base) {
    struct Grants { uint32_t actor = 0, inventory = 0; unsigned attempted = 0; };
    static thread_local Grants grants[2];
    static thread_local bool granting = false;
    if (granting) return;
    if (!Enabled(Weapons)) grants[0] = grants[1] = {};
    if (!Enabled(Weapons) && !Enabled(Ammo) && !Enabled(Reload) && !Enabled(Blood)) return;
    const auto app = Word(base, 0x4ACFBC);
    if (!app || Word(base, uint64_t(app) + 8) != 5 ||
        !Span(base, ctx.esi, 0x125) || ctx.esi != Word(base, 0x4AC174) ||
        !base[ctx.esi + 0x120]) return;
    const auto party = Local(base);
    for (unsigned i = 0; i < party.count; ++i) {
        auto& g = grants[i];
        const auto actor = party.actors[i];
        if (base[actor + 0x5E] || (Word(base, actor + 0x90) & 2) || !Part(base, actor, 0x4227A4)) continue;
        if (Enabled(Blood)) {
            // AB302 returns current Blood and maximum to the game's rune check B912E.
            const auto health = Part(base, actor, 0x422674);
            if (Span(base, health, 0x104)) {
                const auto maximum = Word(base, health + 0x70);
                if (maximum && maximum <= 100000 && Number(base, health + 0x100) < float(maximum))
                    Store(base, health + 0x100, float(maximum));
            }
        }
        if (!Enabled(Weapons) && !Enabled(Ammo) && !Enabled(Reload)) continue;
        const auto inventory = Part(base, actor, 0x41F29C);
        if (!inventory) continue;
        if (Enabled(Weapons) && (ctx.esp < 0x2000 || !Span(base, ctx.esp - 0x2000, 0x2000))) continue;
        if (g.actor != actor || g.inventory != inventory) g = {actor, inventory};
        if (const char* name = DarkwatchCampaignInventory(base, i, actor, g.attempted)) {
            granting = true;
            Grant(ctx, base, inventory, name);
            granting = false;
        }
    }
}

bool DarkwatchKeepRound(X86Context& ctx, uint8_t* base) {
    return Enabled(Reload) && Span(base, ctx.esi, 0x7C) &&
        Local(base).Has(Word(base, ctx.esi + 0x58));
}

bool DarkwatchPreventDamage(X86Context& ctx, uint8_t* base) {
    if (!Enabled(God) || Word(base, ctx.esi) != 0x422674) return false;
    return Local(base).Has(Word(base, uint64_t(ctx.esi) + 12));
}

void DarkwatchLethalHit(X86Context& ctx, uint8_t* base) {
    if (!Enabled(Lethal) || !Span(base, ctx.esi, 0xA0) || Word(base, ctx.esi) != 0x422674 ||
        !Span(base, ctx.edi, 12) || !Span(base, ctx.ebp, 12)) return;
    const auto target = Word(base, ctx.esi + 12);
    const auto party = Local(base);
    if (!party.Has(Word(base, ctx.edi + 8)) || party.Has(target) || !Span(base, target, 0x9C)) return;
    const float hp = Number(base, ctx.esi + 0x9C), hit = Number(base, ctx.ebp + 8);
    if (!(hit > 0 && hp > hit && std::isfinite(hp))) return;
    if (Enemy(base, target)) Store(base, ctx.ebp + 8, hp);
}

void DarkwatchSuperJump(X86Context& ctx, uint8_t* base) {
    if (!Enabled(Jump) || ctx.ebp < 8) return;
    const auto owner = Word(base, uint64_t(ctx.ebx) + 0x7C);
    if (Word(base, owner) != 0x41F878 || !Local(base).Has(Word(base, uint64_t(owner) + 12))) return;
    const auto height = Number(base, ctx.ebp - 8);
    if (height > 0 && height < 100) Store(base, ctx.ebp - 8, height * 2.f);
}

static bool UnlockChapters(const uint8_t* base) {
    if (!Enabled(Chapters)) return false;
    const auto game = Word(base, 0x4AC9A0);
    return Span(base, game, 0xF0) && !base[game + 12] && Word(base, game + 0xEC) <= 1;
}

void DarkwatchCheatChapters(X86Context& ctx, uint8_t* base) {
    // Chapter selection runs after leaving gameplay. Only change the local
    // profile-list mode (0), never the online selector or saved profile.
    if (ctx.edi || !UnlockChapters(base) || !Span(base, ctx.esi, 0x74) || Word(base,ctx.esi) != 0x429B80) return;
    const uint32_t mode = 1;
    std::memcpy(base + ctx.esi + 0x70, &mode, sizeof(mode));
}

void DarkwatchCheatGunslingerEntry(X86Context& ctx, uint8_t* base) {
    // E9579 checks for a playable Gunslinger chapter before enabling Extras' first row.
    if (UnlockChapters(base)) ctx.eax = (ctx.eax & ~0xffu) | 1u;
}

bool DarkwatchCheatGunslingerChapters(X86Context& ctx, uint8_t* base) {
    // Use the game's mode-filtered catalogue. Keep selector 8 for scoring and difficulty.
    return ctx.eax == 8 && UnlockChapters(base) && Span(base, ctx.esi, 0x74) &&
        Word(base, ctx.esi) == 0x429B80 && Word(base, ctx.esi + 0x70) == 8;
}

void DarkwatchCheatConceptArt(X86Context& ctx, uint8_t* base) {
    // Change only the temporary gallery rows used by Extras for its count and list.
    if (!Enabled(ConceptArt) || ctx.edi >= 17 || !ctx.ebp) return;
    const auto caller = Word(base, uint64_t(ctx.ebp) + 4);
    if (caller == 0xE9379 || caller == 0xE9430) ctx.eax = (ctx.eax & ~0xffu) | 1u;
}
