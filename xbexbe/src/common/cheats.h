#pragma once
#include "kernel/memory.h"
#include <atomic>
#include <initializer_list>
#include <cstdint>
#include <cstring>

namespace darkwatch::cheats {
enum Option : unsigned { God, Ammo, Reload, Weapons, Chapters, ConceptArt, Blood, Pound, Jump, Lethal, Count };
inline std::atomic<unsigned> options{0};
inline bool Enabled(Option flag) { return (options.load() & (1u << flag)) != 0; }

inline bool Span(const uint8_t* base, uint64_t at, unsigned bytes) {
    if (!base || !at || !bytes || at + bytes > (1ull << 32)) return false;
    for (auto page = at & ~uint64_t(mem::kPage - 1); page < at + bytes; page += mem::kPage)
        if (!mem::IsCommitted(uint32_t(page))) return false;
    return true;
}
inline uint32_t Word(const uint8_t* base, uint64_t at) {
    uint32_t value = 0;
    if (Span(base, at, 4)) std::memcpy(&value, base + at, 4);
    return value;
}
inline bool Enemy(const uint8_t* base, uint32_t target) {
    if (!Span(base, target, 0x9C)) return false;
    // Limit to combatants. Cinematic actors, civilians and objective props must
    // not die from a stray hit. Keep the native death and scoring paths.
    const auto name = Word(base, target + 0x50);
    if (!name) return false;
    for (const char* enemy : {"Bandito","Banshee","BossCassidy","BossTala","BowBrave","CoffinReaper",
        "DarkRyder","Gunslinger","Kegger","Oozer","Reaper","Rifleman","ScourgeV1","ScourgeV2",
        "ScourgeV3","SuperBanshee","SuperReaper","SuperViper","TomahawkBrave","Turretslinger",
        "UndeadAgent","UndeadRyder","VampTala","Viper"}) {
        const auto size = unsigned(std::strlen(enemy)) + 1;
        if (Span(base, uint64_t(name) + 2, size) && !std::memcmp(base + name + 2, enemy, size)) {
            return true;
        }
    }
    return false;
}
struct Party {
    uint32_t actors[2]{};
    unsigned count = 0;
    bool Has(uint32_t actor) const { return actor && (actors[0] == actor || actors[1] == actor); }
};
// Use live records, including their locality and port, on every effect. A two-player
// roster by itself can also mean System Link, online campaign or split-screen versus.
inline Party Local(const uint8_t* base) {
    const auto game = Word(base, 0x4AC9A0);
    if (!Span(base, game, 0xF0) || base[game + 0xC]) return {};
    // Native IsGunslingerGame (F8EED) checks for mode 1. Only solo is valid there.
    const auto mode = Word(base, game + 0xEC);
    const auto count = Word(base, game + 0x44), records = Word(base, game + 0x54);
    if (mode != 0 && !(mode == 1 && count == 1)) return {};
    const unsigned n = Word(base, game + 0x50) & 0xffff;
    if (!count || count > 2 || Word(base, game + 0x4C) != count ||
        n < count || n > 64 || !Span(base, records, n * 0x130)) return {};
    Party result;
    unsigned ports = 0;
    for (unsigned i = 0; i < n; ++i) {
        const auto r = records + i * 0x130;
        const auto index = Word(base, r + 0x10C);
        if (index >= count) continue;
        const auto port = Word(base, r + 0x114), actor = Word(base, r + 0x118);
        if (base[r + 0x128] != 1 || port >= 4 || (ports & (1u << port)) ||
            result.actors[index] || result.Has(actor) || !Span(base, actor, 0x9C)) return {};
        ports |= 1u << port;
        result.actors[index] = actor;
        ++result.count;
    }
    return result.count == count ? result : Party{};
}
inline bool Active(const uint8_t* base, Option flag) { return Enabled(flag) && Local(base).count; }
}
