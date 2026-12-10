#include "cpu/x86_context.h"
#include "kernel/kernel.h"
#include "kernel/memory.h"

#if !defined(XBE_RELEASE) || defined(DARKWATCH_ONLINE)
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <sstream>
#include <vector>
#include <map>

extern bool DarkwatchOnlineStoryContext(const X86Context&, const uint8_t*, uint32_t (&)[3], uint32_t&);
extern bool DarkwatchOnlineSendStory(const X86Context&, uint8_t*, const uint32_t*, uint32_t);
extern void DarkwatchOnlineEventRecord(const char*, uint32_t, uint32_t, uint32_t);
extern bool DarkwatchOnlineCharacterWireEnabled(const X86Context&, const uint8_t*);
extern bool DarkwatchOnlineTestArea(const X86Context&, const uint8_t*, uint32_t);
extern void DarkwatchOnlineCinematicReset();
extern bool DarkwatchOnlineCinematicResource(uint32_t);
extern bool DarkwatchOnlineCinematicIdle();
extern bool DarkwatchOnlineCinematicApply(const X86Context&, uint8_t*, uint32_t, uint32_t, uint32_t);
X86_EXTERN_FUNC(__imp__sub_00216560);
X86_EXTERN_FUNC(__imp__sub_00077923);
X86_EXTERN_FUNC(__imp__sub_0009C3E2);

namespace {
using Clock = std::chrono::steady_clock;
using Packet = std::array<uint32_t, 11>;
using RidingPacket = std::array<uint32_t, 30>;
using LayerPacket = std::array<uint32_t, 12>;
using ActorLayerPacket = std::array<uint32_t, 13>;
constexpr uint32_t kControl = 0x7FFD, kMagic = 0x44575345;
struct Story {
    uint32_t stamp[3]{}, sent = 0, received = 0;
    bool replay = false;
    uint32_t mounting_horse = 0;
    std::deque<Packet> pending;
    Packet incoming{};
    Clock::time_point last_send{}, started{};
    RidingPacket riding{};
    uint32_t riding_sent = 0, riding_applied = 0;
    Clock::time_point riding_send{};
    LayerPacket layer{};
    uint32_t layer_sent = 0, layer_applied = 0;
    Clock::time_point layer_send{};
    struct ActorLayer { ActorLayerPacket packet{}; Clock::time_point received{}; };
    std::map<uint32_t, ActorLayer> actor_layers;
    Clock::time_point actor_layer_tick{};
    uint32_t actor_layer_sent = 0;
    size_t actor_layer_cursor = 0;
};
Story story;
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
bool Name(const uint8_t* base, uint32_t token, const char* name) {
    const auto size = uint32_t(std::strlen(name) + 1);
    return Span(base, uint64_t(token) + 2, size) && !std::memcmp(base + token + 2, name, size);
}
bool NamedActor(const uint8_t* base, uint32_t actor, const char* type, const char* name) {
    return Span(base, actor, 0x9C) && !base[actor + 0x5E] &&
        Name(base, Word(base, actor + 0x54), name) && Name(base, Word(base, actor + 0x50), type);
}
constexpr struct { const char* type; const char* name; } kDoors[]{
    {"TrainDoor2_right", "Door_MeatCar_Exit"},
    {"TrainDoor2_left", "Door_BattleCar_Enter"},
    {"TrainDoor2_left", "Door_BattleCar_Exit"},
};
uint32_t Door(const uint8_t* base, uint32_t actor) {
    for (uint32_t i = 0; i < std::size(kDoors); ++i)
        if (NamedActor(base, actor, kDoors[i].type, kDoors[i].name)) return i;
    return ~0u;
}
bool RidingChapter(const uint8_t* base) {
    return Name(base, Word(base, Word(base, 0x4AC9A0)), "M02_CanyonShoot");
}
bool Context(const X86Context& ctx, uint8_t* base, uint32_t& remote, bool& host) {
    uint32_t stamp[3]{};
    if (!DarkwatchOnlineStoryContext(ctx, base, stamp, remote)) return false;
    if (std::memcmp(stamp, story.stamp, sizeof(stamp))) {
        story = {}; std::memcpy(story.stamp, stamp, sizeof(stamp));
    }
    X86Context call = ctx;
    const auto role = kernel::CallGuest(call, 0x186A30, {}) & 255;
    host = role == 1;
    return role == 1 || role == 2;
}
Packet Message(uint32_t sequence, uint32_t event, uint32_t value) {
    return {kMagic, 2, story.stamp[0], story.stamp[1], story.stamp[2], sequence, event, value, 0, 0, 0};
}
bool Position(const uint32_t* words) {
    float position[3]; std::memcpy(position, words, sizeof(position));
    return std::isfinite(position[0]) && std::isfinite(position[1]) && std::isfinite(position[2]);
}
[[noreturn]] void Failed(uint32_t reason) {
    DarkwatchOnlineEventRecord("campaign-story-failed", reason, story.sent, story.received);
    std::fputs("Private online story agreement failed; see the diagnostic trace.\n", stderr);
    std::fflush(stderr);
    std::_Exit(3);
}
uint32_t Player(const uint8_t* base, unsigned ordinal) {
    const auto game = Word(base, 0x4AC9A0), records = Word(base, uint64_t(game) + 0x54);
    if (ordinal > 1 || Word(base, uint64_t(game) + 0x44) != 2 || !Span(base, records, 2 * 0x130)) return 0;
    for (unsigned i = 0; i < 2; ++i) {
        const auto row = records + i * 0x130, actor = Word(base, row + 0x118);
        if (Word(base, row + 0x10C) == ordinal && Span(base, actor, 0x9C)) return actor;
    }
    return 0;
}
bool LocalPlayer(const uint8_t* base, uint32_t actor) {
    const auto game = Word(base, 0x4AC9A0), rows = Word(base, uint64_t(game) + 0x54);
    if (!actor || Word(base, uint64_t(game) + 0x44) != 2 || !Span(base, rows, 2 * 0x130)) return false;
    for (unsigned i = 0; i < 2; ++i)
        if (Word(base, rows + i * 0x130 + 0x118) == actor) return base[rows + i * 0x130 + 0x128] != 0;
    return false;
}
void Queue(Packet packet) {
    if (story.pending.size() >= 64 || story.sent == ~0u) Failed(3);
    packet[5] = ++story.sent;
    story.pending.push_back(packet);
    DarkwatchOnlineEventRecord("campaign-story-queued", packet[5], packet[6], packet[7]);
}
bool FindActor(const uint8_t* base, const char* type, const char* name, uint32_t& found, uint32_t& space) {
    found = space = 0;
    const auto manager = Word(base, 0x4AC118), groups = Word(base, uint64_t(manager) + 4);
    if (!Span(base, manager, 8)) return 0;
    uint16_t count = 0;
    std::memcpy(&count, base + manager, 2);
    if (count > 256 || (count && !Span(base, groups, count * 4))) return 0;
    unsigned visited = 0;
    for (unsigned i = 0; i < count; ++i) {
        const auto group = Word(base, groups + i * 4), actors = Word(base, uint64_t(group) + 0x24);
        if (!Span(base, group, 0x28)) return 0;
        uint16_t size = 0; std::memcpy(&size, base + group + 0x20, 2);
        if (size > 4096 - visited || (size && !Span(base, actors, size * 4))) return 0;
        visited += size;
        for (unsigned j = 0; j < size; ++j) {
            const auto actor = Word(base, actors + j * 4);
            if (!NamedActor(base, actor, type, name)) continue;
            if (found) return 0;
            found = actor; space = Word(base, group);
        }
    }
    return true;
}
uint32_t FindDoor(const uint8_t* base, uint32_t id) {
    uint32_t actor = 0, space = 0;
    return id < std::size(kDoors) && FindActor(base, kDoors[id].type, kDoors[id].name, actor, space) ? actor : 0;
}
uint32_t Component(const uint8_t* base, uint32_t actor, uint32_t type, uint32_t size) {
    if (!Span(base, actor, 0x9C) || base[actor + 0x5E]) return 0;
    uint16_t count = 0; std::memcpy(&count, base + actor + 0x60, 2);
    const auto rows = Word(base, actor + 0x64);
    if (count > 128 || (count && !Span(base, rows, count * 8))) return 0;
    uint32_t result = 0;
    for (unsigned i = 0; i < count; ++i) {
        const auto part = Word(base, rows + i * 8 + 4);
        if (Word(base, part) != type) continue;
        if (result || !Span(base, part, size) || Word(base, part + 12) != actor) return 0;
        result = part;
    }
    return result;
}
constexpr struct { const char* type; const char* name; } kDestructibles[]{
    {"DetPak", "DetPak_1"}, {"WrongTrainLock", "WrongTrainLock_1"},
};
uint32_t Destructible(const uint8_t* base, uint32_t actor) {
    if (Component(base, actor, 0x41C55C, 0xC8))
        for (uint32_t id = 0; id < std::size(kDestructibles); ++id)
            if (NamedActor(base, actor, kDestructibles[id].type, kDestructibles[id].name)) return id;
    return ~0u;
}
uint32_t FindDestructible(const uint8_t* base, uint32_t id) {
    uint32_t actor = 0, space = 0;
    return id < std::size(kDestructibles) &&
        FindActor(base, kDestructibles[id].type, kDestructibles[id].name, actor, space) &&
        Destructible(base, actor) == id ? actor : 0;
}
uint32_t Horse(const X86Context& ctx, uint8_t* base, unsigned ordinal) {
    const char* name = ordinal ? "Horse_Player2" : "Horse_2";
    uint32_t horse = 0, space = 0;
    if (ordinal > 1 || !FindActor(base, "Horse", name, horse, space)) return 0;
    if (horse) return horse;
    uint32_t anchor = 0;
    if (!FindActor(base, "Horse", "Horse_2", anchor, space) || !anchor) return 0;
    const auto at = ctx.esp - 128;
    std::array<uint8_t, 128> saved; std::memcpy(saved.data(), base + at, saved.size());
    X86Context call = ctx; call.esp = at - 32;
    std::strcpy(reinterpret_cast<char*>(base + at), name);
    std::memset(base + at + 64, 0, 4);
    call.ecx = at + 64; kernel::CallGuest(call, 0x138FA, {at});
    call.ecx = kernel::CallGuest(call, 0x26366, {});
    horse = kernel::CallGuest(call, 0x21FC19, {at + 64, space, 1, 3});
    call.ecx = at + 64; kernel::CallGuest(call, 0x11C1A, {});
    std::memcpy(base + at, saved.data(), saved.size());
    return NamedActor(base, horse, "Horse", name) ? horse : 0;
}
bool Mount(const X86Context& ctx, uint8_t* base, uint32_t ordinal) {
    const auto player = Player(base, ordinal);
    if (ordinal > 1 || !RidingChapter(base) || !LocalPlayer(base, player) ||
        ctx.esp < 1024 || !Span(base, uint64_t(ctx.esp) - 1024, 1024)) return false;
    const char* name = ordinal ? "Horse_Player2" : "Horse_2";
    const auto horse = Horse(ctx, base, ordinal);
    const auto at = ctx.esp - 128;
    std::array<uint8_t, 128> saved;
    std::memcpy(saved.data(), base + at, saved.size());
    X86Context call = ctx; call.esp = at - 32;
    const bool valid = NamedActor(base, horse, "Horse", name);
    if (valid) {
        const uint32_t event[]{0x41E948, 0x116, player};
        std::memcpy(base + at, event, sizeof(event));
        call.ecx = horse; story.replay = true; story.mounting_horse = horse;
        kernel::CallGuest(call, 0x216560, {at});
        story.mounting_horse = 0; story.replay = false;
        DarkwatchOnlineEventRecord("campaign-horse-interact-applied", ordinal, horse, player);
    }
    std::memcpy(base + at, saved.data(), saved.size());
    return valid;
}
bool RidingValues(const RidingPacket& packet) {
    if (packet[8] > 1) return false;
    for (unsigned i = 9; i < packet.size(); ++i) {
        if (i < 25 && (i - 9) % 4 == 3 && packet[i]) return false;
        float value; std::memcpy(&value, &packet[i], 4);
        if (!std::isfinite(value) || (!packet[8] && packet[i])) return false;
    }
    return true;
}
void RidingTick(const X86Context& ctx, uint8_t* base, bool host) {
    // shortcut: original M02 horses only; trace other vehicles before extending this codec.
    if (!RidingChapter(base) || ctx.esp < 1024 || !Span(base, ctx.esp - 1024, 1024)) return;
    const auto ordinal = host ? 0u : 1u, player = Player(base, ordinal);
    const auto movement = Component(base, player, 0x41F878, 0x320);
    if (!LocalPlayer(base, player) || !movement) return;
    const auto now = Clock::now();
    if (now - story.riding_send >= std::chrono::milliseconds(8)) {
        RidingPacket packet{};
        const auto header = Message(0, 0x10004, ordinal);
        std::copy_n(header.begin(), 8, packet.begin());
        packet[5] = story.riding_sent + 1;
        if (!packet[5]) Failed(5);
        const auto horse = Word(base, movement + 0x180);
        const auto component = Component(base, horse, 0x41DA58, 0x1D4);
        if (NamedActor(base, horse, "Horse", ordinal ? "Horse_Player2" : "Horse_2") &&
            component && Word(base, component + 0x3C) == player) {
            packet[8] = 1;
            // Native matrices compare four XYZ vectors; the fourth lanes are not pose data.
            for (unsigned row = 0; row < 4; ++row)
                std::memcpy(packet.data() + 9 + row * 4, base + horse + 0x10 + row * 16, 12);
            std::memcpy(packet.data() + 25, base + component + 0x168, 12);
            std::memcpy(packet.data() + 28, base + component + 0xD8, 8);
        }
        if (RidingValues(packet) && DarkwatchOnlineSendStory(ctx, base, packet.data(), sizeof(packet))) {
            story.riding_sent = packet[5]; story.riding_send = now;
        }
    }
    const auto& packet = story.riding;
    if (!packet[5] || packet[5] == story.riding_applied) return;
    const auto other = Player(base, packet[7]), other_movement = Component(base, other, 0x41F878, 0x320);
    if (!other_movement || LocalPlayer(base, other)) return;
    const auto parent = Word(base, other_movement + 0x180);
    X86Context call = ctx; const auto at = ctx.esp - 128; call.esp = at - 32;
    std::array<uint8_t, 128> saved; std::memcpy(saved.data(), base + at, saved.size());
    if (packet[8]) {
        const auto horse = Horse(call, base, packet[7]);
        const auto horse_component = Component(base, horse, 0x41DA58, 0x1D4);
        if (!horse_component) return;
        if (parent != horse) {
            if (parent) return;
            // Native network parent-field receiver uses this same retaining attachment helper.
            call.ecx = horse; kernel::CallGuest(call, 0x216743, {at});
            // ActorRef is an intrusive node: consume it at its constructed address, never copy its words.
            call.ecx = other_movement; call.esp = at;
            kernel::CallGuest(call, 0x9C995, {});
            // Complete StartDrivingVehicle's root lock and phase link, without the owner's camera.
            if (Word(base, horse_component + 0x3C) == other) {
                call.ecx = horse_component; call.esp = at - 32;
                kernel::CallGuest(call, 0x74E1F, {});
                call.ecx = horse_component;
                kernel::CallGuest(call, 0x77FE4, {});
            }
            DarkwatchOnlineEventRecord("campaign-horse-replica-attached", packet[7], horse, other);
        }
    } else if (NamedActor(base, parent, "Horse", packet[7] ? "Horse_Player2" : "Horse_2")) {
        call.ecx = other_movement; kernel::CallGuest(call, 0x9C3E2, {});
        DarkwatchOnlineEventRecord("campaign-horse-replica-detached", packet[7], parent, other);
    }
    std::memcpy(base + at, saved.data(), saved.size());
    story.riding_applied = packet[5];
}
bool LoadedLayer(const uint8_t* base, uint32_t id) {
    const auto loader = Word(base, 0x4AC114), list = Word(base, uint64_t(loader) + 0x10);
    const auto count = Word(base, uint64_t(loader) + 0xC) & 0xFFFF;
    if (!id || id == ~0u || count > 256 || !Span(base, list, count * 4)) return false;
    for (unsigned i = 0; i < count; ++i) {
        const auto layer = Word(base, list + i * 4);
        if (layer && Word(base, uint64_t(layer) + 0xF0) == id) return true;
    }
    return false;
}
void ItemLayer(const X86Context& ctx, uint8_t* base, uint32_t actor, uint32_t owner, bool owning = false) {
    if (!actor || !owner || (!owning && LocalPlayer(base, owner)) ||
        (owner != Player(base, 0) && owner != Player(base, 1))) return;
    uint32_t item = 0;
    for (auto type : {0x418390u, 0x417E90u, 0x417F78u, 0x418098u, 0x418150u, 0x418208u}) {
        const auto found = Component(base, actor, type, 0x80);
        if (found) { if (item) return; item = found; }
    }
    if (!item || Word(base, item + 0x58) != owner) return;
    const auto layer = Word(base, owner + 0x68);
    if (Word(base, actor + 0x68) == layer || !LoadedLayer(base, layer)) return;
    auto call = ctx; call.esp -= 64; call.ecx = actor;
    kernel::CallGuest(call, 0x2165B3, {layer, 0});
}
void OwnedItemLayers(const X86Context& ctx, uint8_t* base, uint32_t owner) {
    // Only on a player layer transition; remote inventories deliberately have no slots.
    const auto manager = Word(base, 0x4AC118), groups = Word(base, uint64_t(manager) + 4);
    const auto count = Word(base, manager) & 0xFFFF;
    if (count > 256 || !Span(base, groups, count * 4)) return;
    std::vector<uint32_t> actors;
    for (unsigned i = 0; i < count; ++i) {
        const auto group = Word(base, groups + i * 4), list = Word(base, uint64_t(group) + 0x24);
        const auto size = Word(base, uint64_t(group) + 0x20) & 0xFFFF;
        if (size > 4096 - actors.size() || (size && !Span(base, list, size * 4))) return;
        for (unsigned j = 0; j < size; ++j) actors.push_back(Word(base, list + j * 4));
    }
    for (const auto actor : actors) ItemLayer(ctx, base, actor, owner);
}
void LayerTick(const X86Context& ctx, uint8_t* base, bool host) {
    if (ctx.esp < 1024 || !Span(base, ctx.esp - 1024, 1024)) return;
    const auto ordinal = host ? 0u : 1u, actor = Player(base, ordinal);
    const auto layer = Word(base, uint64_t(actor) + 0x68);
    const auto now = Clock::now();
    if (LocalPlayer(base, actor) && LoadedLayer(base, layer) &&
        now - story.layer_send >= std::chrono::milliseconds(100)) {
        LayerPacket packet{};
        const auto header = Message(0, 0x10005, ordinal);
        std::copy_n(header.begin(), 8, packet.begin());
        packet[5] = story.layer_sent + 1; packet[8] = layer;
        if (!packet[5]) Failed(6);
        if (DarkwatchOnlineSendStory(ctx, base, packet.data(), sizeof(packet))) {
            story.layer_sent = packet[5]; story.layer_send = now;
        }
    }
    const auto& packet = story.layer;
    if (!packet[5] || packet[5] == story.layer_applied || !LoadedLayer(base, packet[8])) return;
    const auto other = Player(base, packet[7]);
    if (!other || LocalPlayer(base, other)) return;
    if (Word(base, other + 0x68) != packet[8]) {
        // Native position replication omits scripted layer changes. Use the original
        // actor transition so renderer membership and attached items move together.
        auto call = ctx; call.esp -= 64; call.ecx = other;
        kernel::CallGuest(call, 0x2165B3, {packet[8], 0});
        OwnedItemLayers(ctx, base, other);
        DarkwatchOnlineEventRecord("campaign-player-layer-applied", packet[7], other, packet[8]);
    }
    story.layer_applied = packet[5];
}
uint32_t ActorObject(const uint8_t* base, uint32_t actor) {
    const auto part = Component(base, actor, 0x4432DC, 0x24);
    const auto object = part ? Word(base, part + 0x1C) : 0;
    return Span(base, object, 0x78) && Word(base, object + 0x68) == actor &&
        Word(base, object + 0x2C) ? object : 0;
}
void ActorLayersTick(const X86Context& ctx, uint8_t* base, bool host) {
    const auto now = Clock::now();
    if (now - story.actor_layer_tick < std::chrono::milliseconds(100) ||
        ctx.esp < 1024 || !Span(base, ctx.esp - 1024, 1024)) return;
    story.actor_layer_tick = now;
    const auto local = ActorObject(base, Player(base, host ? 0u : 1u));
    const auto peer = ActorObject(base, Player(base, host ? 1u : 0u));
    const auto owner = Word(base, uint64_t(local) + 0xC), other = Word(base, uint64_t(peer) + 0xC);
    if (!local || !peer || !owner || !other || owner == other) return;
    for (auto i = story.actor_layers.begin(); i != story.actor_layers.end();) {
        if (now - i->second.received > std::chrono::seconds(2)) i = story.actor_layers.erase(i);
        else ++i;
    }
    const auto manager = Word(base, 0x4AC118), groups = Word(base, uint64_t(manager) + 4);
    const auto count = Word(base, manager) & 0xFFFF;
    if (count > 256 || !Span(base, groups, count * 4)) return;
    std::vector<uint32_t> actors;
    for (unsigned i = 0; i < count; ++i) {
        const auto group = Word(base, groups + i * 4), list = Word(base, uint64_t(group) + 0x24);
        const auto size = Word(base, uint64_t(group) + 0x20) & 0xFFFF;
        if (size > 4096 - actors.size() || (size && !Span(base, list, size * 4))) return;
        for (unsigned j = 0; j < size; ++j) actors.push_back(Word(base, list + j * 4));
    }
    std::vector<ActorLayerPacket> outgoing;
    for (const auto actor : actors) {
        const auto object = ActorObject(base, actor);
        if (!object) continue;
        const auto handle = Word(base, object + 0x2C), station = Word(base, object + 0xC);
        if (station == owner) {
            ItemLayer(ctx, base, actor, Player(base, 0), true);
            ItemLayer(ctx, base, actor, Player(base, 1), true);
        }
        const auto layer = Word(base, actor + 0x68);
        if (station == owner && LoadedLayer(base, layer)) {
            ActorLayerPacket packet{kMagic, 2, story.stamp[0], story.stamp[1], story.stamp[2],
                0, 0x10006, handle, station, layer, 0, 0, 0};
            outgoing.push_back(packet);
        } else if (station == other) {
            const auto found = story.actor_layers.find(handle);
            if (found == story.actor_layers.end()) continue;
            const auto& packet = found->second.packet;
            if (packet[8] != station || !LoadedLayer(base, packet[9]) || layer == packet[9]) continue;
            auto call = ctx; call.esp -= 64; call.ecx = actor;
            kernel::CallGuest(call, 0x2165B3, {packet[9], 0});
            DarkwatchOnlineEventRecord("campaign-actor-layer-applied", handle, layer, packet[9]);
        }
    }
    // Repeat bounded batches: recover dropped/early packets without retaining guest pointers.
    const auto budget = std::min(size_t(32), outgoing.size());
    for (size_t i = 0; i < budget; ++i) {
        story.actor_layer_cursor %= outgoing.size();
        auto packet = outgoing[story.actor_layer_cursor++];
        packet[5] = ++story.actor_layer_sent;
        if (!packet[5]) Failed(6);
        if (!DarkwatchOnlineSendStory(ctx, base, packet.data(), sizeof(packet))) break;
    }
}
void Acknowledge(const X86Context& ctx, uint8_t* base, uint32_t sequence) {
    const auto ack = Message(sequence, 0, 0);
    DarkwatchOnlineSendStory(ctx, base, ack.data(), sizeof(ack));
}
struct TestCommand {
    uint32_t version = 0, sequence = 0, kind = 0, generation = 0, level = 0, area = 0;
    float positions[6]{};
};
bool ParseTestCommand(const char* text, TestCommand& command) {
    std::istringstream input(text);
    uint32_t* fields[]{&command.version, &command.sequence, &command.kind, &command.generation, &command.level, &command.area};
    for (auto field : fields) {
        uint64_t value;
        if (!(input >> value) || value > UINT32_MAX) return false;
        *field = uint32_t(value);
    }
    for (auto& value : command.positions) if (!(input >> value)) return false;
    std::string extra;
    if (input >> extra || command.version != 1 || !command.sequence || command.sequence > 1000000000 ||
        !command.generation || !command.level || (command.kind != 1 && command.kind != 2) ||
        (command.kind == 1 ? command.area != 0 : !command.area || command.area > 50)) return false;
    for (float value : command.positions)
        if (!std::isfinite(value) || std::abs(value) > 100000 || (command.kind == 2 && value != 0)) return false;
    return true;
}
void TestCommandTick(const X86Context& ctx, uint8_t* base) {
#ifdef XBE_RELEASE
    (void)ctx; (void)base;
#else
    const char* path = std::getenv("DARKWATCH_ONLINE_TEST_COMMAND");
    // Test shortcuts must not interrupt a cinematic and discard its final queued stop event.
    if (!path || !*path || !story.pending.empty() || story.incoming[5] || !DarkwatchOnlineCinematicIdle()) return;
    static Clock::time_point polled{};
    static uint32_t consumed = 0;
    if (Clock::now() - polled < std::chrono::milliseconds(250)) return;
    polled = Clock::now();
    auto* file = std::fopen(path, "rb");
    if (!file) return;
    char text[512]{};
    const auto size = std::fread(text, 1, sizeof(text) - 1, file);
    const bool complete = std::feof(file) && !std::ferror(file);
    std::fclose(file);
    TestCommand command;
    if (!complete || !size || std::memchr(text, 0, size) || !ParseTestCommand(text, command) || command.sequence <= consumed) return;
    consumed = command.sequence;
    if (command.generation != story.stamp[0] || command.level != story.stamp[1]) {
        DarkwatchOnlineEventRecord("test-command-stale", command.sequence, command.generation, command.level); return;
    }
    if (command.kind == 2) {
        const bool accepted = DarkwatchOnlineTestArea(ctx, base, command.area);
        DarkwatchOnlineEventRecord(accepted ? "test-area-requested" : "test-command-refused", command.sequence, command.area, 0);
        return;
    }
    const auto actor = Player(base, 0), peer = Player(base, 1);
    if (!actor || !peer || !LocalPlayer(base, actor) || LocalPlayer(base, peer) ||
        ctx.esp < 256 || !Span(base, uint64_t(ctx.esp) - 256, 256)) {
        DarkwatchOnlineEventRecord("test-command-refused", command.sequence, actor, peer); return;
    }
    auto packet = Message(0, 0x1E, 1);
    std::memcpy(packet.data() + 8, command.positions + 3, 12);
    Queue(packet); // Remote owner applies its normal teleport and acknowledges through the story channel.
    const auto at = ctx.esp - 128;
    uint8_t saved[24]; std::memcpy(saved, base + at, sizeof(saved));
    uint32_t event[]{0x41E948, 0x1E, 0, 0, 0, 1};
    std::memcpy(event + 2, command.positions, 12);
    std::memcpy(base + at, event, sizeof(event));
    auto call = ctx; call.esp = at - 64; call.ecx = actor;
    story.replay = true; kernel::CallGuest(call, 0x216560, {at}); story.replay = false;
    std::memcpy(base + at, saved, sizeof(saved));
    DarkwatchOnlineEventRecord("test-position-requested", command.sequence, story.sent, command.generation);
#endif
}
}

void DarkwatchOnlineStoryReset() { story = {}; DarkwatchOnlineCinematicReset(); }
bool DarkwatchOnlineStoryDrained() { return story.pending.empty() && !story.incoming[5]; }

bool DarkwatchOnlineQueueCinematic(const X86Context& ctx, uint8_t* base, uint32_t kind, uint32_t value, uint32_t time) {
    uint32_t remote = 0; bool host = false;
    float seconds; std::memcpy(&seconds, &time, 4);
    if (!Context(ctx, base, remote, host) || !host ||
        (kind == 0x10001 ? (!DarkwatchOnlineCinematicResource(value) || time) :
         kind != 0x10002 || value > 2 || !std::isfinite(seconds) || seconds < 0 || seconds > 60)) return false;
    auto packet = Message(0, kind, value); packet[8] = time; Queue(packet); return true;
}

void DarkwatchOnlineStoryTick(const X86Context& ctx, uint8_t* base) {
    uint32_t remote = 0; bool host = false;
    if (!Context(ctx, base, remote, host)) return;
    if (host) TestCommandTick(ctx, base);
    LayerTick(ctx, base, host);
    ActorLayersTick(ctx, base, host);
    RidingTick(ctx, base, host);
    const auto now = Clock::now();
    if (host && !story.pending.empty()) {
        if (story.started == Clock::time_point{}) story.started = now;
        if (now - story.started > std::chrono::seconds(15)) Failed(1);
        if (now - story.last_send >= std::chrono::milliseconds(100)) {
            const auto& packet = story.pending.front();
            if (DarkwatchOnlineSendStory(ctx, base, packet.data(), sizeof(packet))) {
                DarkwatchOnlineEventRecord("campaign-story-sent", packet[5], packet[6], packet[7]);
                story.last_send = now;
            }
        }
    } else if (!host && story.incoming[5]) {
        const auto packet = story.incoming;
        if (packet[6] == 0x10003) {
            if (!Mount(ctx, base, packet[7])) return;
            story.received = packet[5]; story.incoming = {};
            DarkwatchOnlineEventRecord("campaign-story-applied", packet[5], packet[6], packet[7]);
            Acknowledge(ctx, base, story.received);
            return;
        }
        if (packet[6] == 0x10001 || packet[6] == 0x10002) {
            if (!DarkwatchOnlineCinematicApply(ctx, base, packet[6], packet[7], packet[8])) return;
            story.received = packet[5]; story.incoming = {};
            DarkwatchOnlineEventRecord("campaign-story-applied", packet[5], packet[6], packet[7]);
            Acknowledge(ctx, base, story.received);
            return;
        }
        const bool teleport = packet[6] == 0x1E, player = teleport || packet[6] == 0x1F || packet[6] == 0x23A;
        const bool detpak = packet[6] == 0x21A;
        const auto actor = player ? Player(base, packet[7]) : detpak ? FindDestructible(base, packet[7]) : FindDoor(base, packet[8]);
        const auto value = packet[6] == 0x116 ? (packet[7] == 2 ? 0 : Player(base, packet[7])) : packet[7];
        if (!actor || (packet[6] == 0x116 && packet[7] < 2 && !value)) return;
        if (player && !LocalPlayer(base, actor)) return;
        // Apply on the frame thread, after loading, rather than from the native network callback.
        // The owner publishes the native TeleportProxy after updating its own controller.
        const uint32_t event[]{0x41E948, packet[6], player || detpak ? packet[8] : value,
                              packet[9], packet[10], teleport ? 1u : 0u};
        X86Context call = ctx; call.esp -= 64;
        std::memcpy(base + call.esp, event, sizeof(event));
        call.ecx = actor; story.replay = true;
        kernel::CallGuest(call, 0x216560, {call.esp});
        story.replay = false; story.received = packet[5]; story.incoming = {};
        DarkwatchOnlineEventRecord("campaign-story-applied", packet[5], packet[6], packet[7]);
        Acknowledge(ctx, base, story.received);
    }
}

bool DarkwatchOnlineStoryControl(const X86Context& ctx, uint8_t* base) {
    if (uint16_t(Word(base, uint64_t(ctx.esp) + 4)) != kControl) return false;
    uint32_t remote = 0; bool host = false;
    if (!Context(ctx, base, remote, host)) return DarkwatchOnlineCharacterWireEnabled(ctx, base);
    const auto buffer = Word(base, uint64_t(ctx.esp) + 8), data = Word(base, uint64_t(buffer) + 4);
    uint16_t size = 0;
    if (Span(base, buffer, 8)) std::memcpy(&size, base + buffer, 2);
    if (size == sizeof(ActorLayerPacket)) {
        ActorLayerPacket packet{};
        if (Span(base, data, size)) std::memcpy(packet.data(), base + data, size);
        const auto peer = ActorObject(base, Player(base, host ? 1u : 0u));
        if (!remote || ctx.ecx != remote || !peer || packet[0] != kMagic || packet[1] != 2 ||
            std::memcmp(packet.data() + 2, story.stamp, sizeof(story.stamp)) || !packet[5] ||
            packet[6] != 0x10006 || !packet[7] || !packet[8] ||
            packet[8] != Word(base, peer + 0xC) || !packet[9] || packet[9] == ~0u ||
            packet[10] || packet[11] || packet[12]) {
            DarkwatchOnlineEventRecord("campaign-actor-layer-rejected", ctx.ecx, packet[7], packet[8]);
        } else {
            auto found = story.actor_layers.find(packet[7]);
            if (found != story.actor_layers.end()) {
                if (packet[5] > found->second.packet[5]) found->second = {packet, Clock::now()};
            } else if (story.actor_layers.size() < 4096) {
                story.actor_layers.emplace(packet[7], Story::ActorLayer{packet, Clock::now()});
            }
        }
        return true;
    }
    if (size == sizeof(LayerPacket)) {
        LayerPacket packet{};
        if (Span(base, data, size)) std::memcpy(packet.data(), base + data, size);
        if (!remote || ctx.ecx != remote || packet[0] != kMagic || packet[1] != 2 ||
            std::memcmp(packet.data() + 2, story.stamp, sizeof(story.stamp)) || !packet[5] ||
            packet[6] != 0x10005 || packet[7] != (host ? 1u : 0u) ||
            !packet[8] || packet[8] == ~0u || packet[9] || packet[10] || packet[11]) {
            DarkwatchOnlineEventRecord("campaign-player-layer-rejected", ctx.ecx, size, packet[7]);
        } else if (packet[5] > story.layer[5]) story.layer = packet;
        return true;
    }
    if (size == sizeof(RidingPacket)) {
        RidingPacket packet{};
        if (Span(base, data, size)) std::memcpy(packet.data(), base + data, size);
        if (!remote || ctx.ecx != remote || packet[0] != kMagic || packet[1] != 2 ||
            std::memcmp(packet.data() + 2, story.stamp, sizeof(story.stamp)) || !packet[5] ||
            packet[6] != 0x10004 || packet[7] != (host ? 1u : 0u) || !RidingChapter(base) || !RidingValues(packet)) {
            DarkwatchOnlineEventRecord("campaign-horse-replica-rejected", ctx.ecx, size, packet[7]);
        } else if (packet[5] > story.riding[5]) story.riding = packet;
        return true;
    }
    Packet packet{};
    if (size == sizeof(packet) && Span(base, data, sizeof(packet))) std::memcpy(packet.data(), base + data, sizeof(packet));
    float seconds; std::memcpy(&seconds, &packet[8], 4);
    const bool cinematic = !packet[9] && !packet[10] &&
        ((packet[6] == 0x10001 && DarkwatchOnlineCinematicResource(packet[7]) && !packet[8]) ||
         (packet[6] == 0x10002 && packet[7] <= 2 && std::isfinite(seconds) && seconds >= 0 && seconds <= 60));
    if (!remote || ctx.ecx != remote || size != sizeof(packet) || packet[0] != kMagic || packet[1] != 2 ||
        std::memcmp(packet.data() + 2, story.stamp, sizeof(story.stamp)) || !packet[5] ||
        (host ? (packet[6] || packet[7] || packet[8] || packet[9] || packet[10]) :
          !(cinematic || (packet[6] == 0x10003 && packet[7] <= 1 && !packet[8] && !packet[9] && !packet[10] && RidingChapter(base)) ||
            (packet[6] == 0x21A && packet[7] < std::size(kDestructibles) && Position(packet.data() + 8)) ||
            ((packet[6] == 0x1E || packet[6] == 0x1F || packet[6] == 0x23A) && packet[7] <= 1 && Position(packet.data() + 8)) ||
            (packet[8] < std::size(kDoors) && !packet[9] && !packet[10] &&
             ((packet[6] == 0x116 && packet[7] <= 2) || (packet[6] == 0x117 && packet[7] <= 1)))))) {
        DarkwatchOnlineEventRecord("campaign-story-rejected", ctx.ecx, size, packet[6]);
        static unsigned rejected_details = 0;
        if (++rejected_details <= 8) {
            DarkwatchOnlineEventRecord("campaign-story-packet-peer", remote, ctx.ecx, packet[5]);
            DarkwatchOnlineEventRecord("campaign-story-packet-stamp", packet[2], packet[3], packet[4]);
            DarkwatchOnlineEventRecord("campaign-story-expected-stamp", story.stamp[0], story.stamp[1], story.stamp[2]);
            DarkwatchOnlineEventRecord("campaign-story-packet-tail", packet[8], packet[9], packet[10]);
        }
        return true;
    }
    if (host) {
        if (!story.pending.empty() && story.pending.front()[5] == packet[5]) {
            story.pending.pop_front(); story.started = {}; story.last_send = {};
            DarkwatchOnlineEventRecord("campaign-story-acknowledged", packet[5], 0, 0);
        }
    } else if (packet[5] <= story.received) {
        Acknowledge(ctx, base, packet[5]);
    } else if (packet[5] == story.received + 1 &&
               (!story.incoming[5] || story.incoming == packet)) {
        story.incoming = packet;
    } else {
        DarkwatchOnlineEventRecord("campaign-story-rejected-order", packet[5], story.received, story.incoming[5]);
    }
    return true;
}

extern void DarkwatchOnlinePrepareNpcDeath(const X86Context&, uint8_t*);
X86_FUNC(sub_00216560) {
    const auto message = Word(base, uint64_t(ctx.esp) + 4), event = Word(base, uint64_t(message) + 4);
    if (event == 0x139) DarkwatchOnlinePrepareNpcDeath(ctx, base);
    if ((event == 0x27 || (event >= 0xB1 && event <= 0xB8)) &&
        Span(base, ctx.ecx, 0x9C) && Span(base, message, 16) &&
        DarkwatchOnlineCharacterWireEnabled(ctx, base) &&
        (Name(base, Word(base, ctx.ecx + 0x50), "DwOnlineCampaignReaper") ||
         Name(base, Word(base, ctx.ecx + 0x50), "DwOnlineCampaignGunslinger") ||
         Name(base, Word(base, ctx.ecx + 0x50), "DwOnlineCampaignRifleman"))) {
        const auto payload = event == 0x27 ? Word(base, message + 8) : message;
        if (Span(base, payload, 16)) {
            DarkwatchOnlineEventRecord(event == 0x27 ? "campaign-hit-forward" : "campaign-hit-local",
                ctx.ecx, Word(base, payload + 4), Word(base, ctx.esp));
            DarkwatchOnlineEventRecord("campaign-hit-payload", ctx.ecx,
                Word(base, payload + 8), Word(base, payload + 12));
        }
    }
    // The owner's layout horse has no network object; its synchronous mount query is still local.
    const bool local_mount = story.replay && story.mounting_horse && ctx.ecx == story.mounting_horse &&
        event == 0x24 && Span(base, message, 20) && Word(base, message) == 0x41E948 &&
        (Word(base, ctx.esp) == 0x24A005 || Word(base, ctx.esp) == 0x24A096);
    static unsigned observed = 0;
    if (event == 0x116 && observed < 128 && DarkwatchOnlineCharacterWireEnabled(ctx, base) &&
        Span(base, ctx.ecx, 0x9C) && Span(base, message, 12) &&
        (Name(base, Word(base, ctx.ecx + 0x54), "Horse_2") ||
         Name(base, Word(base, ctx.ecx + 0x54), "Horse_Player2"))) {
        ++observed;
        DarkwatchOnlineEventRecord("campaign-horse-interact", ctx.ecx, Word(base, message + 8), Word(base, ctx.esp));
    }
    uint32_t remote = 0; bool host = false;
    if (!story.replay && event == 0x116 && RidingChapter(base) &&
        Span(base, message, 12) && Word(base, message) == 0x41E948 &&
        Context(ctx, base, remote, host) && host) {
        const auto player = Word(base, message + 8);
        for (unsigned ordinal = 0; ordinal < 2; ++ordinal) {
            if (player && player == Player(base, ordinal) && !LocalPlayer(base, player) &&
                NamedActor(base, ctx.ecx, "Horse", ordinal ? "Horse_Player2" : "Horse_2"))
                Queue(Message(0, 0x10003, ordinal));
        }
    }
    // Original Destructible::Explode broadcasts its 21A position in event 26.
    // Carry only coordinates and an allowlisted identity; the peer resolves its own authored actor.
    const auto destructible = event == 0x26 ? Destructible(base, ctx.ecx) : ~0u;
    if (!story.replay && event == 0x26 && Word(base, ctx.esp) == 0x5F292 &&
        Span(base, message, 13) && Word(base, message) == 0x41E948 && base[message + 12] == 1 &&
        destructible < std::size(kDestructibles) && Context(ctx, base, remote, host) && host) {
        const auto inner = Word(base, message + 8);
        if (Span(base, inner, 20) && Word(base, inner) == 0x41E948 && Word(base, inner + 4) == 0x21A) {
            auto packet = Message(0, 0x21A, destructible);
            std::memcpy(packet.data() + 8, base + inner + 8, 12);
            if (!Position(packet.data() + 8)) Failed(4);
            Queue(packet);
        }
    }
    const auto door = event == 0x116 || event == 0x117 ? Door(base, ctx.ecx) : ~0u;
    if (!story.replay && door < std::size(kDoors) &&
        Span(base, message, 12) && Word(base, message) == 0x41E948 && Context(ctx, base, remote, host) && host) {
        auto value = Word(base, message + 8);
        if (event == 0x116) {
            value = !value ? 2 : value == Player(base, 0) ? 0 : value == Player(base, 1) ? 1 : 3;
            if (value == 3) Failed(2);
        } else value = value != 0;
        auto packet = Message(0, event, value); packet[8] = door; Queue(packet);
    } else if (!story.replay &&
               ((event == 0x1E && Span(base, message, 24) &&
                 (base[message + 0x14] || Word(base, ctx.esp) == 0xFCD58 || Word(base, ctx.esp) == 0x105E7D)) ||
                ((event == 0x1F || event == 0x23A) && Span(base, message, 20) && Word(base, ctx.esp) == 0x8F1EB)) &&
               Word(base, message) == 0x41E948 &&
               Context(ctx, base, remote, host) && host && !LocalPlayer(base, ctx.ecx)) {
        // Authored regroup position, movement and facing must reach the owner, not just its replica.
        for (unsigned ordinal = 0; ordinal < 2; ++ordinal) {
            if (!ctx.ecx || Player(base, ordinal) != ctx.ecx) continue;
            auto packet = Message(0, event, ordinal);
            std::memcpy(packet.data() + 8, base + message + 8, 12);
            if (!Position(packet.data() + 8)) Failed(4);
            Queue(packet);
            break;
        }
    }
    const auto entry = ctx;
    __imp__sub_00216560(ctx, base);
    // Serialization can create or reassign a weapon after the owner's layer packet.
    if (event == 0x23 && Context(entry, base, remote, host) &&
        entry.esp >= 1024 && Span(base, entry.esp - 1024, 1024))
        ItemLayer(entry, base, entry.ecx, Player(base, host ? 1u : 0u));
    if (local_mount && !Word(base, message + 8) && Word(base, message + 12) == 1) {
        const uint32_t present = 1;
        std::memcpy(base + message + 8, &present, sizeof(present));
    }
}

X86_FUNC(sub_0009C3E2) {
    uint32_t remote = 0; bool host = false;
    if (Context(ctx, base, remote, host) && RidingChapter(base) && story.riding[5] && story.riding_applied) {
        const auto rider = Player(base, story.riding[7]);
        const auto horse = Word(base, uint64_t(ctx.ecx) + 0x180);
        if (rider && !LocalPlayer(base, rider) && Component(base, rider, 0x41F878, 0x320) == ctx.ecx &&
            NamedActor(base, horse, "Horse", story.riding[7] ? "Horse_Player2" : "Horse_2")) {
            if (Word(base, ctx.esp) == 0x9CE10 && story.riding[8] == 1) {
                // A null native network parent must not undo the authenticated riding snapshot.
                ctx.esp += 4;
                return;
            }
            const auto component = Component(base, horse, 0x41DA58, 0x1D4);
            if (component && Word(base, component + 0x3C) == rider) {
                // Release the root override and phase link before detach clears the rider reference.
                X86Context call = ctx; call.ecx = component;
                kernel::CallGuest(call, 0x74EB1, {});
                call.ecx = component;
                kernel::CallGuest(call, 0x76A28, {});
            }
        }
    }
    __imp__sub_0009C3E2(ctx, base);
}

X86_FUNC(sub_00077923) {
    const auto component = ctx.ecx, horse = Word(base, uint64_t(component) + 12);
    uint32_t remote = 0; bool host = false;
    if (Word(base, ctx.esp) == 0x77FD1 && Context(ctx, base, remote, host) && RidingChapter(base) &&
        story.riding[8] == 1 && story.riding[5] && story.riding_applied &&
        Component(base, horse, 0x41DA58, 0x1D4) == component &&
        NamedActor(base, horse, "Horse", story.riding[7] ? "Horse_Player2" : "Horse_2")) {
        const auto rider = Player(base, story.riding[7]);
        const auto movement = Component(base, rider, 0x41F878, 0x320);
        if (rider && !LocalPlayer(base, rider) && Word(base, component + 0x3C) == rider &&
            movement && Word(base, movement + 0x180) == horse && ctx.esp >= 1024 && Span(base, ctx.esp - 1024, 1024)) {
            // Reconcile before the native held-weapon update in the horse tick.
            const auto at = ctx.esp - 128; X86Context call = ctx; call.esp = at - 32;
            std::array<uint8_t, 128> saved; std::memcpy(saved.data(), base + at, saved.size());
            std::memcpy(base + at, base + horse + 0x10, 64);
            for (unsigned row = 0; row < 4; ++row)
                std::memcpy(base + at + row * 16, story.riding.data() + 9 + row * 4, 12);
            call.ecx = horse; kernel::CallGuest(call, 0x216244, {at});
            const auto controller = Word(base, component + 0x190);
            if (Span(base, controller, 4)) { call.ecx = controller; kernel::CallGuest(call, 0x836DA, {at + 48}); }
            std::memcpy(base + component + 0x168, story.riding.data() + 25, 12);
            std::memcpy(base + component + 0xD8, story.riding.data() + 28, 8);
            std::memcpy(base + at, saved.data(), saved.size());
        }
    }
    __imp__sub_00077923(ctx, base);
}
#endif
