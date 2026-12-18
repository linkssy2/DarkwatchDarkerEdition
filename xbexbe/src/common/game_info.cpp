#include "app/app.h"
#include "common/online_notifications.h"
#include "common/online_menu.h"
#include "core/input.h"
#include "common/graphics.h"
#include "common/graphics_view.h"
#include "common/controls.h"
#include "common/weapon_input.h"
#include "common/weapon_wheel.h"
#include "common/versus_menu.h"
#include "common/camera_input.h"
#include "common/corpse_grab.h"
#include "common/sight_mode.h"
#include "common/audio_settings.h"
#include "common/character_selection.h"
#include "common/character_preview.h"
#include "common/menu_cursor.h"
#include "common/native_menu.h"
#include "common/hd_ui.h"
#include "common/settings_skin.h"
#include "common/shader_preparation.h"
#include "common/render_shaders.h"
#include "common/language.h"
#include "kernel/kernel.h"

void DarkwatchOnlineNotificationsDraw();

namespace {
void InitDirectMouse();
void ApplyWalkInput(int port, input::Pad& pad);
void ApplySightInput(int port, input::Pad& pad);
void LoadFrontendAssets() { darkwatch::SyncAudioDevice(kernel::g_base); darkwatch::InitializeMenuCursor(); DarkwatchOnlineFinalize(); darkwatch::skin::Finalize(); darkwatch::preview::Finalize(); darkwatch::InitializeHdUi(); }
void DrawUi(double fps) { if (!DarkwatchOnlineGuideOpen()) { DarkwatchGraphicsUi(fps); DarkwatchMenuUi(fps); DarkwatchVersusDraw(); DarkwatchWeaponWheelDraw(); DarkwatchOnlineMenuDraw(); } DarkwatchOnlineNotificationsDraw(); }
}

const app::GameInfo app::kGame = {
    .title = L"Darkwatch",
    .short_title = L"Darkwatch",
    .name = L"DarkwatchXBERecomp",
    .log = "darkwatch_xbe",
    .settings = "darkwatch_xbe_settings.toml",
    .splash = L"splash",
    .missing = L"Darkwatch's original default.xbe and game files were not found in assets.",
    .images = {{"default.xbe", "darkwatch_xbe"}},
    .load = [](const void* table) {darkwatch::ControlsLoad(table); darkwatch::AudioLoad(table); darkwatch::view::Load(table); darkwatch::settings::LoadCharacters(table); darkwatch::language::Load(table);},
    .save = [](void* table) {darkwatch::ControlsSave(table); darkwatch::AudioSave(table); darkwatch::view::Save(table); darkwatch::settings::SaveCharacters(table); darkwatch::language::Save(table);},
    .init = InitDirectMouse,
    .loaded = LoadFrontendAssets,
    .window = DarkwatchOnlineWindow,
    .message = DarkwatchOnlineMessage,
    .ui = DrawUi,
    .pad = [](int port, input::Pad& pad) { if (DarkwatchOnlinePad(port, pad)) return; if (DarkwatchVersusPad(port, pad)) return; DarkwatchGraphicsPad(port, pad); ApplyWalkInput(port, pad); DarkwatchWeaponInput(port, pad); ApplySightInput(port, pad); },
    .prepare = darkwatch::PrepareShaders,
    .scene_blur = DarkwatchWeaponWheelOpen,
    .scene_blur_bounds = DarkwatchWeaponWheelViewport,
};

#include <array>
#include <algorithm>
#include <bit>
#include <chrono>
#include <cmath>
#include <cstring>
#include <limits>
#include <mutex>
#include "core/diag.h"
#include "core/log.h"
#include "cpu/x86_context.h"
#include "kernel/memory.h"
#include "gpu/backend.h"
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#endif

namespace {
void InitDirectMouse() {
    gpu::g_shader_hooks = &darkwatch::RenderShaders();
    darkwatch::language::Initialize(app::ExeDir());
    kernel::SetGameFileOverlay(darkwatch::language::MediaDirectory(app::ExeDir()).string());
    DarkwatchGraphicsInit();
    input::SetMouseToStick(false);
    input::SetSinglePlayerController(true);
}

// Every derived address is checked before accessing guest memory.
template<class T> bool AimRead(const uint8_t* base, uint64_t address, T& value) {
    uint64_t end = address + sizeof(T);
    if (!base || !address || end > (uint64_t(1) << 32)) return false;
    for (uint64_t page = address & ~(uint64_t(mem::kPage) - 1); page < end; page += mem::kPage)
        if (!mem::IsCommitted(uint32_t(page))) return false;
    std::memcpy(&value, base + address, sizeof(T));
    return true;
}
template<class T> bool AimField(const uint8_t* base, uint32_t object, uint32_t offset, T& value) {
    return object && AimRead(base, uint64_t(object) + offset, value);
}

struct MouseTarget {
    uint32_t state = 0, owner = 0, vtable = 0, caller = 0, parent = 0;
    float dt = 0, lower = 0, upper = 0, yaw_lower = 0, yaw_upper = 0;
    uint8_t inversion = 0;
    bool local = false;
};

bool AimComponent(const uint8_t* base, uint32_t actor, uint32_t vtable, uint32_t& result) {
    uint16_t count = 0;
    uint32_t list = 0;
    if (!AimField(base, actor, 0x60, count) || !count || count > 128 ||
        !AimField(base, actor, 0x64, list) || !list) return false;
    result = 0;
    for (unsigned i = 0; i < count; ++i) {
        uint32_t component = 0, type = 0, owner = 0;
        // Actor entries are {type descriptor, component}, eight bytes each (216560).
        if (!AimRead(base, uint64_t(list) + i * 8 + 4, component) ||
            !AimField(base, component, 0, type)) return false;
        if (type != vtable) continue;
        if (result || !AimField(base, component, 0xC, owner) || owner != actor) return false;
        result = component;
    }
    return result != 0;
}

bool WalkTarget(const uint8_t* base, int port, uint32_t& actor, bool& right_stick, int* interact = nullptr) {
    uint32_t game = 0, players = 0, records = 0, found = 0;
    uint16_t count = 0;
    if (port < 0 || port >= 4 || !AimRead(base, 0x4AC9A0, game) ||
        !AimField(base, game, 0x44, players) || !players || players > 4 ||
        !AimField(base, game, 0x50, count) || count < players || count > 64 ||
        !AimField(base, game, 0x54, records) || !records) return false;
    unsigned seen = 0, ports = 0;
    for (unsigned i = 0; i < count; ++i) {
        const uint64_t record = uint64_t(records) + i * 0x130;
        uint32_t ordinal = 0, input_port = 0; uint8_t local = 0;
        if (!AimRead(base, record + 0x10C, ordinal)) return false;
        if (ordinal >= players) continue;
        if ((seen & (1u << ordinal)) || !AimRead(base, record + 0x114, input_port) ||
            !AimRead(base, record + 0x128, local)) return false;
        seen |= 1u << ordinal;
        if (!local && input_port == ~0u) continue;
        if (local != 1 || input_port >= 4 || (ports & (1u << input_port))) return false;
        ports |= 1u << input_port;
        if (input_port == unsigned(port)) found = uint32_t(record);
    }
    if (!found || seen != ((1u << players) - 1) || !AimField(base, found, 0x118, actor)) return false;
    uint32_t player = 0, component = 0, personal = 0, stack = 0, list = 0, active = 0, type = 0, owner = 0;
    uint32_t manager = 0;
    uint8_t enabled = 0, inhibited = 0;
    if (!AimRead(base, 0x4AC174, manager) || !AimField(base, manager, 0x120, enabled) || !enabled ||
        !AimField(base, manager, 0x121, inhibited) || inhibited || !AimComponent(base, actor, 0x4227A4, player)) return false;
    // Movement-state gates belong to the native control owner, not PlayerComponent.
    // Its native consumers still enforce those gates after reading the scaled pad.
    // The personal camera is replaced during riding, turret use and cutscenes.
    if (!AimComponent(base, actor, 0x416444, component) ||
        !AimField(base, component, 0x70, personal) || !AimField(base, personal, 0, type) || type != 0x423990 ||
        !AimField(base, personal, 0x18C, owner) || owner != actor ||
        !AimField(base, component, 0x80, stack) || !AimField(base, stack, 4, count) || !count || count > 64 ||
        !AimField(base, stack, 8, list) || !list ||
        !AimRead(base, uint64_t(list) + (count - 1) * 4, active) || active != personal) return false;
    uint32_t name = 0;
    std::array<char, 12> preset{};
    if (!AimField(base, found, 0xA8, name) || !name || !AimRead(base, uint64_t(name) + 2, preset)) return false;
    for (const auto* value : {"Default", "Chieftain", "Lefty", "Hopalong", "Hoss"}) {
        if (!std::memcmp(preset.data(), value, std::strlen(value) + 1)) {
            right_stick = !std::strcmp(value, "Lefty");
            if (interact) *interact = !std::strcmp(value, "Chieftain") ? 12 : 8;
            return true;
        }
    }
    return false;
}

int AimDeadzone(uint8_t* base, uint32_t manager, unsigned port, bool left) {
    uint32_t actor = 0;
    bool lefty = false;
    uint8_t blocked = 1;
    if (port >= 4) return -1;
    const int percent = darkwatch::ControlsSnapshot().aim_deadzone[port];
    if (percent < 0 || percent > 50 || !AimField(base, manager, 0x121 + port, blocked) || blocked ||
        !WalkTarget(base, port, actor, lefty) || lefty != left) return -1;
    // MergePc replaces P1 left-stick axes with keyboard movement, including
    // on Lefty. Direct mouse look never enters the stick samples.
    using input::PcAction;
    if (!port && left && (input::PcActionDown(PcAction::MoveForward) || input::PcActionDown(PcAction::MoveBackward) ||
                          input::PcActionDown(PcAction::MoveLeft) || input::PcActionDown(PcAction::MoveRight))) return -1;
    return percent;
}

bool RawAimSample(const X86Context& ctx, uint8_t* base, bool left) {
    // 1DE1A3..1DE351 iterates four 0x34-byte pad samples, EDI points to left Y.
    uint32_t manager = 0;
    if (!AimRead(base, 0x4AC174, manager) || manager != ctx.esi) return false;
    const unsigned offset = ctx.edi - manager - 0x2C;
    if (offset % 0x34) return false;
    const int percent = AimDeadzone(base, manager, offset / 0x34, left);
    if (percent <= 0) return percent == 0;
    // Match native per-axis normalization without changing the shared manager.
    const uint64_t address = uint64_t(manager) + offset + (left ? 0x28 : 0x30);
    float axes[2];
    if (!AimRead(base, address, axes)) return false;
    const float threshold = percent / 100.f;
    for (auto& axis : axes) {
        if (!std::isfinite(axis)) return false;
        const float magnitude = std::min(std::abs(axis), 1.f);
        axis = magnitude <= threshold ? 0.f : std::copysign((magnitude - threshold) / (1.f - threshold), axis);
    }
    std::memcpy(base + address, axes, sizeof(axes));
    return true;
}

void ApplyWalkInput(int port, input::Pad& pad) {
    uint32_t actor = 0; bool right_stick = false; int interact = -1;
    const bool on_foot = input::GetMouseSnapshot().active && WalkTarget(kernel::g_base, port, actor, right_stick, &interact);
    DarkwatchCorpseGrabInput(port, pad, on_foot ? actor : 0, interact);
    darkwatch::ControlsWalkInput(port, pad, on_foot, right_stick, actor);
    DarkwatchShoulderInput(port, pad, on_foot, actor);
    DarkwatchCycleCameraInput(port, pad, on_foot, actor);
}

struct SightState {
    const uint8_t* base = nullptr;
    uint32_t actor = 0;
    uint64_t epoch = 0;
    bool down = false, armed = false, cancel = false, blocked = true, toggle = true;
};
std::mutex sight_lock;
std::array<SightState, 4> sight_states;

void ApplySightInput(int port, input::Pad& pad) {
    if (port < 0 || port >= 4) return;
    const auto frame = input::GetMouseSnapshot();
    const bool toggle = darkwatch::ControlsSnapshot().sight_toggle[port];
    uint32_t actor = 0; bool lefty = false;
    const bool target = WalkTarget(kernel::g_base, port, actor, lefty);
    const bool active = frame.active && frame.published_us && target;
    const unsigned action = lefty ? 6 : 7;
    const bool down = (pad.buttons & (1u << action)) != 0;
    std::lock_guard guard(sight_lock);
    auto& state = sight_states[port];
    if (state.base != kernel::g_base || (actor && actor != state.actor))
        state = {kernel::g_base, actor, frame.active_epoch};
    if (!active || frame.active_epoch != state.epoch || toggle != state.toggle) {
        state.cancel |= state.armed || (state.toggle && !toggle && state.actor);
        state.armed = false;
        state.blocked = !active || down;
        state.epoch = frame.active_epoch;
    }
    state.toggle = toggle;
    if (active && !toggle) {
        if (state.blocked) {
            // A held menu/focus/settings button cannot become a fresh sight press.
            if (down) pad.buttons &= uint16_t(~(1u << action));
            else state.blocked = false;
        } else if (down && !state.down) state.armed = true;
        if (!down && state.armed) { state.cancel = true; state.armed = false; }
    }
    state.down = down;
}

bool ActiveVehicleCamera(const uint8_t* base, uint32_t rider, uint32_t& camera) {
    uint32_t component = 0, stack = 0, list = 0, type = 0, linked_rider = 0, vehicle = 0;
    uint16_t count = 0;
    // Original CameraComponent's event CD pushes the mounted camera. Its manager
    // updates only the final stack entry (216040), not every retained camera.
    if (!AimComponent(base, rider, 0x416444, component) ||
        !AimField(base, component, 0x80, stack) || !AimField(base, stack, 4, count) ||
        !count || count > 64 || !AimField(base, stack, 8, list) || !list ||
        !AimRead(base, uint64_t(list) + uint64_t(count - 1) * 4, camera) ||
        !AimField(base, camera, 0, type) || type != 0x423B30 ||
        !AimField(base, camera, 0x74, linked_rider) || linked_rider != rider ||
        !AimField(base, camera, 0x64, vehicle)) return false;
    uint32_t horse_component = 0, wagon_component = 0;
    bool horse = AimComponent(base, vehicle, 0x41DA58, horse_component);
    bool wagon = AimComponent(base, vehicle, 0x41DBE8, wagon_component);
    if (horse == wagon) return false;
    component = horse ? horse_component : wagon_component;
    uint32_t linked_camera = 0;
    // Horse (76BCC) and Coyote (7A11D) create the same camera at different offsets.
    return AimField(base, component, horse ? 0xE8 : 0x3B0, linked_camera) && linked_camera == camera &&
           AimField(base, component, 0x3C, linked_rider) && linked_rider == rider;
}

double MouseZoomScale(const uint8_t* base, uint32_t actor) {
    uint32_t component = 0, personal = 0, stack = 0, list = 0, active = 0, camera = 0, type = 0, owner = 0;
    uint16_t count = 0;
    float normal = 0, current = 0;
    // Original 12084..12204 zoom only the active personal camera. BD091 sends
    // its interpolated angle to 216B7C; match its tan(FOV/2) projection, not degrees.
    if (!AimComponent(base, actor, 0x416444, component) ||
        !AimField(base, component, 0x70, personal) ||
        !AimField(base, personal, 0, type) || type != 0x423990 ||
        !AimField(base, personal, 0x18C, owner) || owner != actor ||
        !AimField(base, component, 0x80, stack) || !AimField(base, stack, 4, count) ||
        !count || count > 64 || !AimField(base, stack, 8, list) || !list ||
        !AimRead(base, uint64_t(list) + uint64_t(count - 1) * 4, active) || active != personal ||
        !AimField(base, stack, 0xC, camera) || !AimField(base, camera, 0, type) || type != 0x43F97C ||
        !AimField(base, personal, 0x16C, normal) || !AimField(base, camera, 0x44, current) ||
        !std::isfinite(normal) || normal <= 0 || normal >= 180 ||
        !std::isfinite(current) || current <= 0 || current >= normal) return 1;
    constexpr double half_radians = 0.008726646259971648;
    return std::tan(double(current) * half_radians) / std::tan(double(normal) * half_radians);
}

double ZoomSensitivity(const uint8_t* base, uint32_t actor, uint32_t percent) {
    const double normal = 100.0 * MouseZoomScale(base, actor);
    if (percent == 100) return normal;
    uint32_t inventory = 0, categories = 0, slots = 0, slot = 0, weapon = 0, type = 0;
    uint16_t category_count = 0, slot_count = 0;
    int32_t primary = -1;
    // Original 963E6 forwards zoom events to equipped inventory actors. Resolve
    // category zero through 951D4/951FA/98A64, not a weapon component on the player.
    if (!AimComponent(base, actor, 0x41F29C, inventory) ||
        !AimField(base, inventory, 0x78, category_count) || !category_count || category_count > 64 ||
        !AimField(base, inventory, 0x7C, categories) || !AimRead(base, categories, primary) || primary < 0 ||
        !AimField(base, inventory, 0x88, slot_count) || !slot_count || slot_count > 128 || primary >= slot_count ||
        !AimField(base, inventory, 0x8C, slots) || !slots ||
        !AimRead(base, uint64_t(slots) + uint64_t(primary) * 4, slot) ||
        !AimField(base, slot, 0, type) || type != 0x41F570 ||
        !AimField(base, slot, 0xC, weapon)) return normal;
    // Base and derived weapon handlers all delegate zoom to 211D6 (214A8/214B4).
    for (uint32_t vtable : {0x418390u, 0x417E90u, 0x417F78u, 0x418098u, 0x418150u, 0x418208u}) {
        uint32_t component = 0;
        uint8_t zoom = 0;
        if (AimComponent(base, weapon, vtable, component))
            return AimField(base, component, 0x23C, zoom) && zoom == 1 ? normal * percent / 100.0 : normal;
    }
    return normal;
}

const char* ReadMouseTarget(const X86Context& ctx, const uint8_t* base, unsigned axis, MouseTarget& t) {
    t.state = axis ? ctx.esi : ctx.ebx;
    uint32_t map = 0, manager = 0, controller = 0, self = 0, reference = 0;
    if (!AimField(base, t.state, 0, t.vtable) || !AimField(base, t.state, 0x40, t.owner) ||
        !AimField(base, t.owner, 0x30, map) || !AimRead(base, 0x4AC174, manager) ||
        !AimField(base, manager, 0xD4, controller) || !AimField(base, controller, 8, self) ||
        !AimField(base, controller, 0x10, reference)) return "unreadable-owner";
    if (self != controller || uint64_t(controller) + 0xC != reference || reference != map) return "nonlocal";
    t.local = true;
    uint32_t rider = 0, mounted_camera = 0;
    if (AimField(base, t.owner, 0xC, rider) && ActiveVehicleCamera(base, rider, mounted_camera))
        return "mounted-camera";
    if (!AimField(base, ctx.ebp, 4, t.caller) || !AimField(base, ctx.ebp, 0, t.parent)) return "stack";
    // StateVampireJump delegates to StateJump's look update (A9531 -> A1AC5).
    bool jump = t.vtable == 0x420E50 || t.vtable == 0x4223A8;
    bool route = (t.vtable == 0x421FE0 && t.caller == (axis ? 0xA84B0u : 0xA84A1u)) ||
                 (jump && t.caller == (axis ? 0xA1B37u : 0xA1B28u));
    if (!route) return "unobserved-route";
    uint8_t enabled = 0, inhibited = 0;
    if (!AimField(base, manager, 0x120, enabled) || !AimField(base, manager, 0x121, inhibited) ||
        !enabled || inhibited) return "controller-disabled";
    uint32_t gate_reference = 0, gate_object = 0, gate = 0;
    // Original 83903 dereferences the reference before reading the object's gate.
    if (!AimField(base, t.owner, 0xF4, gate_reference) || !AimField(base, gate_reference, 0, gate_object) ||
        !AimField(base, gate_object, 0xA4, gate) || !gate)
        return "original-gate";
    if (jump) {
        // This caller obtains the input owner from +7C and skips look on 211B78 != 0.
        uint32_t caller_owner = 0, mode_object = 0;
        uint8_t mode = 0;
        if (!AimField(base, t.state, 0x7C, caller_owner) || caller_owner != t.owner ||
            !AimField(base, t.owner, 0x20, mode_object) || !AimField(base, mode_object, 0xC, mode) || mode)
            return "original-caller-gate";
    }
    // A2A4A overwrites the pitch argument; the verified parent retains the original dt.
    if (!AimField(base, axis ? t.parent : ctx.ebp, 8, t.dt) || !std::isfinite(t.dt) ||
        t.dt <= 0 || t.dt > 0.25f) return "dt";
    if (!AimField(base, t.owner, 0x139, t.inversion) || !AimField(base, t.owner, 0x5C, t.lower) ||
        !AimField(base, t.owner, 0x60, t.upper) || !std::isfinite(t.lower) ||
        !std::isfinite(t.upper) || t.lower > t.upper) return "bounds";
    return nullptr;
}

struct MousePair {
    input::MouseSnapshot sample;
    uint64_t consumed_x = 0, consumed_y = 0;
    int64_t dx = 0, dy = 0;
    uint32_t owner = 0, state = 0, parent = 0;
    float dt = 0;
    unsigned used = 3;
    bool pitch_active = false;
    uint32_t millidegrees = 50;
    double zoom_percent = 100;
};
MousePair g_mouse_pair;
MousePair g_horse_mouse_pair;
MousePair g_turret_mouse_pair;
unsigned g_horse_mouse_logs = 0;
uint64_t g_horse_mouse_log_us = 0;
std::mutex g_mouse_aim_lock;
unsigned g_mouse_logs = 0;
uint64_t g_mouse_log_us = 0;

void TraceMouse(const input::MouseSnapshot& s, const MouseTarget& t, unsigned axis, const char* reason) {
    if (!diag::Perf() || g_mouse_logs >= 256) return;
    if (g_mouse_logs >= 32 && s.published_us >= g_mouse_log_us && s.published_us - g_mouse_log_us < 2000000) return;
    g_mouse_log_us = s.published_us; ++g_mouse_logs;
    LOGR("direct mouse: axis=%s generation=%llu pair_generation=%llu epoch=%llu us=%llu counts=%d/%d pair_counts=%lld/%lld mask=%u active=%u owner=%08X state=%08X vtable=%08X caller=%08X dt=%g reason=%s",
         axis ? "pitch" : "yaw", static_cast<unsigned long long>(s.generation),
         static_cast<unsigned long long>(g_mouse_pair.sample.generation),
         static_cast<unsigned long long>(s.active_epoch), static_cast<unsigned long long>(s.published_us),
         s.dx, s.dy, static_cast<long long>(g_mouse_pair.dx), static_cast<long long>(g_mouse_pair.dy),
         g_mouse_pair.used, unsigned(s.active),
         t.owner, t.state, t.vtable, t.caller, double(t.dt), reason);
}

void DiscardMouse(const input::MouseSnapshot& s, const MouseTarget& t) {
    g_mouse_pair = {};
    g_mouse_pair.sample = s;
    g_mouse_pair.consumed_x = s.accumulated_x; g_mouse_pair.consumed_y = s.accumulated_y;
    g_mouse_pair.owner = t.owner; g_mouse_pair.state = t.state; g_mouse_pair.parent = t.parent;
    g_mouse_pair.dt = t.dt;
}

double MouseDegrees(const MousePair& p, const MouseTarget& t, unsigned axis) {
    double degrees = double(axis ? p.dy : p.dx) * double(p.millidegrees) / 1000.0 * p.zoom_percent / 100.0;
    return !axis || t.inversion ? -degrees : degrees;
}

bool MouseEligible(const X86Context& ctx, uint8_t* base, unsigned axis,
                   const input::MouseSnapshot& s, MouseTarget& t) {
    if (!s.active || DarkwatchWeaponWheelBlocksLook(s.generation)) {
        DiscardMouse(s, t); TraceMouse(s, t, axis, "inactive"); return false;
    }
    if (const char* reason = ReadMouseTarget(ctx, base, axis, t)) {
        // Other actors invoke these same routines. They must not consume local motion.
        if (t.local) DiscardMouse(s, t);
        TraceMouse(s, t, axis, reason); return false;
    }
    g_turret_mouse_pair = {}; // Reset even the first on-foot baseline after dismounting.
    bool changed = g_mouse_pair.owner != t.owner || g_mouse_pair.state != t.state ||
                   g_mouse_pair.sample.active_epoch != s.active_epoch;
    bool gap = s.published_us < g_mouse_pair.sample.published_us ||
               s.published_us - g_mouse_pair.sample.published_us > 250000;
    if (changed || gap) {
        DiscardMouse(s, t); TraceMouse(s, t, axis, changed ? "transition-reset" : "gap-reset"); return false;
    }
    return true;
}

bool MousePitchActive(X86Context& ctx, uint8_t* base) {
    auto s = input::GetMouseSnapshot();
    std::lock_guard lock(g_mouse_aim_lock);
    MouseTarget t;
    if (!MouseEligible(ctx, base, 1, s, t)) return false;
    float original_rate = 0;
    if (ctx.top >= 8 || !AimField(base, ctx.ebp, 0xC, original_rate) || !std::isfinite(original_rate)) {
        TraceMouse(s, t, 1, "arithmetic-state"); return false;
    }
    auto& p = g_mouse_pair;
    double rate = double(original_rate) + MouseDegrees(p, t, 1) / double(t.dt);
    bool active = p.parent == t.parent && p.dt == t.dt && (p.used & 1) && !(p.used & 2) && p.dy != 0 &&
                  std::isfinite(rate) && std::abs(rate) <= double(std::numeric_limits<float>::max());
    if (active) p.pitch_active = true;
    TraceMouse(s, t, 1, active ? "manual-center-branch" : "no-pending-y");
    return active;
}

void ApplyMouseAim(X86Context& ctx, uint8_t* base, unsigned axis) {
    const auto controls = darkwatch::ControlsSnapshot();
    auto s = input::GetMouseSnapshot();
    std::lock_guard lock(g_mouse_aim_lock);
    MouseTarget t;
    if (!MouseEligible(ctx, base, axis, s, t)) return;
    g_horse_mouse_pair = {}; // Returning to on-foot look cannot replay mounted motion.
    auto& p = g_mouse_pair;
    if (!axis && p.sample.generation != s.generation) {
        p.sample = s;
        // A consumption interval is bounded to 250ms. Modulo subtraction also
        // handles negative counts and counter wrap without signed overflow.
        p.dx = std::bit_cast<int64_t>(s.accumulated_x - p.consumed_x);
        p.dy = std::bit_cast<int64_t>(s.accumulated_y - p.consumed_y);
        p.parent = t.parent; p.dt = t.dt; p.used = 0; p.pitch_active = false;
        p.millidegrees = controls.mouse_millidegrees;
        uint32_t actor = 0;
        AimField(base, t.owner, 0xC, actor);
        p.zoom_percent = ZoomSensitivity(base, actor, controls.zoom_sensitivity_percent);
    }
    unsigned bit = 1u << axis;
    if ((p.used & bit) || p.parent != t.parent || p.dt != t.dt || (axis && !(p.used & 1))) {
        TraceMouse(s, t, axis, "already-used-or-unpaired"); return;
    }
    p.used |= bit;
    if (axis) p.consumed_y = p.sample.accumulated_y;
    else p.consumed_x = p.sample.accumulated_x;
    double degrees = MouseDegrees(p, t, axis);
    if (axis && degrees && !p.pitch_active) { TraceMouse(s, t, axis, "missing-center-branch"); return; }
    if (!degrees) { TraceMouse(s, t, axis, "zero-counts"); return; }
    float pitch_rate = 0;
    if (ctx.top >= 8 || (axis && !AimField(base, ctx.ebp, 0xC, pitch_rate))) {
        TraceMouse(s, t, axis, "arithmetic-state"); return;
    }
    double angle = ctx.st[ctx.top] + degrees;
    double rate = (axis ? double(pitch_rate) : ctx.st[(ctx.top + 1) & 7]) + degrees / double(t.dt);
    if (!std::isfinite(angle) || !std::isfinite(rate) || std::abs(rate) > double(std::numeric_limits<float>::max())) {
        TraceMouse(s, t, axis, "nonfinite-result"); return;
    }
    if (!axis) {
        angle = std::fmod(angle, 360.0);
        if (angle > 180.0) angle -= 360.0;
        if (angle < -180.0) angle += 360.0;
        ctx.st[(ctx.top + 1) & 7] = rate;
    } else {
        // The checked read above validates the exact four-byte rate slot before writing.
        pitch_rate = float(rate);
        std::memcpy(base + uint64_t(ctx.ebp) + 0xC, &pitch_rate, sizeof(pitch_rate));
    }
    ctx.st[ctx.top] = angle;
    TraceMouse(s, t, axis, "applied");
}

const char* ReadHorseMouseTarget(const X86Context& ctx, const uint8_t* base, MouseTarget& t) {
    t.state = ctx.ebx;
    uint32_t map = 0, manager = 0, controller = 0, self = 0, reference = 0, active_camera = 0;
    if (!AimField(base, t.state, 0, t.vtable) || t.vtable != 0x423B30 ||
        !AimField(base, ctx.ebp, 4, t.caller) || t.caller != 0xBE55F ||
        !AimField(base, ctx.ebp, 0, t.parent) ||
        !AimField(base, t.state, 0x74, t.owner) || !AimField(base, t.state, 0xF0, map) ||
        !AimRead(base, 0x4AC174, manager) || !AimField(base, manager, 0xD4, controller) ||
        !AimField(base, controller, 8, self) || !AimField(base, controller, 0x10, reference)) return "route";
    if (self != controller || uint64_t(controller) + 0xC != reference || reference != map) return "nonlocal";
    t.local = true;
    uint8_t enabled = 0, inhibited = 0;
    if (!AimField(base, manager, 0x120, enabled) || !AimField(base, manager, 0x121, inhibited) ||
        !enabled || inhibited) return "controller-disabled";
    if (!ActiveVehicleCamera(base, t.owner, active_camera) || active_camera != t.state) return "attachment";
    if (!AimField(base, ctx.ebp, 8, t.dt) || !std::isfinite(t.dt) || t.dt <= 0 || t.dt > .25f ||
        !AimField(base, t.state, 0x124, t.inversion) || t.inversion > 1 ||
        !AimField(base, t.state, 0x114, t.lower) || !AimField(base, t.state, 0x118, t.upper) ||
        !std::isfinite(t.lower) || !std::isfinite(t.upper) || t.lower > t.upper) return "arithmetic-state";
    return nullptr;
}

void ApplyHorseMouse(X86Context& ctx, uint8_t* base, unsigned axis) {
    const auto controls = darkwatch::ControlsSnapshot();
    auto sample = input::GetMouseSnapshot();
    std::lock_guard lock(g_mouse_aim_lock);
    auto& p = g_horse_mouse_pair;
    MouseTarget t;
    auto trace = [&](const char* reason, double delta = 0, double result = 0) {
        if (!diag::Perf() || g_horse_mouse_logs >= 128 ||
            (g_horse_mouse_logs >= 4 && sample.published_us >= g_horse_mouse_log_us &&
             sample.published_us - g_horse_mouse_log_us < 2000000)) return;
        ++g_horse_mouse_logs; g_horse_mouse_log_us = sample.published_us;
        LOGR("horse mouse: axis=%s camera=%08X rider=%08X local=%u caller=%08X dt=%g generation=%llu counts=%lld/%lld added=%g result=%g units=%s reason=%s",
             axis ? "pitch" : "yaw", t.state, t.owner, unsigned(t.local), t.caller, double(t.dt),
             static_cast<unsigned long long>(p.sample.generation), static_cast<long long>(p.dx),
             static_cast<long long>(p.dy), delta, result, axis ? "degrees" : "radians", reason);
    };
    auto reset = [&] {
        p = {}; p.sample = sample; p.consumed_x = sample.accumulated_x; p.consumed_y = sample.accumulated_y;
        p.owner = t.owner; p.state = t.state; p.parent = t.parent; p.dt = t.dt;
    };
    if (!sample.active) { reset(); return; }
    if (const char* reason = ReadHorseMouseTarget(ctx, base, t)) { if (t.local) reset(); trace(reason); return; }
    g_mouse_pair = {}; // The mounted camera owns local raw look while it is active.
    g_turret_mouse_pair = {};
    bool changed = p.owner != t.owner || p.state != t.state || p.sample.active_epoch != sample.active_epoch;
    bool gap = sample.published_us < p.sample.published_us || sample.published_us - p.sample.published_us > 250000;
    if (changed || gap) { reset(); trace(changed ? "transition-reset" : "gap-reset"); return; }
    if (!axis && p.sample.generation != sample.generation) {
        p.sample = sample;
        p.dx = std::bit_cast<int64_t>(sample.accumulated_x - p.consumed_x);
        p.dy = std::bit_cast<int64_t>(sample.accumulated_y - p.consumed_y);
        p.parent = t.parent; p.dt = t.dt; p.used = 0; p.millidegrees = controls.mouse_millidegrees;
        p.zoom_percent = ZoomSensitivity(base, t.owner, controls.zoom_sensitivity_percent);
    }
    unsigned bit = 1u << axis;
    if ((p.used & bit) || p.parent != t.parent || p.dt != t.dt || (axis && !(p.used & 1))) return;
    p.used |= bit;
    if (axis) p.consumed_y = p.sample.accumulated_y; else p.consumed_x = p.sample.accumulated_x;
    double degrees = MouseDegrees(p, t, axis);
    if (axis) degrees = -degrees; // Mounted pitch has the opposite sign from on-foot pitch.
    // BE19B stores yaw radians; BE1DE starts the original degree-based pitch clamp.
    constexpr double radians_per_degree = 0.017453292519943295;
    double delta = axis ? degrees : std::remainder(degrees, 360.0) * radians_per_degree;
    uint64_t slot = uint64_t(ctx.esp) + (axis ? 0xCu : 0u);
    float original = 0;
    if (!AimRead(base, slot, original) || !std::isfinite(original)) return;
    double combined = double(original) + delta;
    if (!std::isfinite(combined) || std::abs(combined) > double(std::numeric_limits<float>::max())) return;
    float result = float(combined);
    std::memcpy(base + slot, &result, sizeof(result));
    trace("applied", delta, result);
}

bool ReadTurretMouseTarget(const X86Context& ctx, const uint8_t* base, MouseTarget& t) {
    t.state = ctx.esi;
    uint32_t map = 0, manager = 0, controller = 0, self = 0, reference = 0;
    if (!AimField(base, t.state, 0, t.vtable) ||
        (t.vtable != 0x41E868 && t.vtable != 0x41E7A8) ||
        !AimField(base, t.state, 0x130, map) || !AimRead(base, 0x4AC174, manager) ||
        !AimField(base, manager, 0xD4, controller) || !AimField(base, controller, 8, self) ||
        !AimField(base, controller, 0x10, reference) || self != controller ||
        uint64_t(controller) + 0xC != reference || map != reference) return false;
    t.local = true;
    uint32_t actor = 0, component = 0, character = 0, owner_map = 0, weak = 0, attached = 0;
    uint8_t enabled = 0, inhibited = 0, automatic = 0;
    // StateVehicleLook sends event 1CA to its attached turret. Turret/Gatling
    // share this manual integration; AI look-at takes a separate branch.
    return AimField(base, manager, 0x120, enabled) && enabled &&
        AimField(base, manager, 0x121, inhibited) && !inhibited &&
        AimField(base, t.state, 0x100, automatic) && !automatic &&
        AimField(base, t.state, 0x120, t.owner) &&
        AimField(base, t.state, 0xC, actor) && AimComponent(base, actor, t.vtable, component) && component == t.state &&
        AimComponent(base, t.owner, 0x41F878, character) &&
        AimField(base, character, 0x30, owner_map) && owner_map == reference &&
        AimField(base, character, 0x184, weak) && AimField(base, weak, 4, attached) && attached == actor &&
        AimField(base, character, 0x139, t.inversion) && t.inversion <= 1 &&
        uint64_t(t.state) + 0x108 == ctx.edi && uint64_t(t.state) + 0x10C == ctx.ebx &&
        AimField(base, ctx.ebp, 8, t.dt) && std::isfinite(t.dt) && t.dt > 0 && t.dt <= .25f &&
        AimField(base, t.state, 0x24, t.lower) && AimField(base, t.state, 0x28, t.upper) &&
        std::isfinite(t.lower) && std::isfinite(t.upper) && t.lower <= t.upper &&
        AimField(base, t.state, 0x1C, t.yaw_lower) && AimField(base, t.state, 0x20, t.yaw_upper) &&
        std::isfinite(t.yaw_lower) && std::isfinite(t.yaw_upper) && t.yaw_lower <= t.yaw_upper;
}

void ApplyTurretMouse(X86Context& ctx, uint8_t* base) {
    const auto controls = darkwatch::ControlsSnapshot();
    const auto sample = input::GetMouseSnapshot();
    std::lock_guard lock(g_mouse_aim_lock);
    MouseTarget t;
    auto& p = g_turret_mouse_pair;
    auto reset = [&] {
        p = {}; p.sample = sample; p.consumed_x = sample.accumulated_x; p.consumed_y = sample.accumulated_y;
        p.owner = t.owner; p.state = t.state;
    };
    if (!sample.active) { reset(); return; }
    if (!ReadTurretMouseTarget(ctx, base, t)) { if (t.local) reset(); return; }
    g_mouse_pair = {}; g_horse_mouse_pair = {};
    bool changed = p.owner != t.owner || p.state != t.state || p.sample.active_epoch != sample.active_epoch;
    bool gap = sample.published_us < p.sample.published_us || sample.published_us - p.sample.published_us > 250000;
    if (changed || gap) { reset(); return; }
    if (p.sample.generation == sample.generation) return;
    p.dx = std::bit_cast<int64_t>(sample.accumulated_x - p.consumed_x);
    p.dy = std::bit_cast<int64_t>(sample.accumulated_y - p.consumed_y);
    p.sample = sample; p.consumed_x = sample.accumulated_x; p.consumed_y = sample.accumulated_y;
    if (!p.dx && !p.dy) return;
    p.millidegrees = controls.mouse_millidegrees;
    p.zoom_percent = ZoomSensitivity(base, t.owner, controls.zoom_sensitivity_percent);
    float pitch = 0, yaw = 0;
    if (!AimField(base, t.state, 0x108, pitch) || !AimField(base, t.state, 0x10C, yaw) ||
        !std::isfinite(pitch) || !std::isfinite(yaw)) return;
    constexpr double radians = 0.017453292519943295;
    // Native turret angles are radians; positive host Y maps to negative pad Y.
    // Add to the original controller result, ahead of its authored wrap/clamps.
    double next_pitch = double(pitch) - MouseDegrees(p, t, 1) * radians;
    double next_yaw = double(yaw) + MouseDegrees(p, t, 0) * radians;
    if (!std::isfinite(next_pitch) || !std::isfinite(next_yaw) ||
        std::abs(next_pitch) > double(std::numeric_limits<float>::max()) ||
        std::abs(next_yaw) > double(std::numeric_limits<float>::max())) return;
    if (p.dy) {
        // Large raw counts can exceed the original stick's per-tick range.
        // Stop at partial travel limits before the one-turn native wrap can
        // flip the requested direction. Unchanged axes retain native behavior.
        pitch = float(std::clamp(next_pitch, double(t.lower), double(t.upper)));
        std::memcpy(base + uint64_t(t.state) + 0x108, &pitch, sizeof(pitch));
    }
    if (p.dx) {
        constexpr double pi = 180 * radians;
        if (t.yaw_lower <= -pi + .000001 && t.yaw_upper >= pi - .000001)
            next_yaw = std::remainder(next_yaw, 2 * pi);
        else next_yaw = std::clamp(next_yaw, double(t.yaw_lower), double(t.yaw_upper));
        yaw = float(next_yaw);
        std::memcpy(base + uint64_t(t.state) + 0x10C, &yaw, sizeof(yaw));
    }
}

bool LocalAimControl(const X86Context& ctx, const uint8_t* base, unsigned axis) {
    // These are camera preferences, including when F1 releases PC input for a controller.
    MouseTarget target;
    return !ReadMouseTarget(ctx, base, axis, target);
}
struct AimTraceState {
    uint64_t calls = 0, probe_ms = 0, log_ms = 0;
    unsigned logs = 0;
    bool probed = false, seen = false;
    std::array<uint32_t, 19> key = {};
};
std::array<AimTraceState, 2> g_aim_trace;
std::mutex g_aim_trace_lock;
uint32_t g_aim_capture_owner = 0, g_aim_capture_calls = 0;
bool g_aim_capture_requested = false;

void TraceAim(const X86Context& ctx, uint8_t* base, unsigned axis, uint64_t now_ms, bool foreground) {
    if (!diag::Perf()) return;
    std::lock_guard<std::mutex> lock(g_aim_trace_lock);
    auto& trace = g_aim_trace[axis];
    ++trace.calls;
    bool probe_due = trace.logs < 512 && (!trace.probed || now_ms - trace.probe_ms >= 100);
    bool capture_pending = !axis && !g_aim_capture_requested && !diag::CaptureDir().empty();
    if (!probe_due && !capture_pending) return;
    if (probe_due) { trace.probed = true; trace.probe_ms = now_ms; }
    uint32_t caller = 0, parent = 0, dt = 0, dt_source = 0, valid = 0;
    bool stack_ok = AimField(base, ctx.ebp, 4, caller);
    stack_ok &= AimField(base, ctx.ebp, 0, parent);
    if (stack_ok) valid |= 1;
    if (!axis) {
        if (AimField(base, ctx.ebp, 8, dt)) dt_source = 1;
    } else if (caller == 0xA10A2 || caller == 0xA1B37 || caller == 0xA84B0) {
        // Pitch has replaced its dt stack argument with the upper pitch bound at A2A4A.
        if (AimField(base, parent, 8, dt)) dt_source = 2;
    }
    if (dt_source) valid |= 2;
    uint32_t state = axis ? ctx.esi : ctx.ebx, vtable = 0, owner = 0, state7c = 0;
    uint8_t autocenter = 0;
    bool state_ok = AimField(base, state, 0, vtable);
    state_ok &= AimField(base, state, 0x40, owner);
    state_ok &= AimField(base, state, 0x7C, state7c);
    state_ok &= AimField(base, state, 0x74, autocenter);
    if (state_ok) valid |= 4;
    uint32_t owner_vtable = 0, map = 0, yaw = 0, pitch = 0, yaw_rate = 0, pitch_rate = 0;
    uint32_t lower = 0, upper = 0, gate_reference = 0, gate_object = 0, mode_object = 0, gate = 0;
    uint8_t inversion = 0, mode = 0;
    bool owner_ok = AimField(base, owner, 0, owner_vtable);
    owner_ok &= AimField(base, owner, 0x30, map);
    owner_ok &= AimField(base, owner, 0x139, inversion);
    owner_ok &= AimField(base, owner, 0x144, pitch);
    owner_ok &= AimField(base, owner, 0x148, yaw);
    owner_ok &= AimField(base, owner, 0x1A0, yaw_rate);
    owner_ok &= AimField(base, owner, 0x1A4, pitch_rate);
    owner_ok &= AimField(base, owner, 0x5C, lower);
    owner_ok &= AimField(base, owner, 0x60, upper);
    if (owner_ok) valid |= 8;
    if (AimField(base, owner, 0xF4, gate_reference) && AimField(base, gate_reference, 0, gate_object) &&
        AimField(base, gate_object, 0xA4, gate)) valid |= 16;
    if (AimField(base, owner, 0x20, mode_object) && AimField(base, mode_object, 0xC, mode)) valid |= 32;
    uint32_t manager = 0, ports[4] = {}, links = 0, match = 0, inhibited = 0;
    uint8_t enabled = 0;
    bool manager_ok = AimRead(base, 0x4AC174, manager);
    manager_ok &= AimField(base, manager, 0x120, enabled);
    for (uint32_t port = 0; port < 4; ++port) {
        uint8_t block = 0;
        bool port_ok = AimField(base, manager, 0xD4 + port * 0x10, ports[port]);
        port_ok &= AimField(base, manager, 0x121 + port, block);
        manager_ok &= port_ok;
        if (block) inhibited |= 1u << port;
        uint32_t self = 0, reference = 0;
        bool linked = port_ok && AimField(base, ports[port], 8, self) &&
                      AimField(base, ports[port], 0x10, reference) && self == ports[port] &&
                      uint64_t(ports[port]) + 0xC == reference;
        if (linked) links |= 1u << port;
        if (owner_ok && linked && reference == map) match |= 1u << port;
    }
    if (manager_ok) valid |= 64;
    if (capture_pending) {
        float seconds = std::bit_cast<float>(dt);
        bool eligible = state_ok && owner_ok && manager_ok && dt_source && std::isfinite(seconds) &&
                        seconds > 0 && foreground && enabled && (match & 1) && !(inhibited & 1);
        if (!eligible || g_aim_capture_owner != owner) g_aim_capture_calls = 0;
        g_aim_capture_owner = eligible ? owner : 0;
        if (eligible && ++g_aim_capture_calls == 120) {
            g_aim_capture_requested = true;
            gpu::g_capture.store(true);
            LOGR("aim observation: requesting one capture after 120 consecutive positive-dt yaw calls matching enabled port0 owner=%08X; scene identity remains unverified", owner);
        }
    }
    if (!probe_due) return;
    uint32_t current_rate = 0;
    bool rate_ok = !axis || AimField(base, ctx.ebp, 0xC, current_rate);
    if (rate_ok && ctx.top < 8) valid |= 128;
    std::array<uint32_t, 19> key = {valid, caller, state, vtable, owner, owner_vtable, state7c, map, manager,
                                  links, match, enabled, inhibited, inversion, autocenter, gate, mode,
                                  uint32_t(foreground), ctx.thread_handle};
    bool changed = !trace.seen || key != trace.key;
    if (trace.seen && (now_ms - trace.log_ms < 250 || (!changed && now_ms - trace.log_ms < 2000))) return;
    trace.seen = true;
    trace.key = key;
    trace.log_ms = now_ms;
    ++trace.logs;
    double integrated = ctx.top < 8 ? ctx.st[ctx.top] : std::numeric_limits<double>::quiet_NaN();
    double rate = axis ? double(std::bit_cast<float>(current_rate)) :
                         ctx.top < 8 ? ctx.st[(ctx.top + 1) & 7] : std::numeric_limits<double>::quiet_NaN();
    LOGR("aim observation: axis=%s calls=%llu sample=%u ms=%llu thread=%08X ret=%08X valid=%02X state=%08X vtable=%08X owner=%08X owner_vtable=%08X state7C=%08X map=%08X manager=%08X ports=%08X/%08X/%08X/%08X links=%X match=%X enabled=%u inhibit=%X foreground=%u dt=%g dt_bits=%08X dt_source=%u top=%u integrated=%g rate=%g yaw=%g pitch=%g prior_rates=%g/%g bounds=%g/%g inversion=%u autocenter=%u gate=%08X mode=%u",
         axis ? "pitch" : "yaw", static_cast<unsigned long long>(trace.calls), trace.logs,
         static_cast<unsigned long long>(now_ms), ctx.thread_handle, caller, valid, state, vtable, owner,
         owner_vtable, state7c, map, manager, ports[0], ports[1], ports[2], ports[3], links, match, enabled, inhibited,
         unsigned(foreground), double(std::bit_cast<float>(dt)), dt, dt_source, ctx.top, integrated, rate,
         double(std::bit_cast<float>(yaw)), double(std::bit_cast<float>(pitch)),
         double(std::bit_cast<float>(yaw_rate)), double(std::bit_cast<float>(pitch_rate)),
         double(std::bit_cast<float>(lower)), double(std::bit_cast<float>(upper)), unsigned(inversion),
         unsigned(autocenter), gate, unsigned(mode));
}
void ObserveAim(const X86Context& ctx, uint8_t* base, unsigned axis) {
    if (!diag::Perf()) return;
    bool foreground = false;
#ifdef _WIN32
    auto window = static_cast<HWND>(app::Window());
    foreground = window && GetForegroundWindow() == window;
#endif
    uint64_t now = uint64_t(std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::steady_clock::now().time_since_epoch()).count());
    TraceAim(ctx, base, axis, now, foreground);
}
}  // namespace

bool DarkwatchRawLeftAim(X86Context& ctx, uint8_t* base) { return RawAimSample(ctx, base, true); }
bool DarkwatchRawRightAim(X86Context& ctx, uint8_t* base) { return RawAimSample(ctx, base, false); }
bool DarkwatchRawAimBinding(X86Context& ctx, uint8_t* base) {
    // 1DDEEF copies the sample to controller+0x40. 1F23F5 indexes X/Y by
    // axis + 2*stick. Keep the original branch for zero and invalid samples.
    if (!(ctx.eax & 0x4100)) return false;
    uint32_t manager = 0, stick = 0, axis = 0;
    float value = 0;
    if (!AimField(base, ctx.esi, 4, stick) || stick > 1 ||
        !AimField(base, ctx.esi, 8, axis) || axis > 1 ||
        !AimField(base, ctx.ebp, 8, value) || !std::isfinite(value) || value == 0 ||
        !AimRead(base, 0x4AC174, manager)) return false;
    for (unsigned port = 0; port < 4; ++port) {
        uint32_t controller = 0;
        if (AimField(base, manager, 0xD4 + port * 16, controller) && controller &&
            uint64_t(controller) + 0x40 == ctx.edi)
            return AimDeadzone(base, manager, port, stick == 0) >= 0;
    }
    return false;
}

void DarkwatchObserveYaw(X86Context& ctx, uint8_t* base) { ObserveAim(ctx, base, 0); ApplyMouseAim(ctx, base, 0); }
void DarkwatchObservePitch(X86Context& ctx, uint8_t* base) { ObserveAim(ctx, base, 1); ApplyMouseAim(ctx, base, 1); }
void DarkwatchHorseMouseYaw(X86Context& ctx, uint8_t* base) { ApplyHorseMouse(ctx, base, 0); }
void DarkwatchHorseMousePitch(X86Context& ctx, uint8_t* base) { ApplyHorseMouse(ctx, base, 1); }
void DarkwatchHorseLean(X86Context& ctx, uint8_t* base) {
    uint32_t type = 0, event = 0, id = 0, horse = 0, rider = 0, camera = 0, component = 0, vehicle = 0;
    std::array<uint8_t, 2> lean{}, requested{};
    if (base != kernel::g_base || !AimField(base, ctx.ebx, 0, type) || type != 0x41DA58 ||
        !AimField(base, ctx.ebx, 0xE0, lean) || lean[0] > 1 || lean[1] > 1 || lean[0] == lean[1] ||
        !AimField(base, ctx.ebp, 8, event) || event != ctx.eax ||
        !AimField(base, event, 0, type) || type != 0x41E948 ||
        !AimField(base, event, 4, id) || id != 0x1D4 ||
        !AimField(base, event, 0x10, requested) || requested != lean ||
        !AimField(base, ctx.ebx, 0xC, horse) ||
        !AimComponent(base, horse, 0x41DA58, component) || component != ctx.ebx ||
        !AimField(base, ctx.ebx, 0x3C, rider) || !ActiveVehicleCamera(base, rider, camera) ||
        !AimField(base, camera, 0x64, vehicle) || vehicle != horse) return;
    std::array<float, 3> forward{}, reference{};
    if (!AimField(base, horse, 0x30, forward) || !AimField(base, ctx.ebx, 0x140, reference)) return;
    for (unsigned axis : {0u, 2u})
        if (!std::isfinite(forward[axis]) || !std::isfinite(reference[axis])) return;
    const double facing = double(forward[0]) * reference[0] + double(forward[2]) * reference[2];
    // Use the same published camera basis as native steering, before native lean/cover selection.
    if (facing < 0) {
        std::swap(lean[0], lean[1]);
        std::memcpy(base + ctx.ebx + 0xE0, lean.data(), lean.size());
    }
}
void DarkwatchTurretMouse(X86Context& ctx, uint8_t* base) { ApplyTurretMouse(ctx, base); }
bool DarkwatchMousePitchActive(X86Context& ctx, uint8_t* base) {
    // Pending mouse Y must still mark its pair before the original manual branch.
    const auto controls = darkwatch::ControlsSnapshot();
    const bool mouse = MousePitchActive(ctx, base);
    return mouse || (!controls.aim_centering && LocalAimControl(ctx, base, 1));
}
bool DarkwatchSkipYawAssistance(X86Context& ctx, uint8_t* base) {
    return !darkwatch::ControlsSnapshot().aim_assistance && LocalAimControl(ctx, base, 0);
}
bool DarkwatchSkipPitchAssistance(X86Context& ctx, uint8_t* base) {
    return !darkwatch::ControlsSnapshot().aim_assistance && LocalAimControl(ctx, base, 1);
}

void DarkwatchResetSightMode() {
    std::lock_guard guard(sight_lock);
    sight_states = {};
}

extern "C" void sub_00216560(X86Context&, uint8_t*);
void DarkwatchSightRelease(X86Context& ctx, uint8_t* base) {
    {
        std::lock_guard guard(sight_lock);
        if (std::none_of(sight_states.begin(), sight_states.end(), [](const auto& state) { return state.cancel; })) return;
    }
    uint32_t type = 0, actor = 0;
    // 9D08E is ChazControlComponent's update (41F878 + 1C), not PlayerComponent.
    if (base != kernel::g_base || !AimField(base, ctx.ecx, 0, type) || type != 0x41F878 ||
        !AimField(base, ctx.ecx, 0xC, actor) || !actor) return;
    for (unsigned port = 0; port < sight_states.size(); ++port) {
        uint32_t current = 0, component = 0; bool lefty = false;
        if (!WalkTarget(base, int(port), current, lefty) || current != actor ||
            !AimComponent(base, actor, 0x41F878, component) || component != ctx.ecx) continue;
        std::array<uint8_t, 0x100> scratch{};
        uint8_t pending = 0;
        if (ctx.esp < scratch.size() || !AimRead(base, ctx.esp - scratch.size(), scratch) ||
            !AimField(base, component, 0x30C, pending)) return;
        bool fresh_hold = false;
        {
            std::lock_guard guard(sight_lock);
            auto& state = sight_states[port];
            if (state.base != base || state.actor != actor || !state.cancel) return;
            fresh_hold = state.armed;
            state.cancel = false;
        }
        // Original 9D01D consumes this deferred input; release must not replay it.
        // A genuinely newer press after release still enters sight after cancellation.
        if (!fresh_hold) base[uint64_t(component) + 0x30C] = 0;
        const uint32_t message = ctx.esp - 0x40;
        const uint32_t words[]{0x41E948, 0x203}; // Original CancelWeaponZoom registration at A7B7B.
        std::memcpy(base + message, words, sizeof(words));
        X86Context call = ctx;
        call.ecx = actor;
        call.esp = message - 0x20;
        const uint32_t args[]{0, message};
        std::memcpy(base + call.esp, args, sizeof(args));
        // The native call stack grows below the message, never across it.
        sub_00216560(call, base);
        return;
    }
}

