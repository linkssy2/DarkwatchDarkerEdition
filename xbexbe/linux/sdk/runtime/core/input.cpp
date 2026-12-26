// controllers through SDL: Xbox, PlayStation and Switch pads read into the console controller's report
#include "core/input.h"

#include <algorithm>
#include <array>
#include <cstdlib>
#include <iterator>
#include <mutex>

#include <SDL3/SDL.h>

#include "app/app.h"
#include "core/log.h"

namespace input {

namespace {

#ifdef XBE_RELEASE
// Keep SDL diagnostics out of the console/debugger, even with inherited SDL_LOGGING.
void SDLCALL ReportSdlError(void*, int, SDL_LogPriority priority, const char* message) {
    if (priority >= SDL_LOG_PRIORITY_ERROR) LOGE("SDL: %s", message);
}
#endif

// Slots stay fixed in multiplayer; single-player may promote the pad being used.
std::mutex g_lock;
bool g_sdl = false;
SDL_Gamepad* g_pads[4] = {};
bool g_pc_connected = false, g_pc_active = false;
bool g_foreground = false;
bool g_coop_keyboard = false;
bool g_single_player_controller = false;
bool g_selection_baseline = false;
Pad g_selection_previous[4] = {};
std::array<bool, 256> g_held{}, g_pressed{}, g_frame_keys{};
uint32_t g_wheel_remainder = 0, g_wheel_duration = 0;
uint64_t g_wheel_started = 0;
bool g_wheel_pending = false, g_frame_wheel = false;
int32_t g_directional_remainder = 0;
uint8_t g_directional_pending = 0, g_frame_directional = 0;
uint64_t g_directional_started[2]{};
int64_t g_mouse_x = 0, g_mouse_y = 0;
int16_t g_frame_rx = 0, g_frame_ry = 0;
uint64_t g_frame_time = 0;
bool g_frame_valid = false, g_mouse_to_stick = true;
MouseSnapshot g_mouse_snapshot;
bool g_menu_mode = false;
bool g_title_screen = false;
PointerSnapshot g_pointer;
std::array<bool, 3> g_pointer_held{};
std::array<bool, 256> g_menu_key_held{};
DeviceSnapshot g_device;
Pad g_previous_physical[4] = {};
int g_device_port = -1;
const PcBindings kDefaultBindings = {{
    {{0x26, 0}}, {{0x28, 0}}, {{0x25, 0}}, {{0x27, 0}}, {{0x0D, 0}}, {{0x09, 0}}, {{'C', 0}}, {{'F', 0}},
    {{0x20, 'E'}}, {{0x1B, 0}}, {{'R', 0}}, {{'Q', 0}}, {{'G', 0}}, {{0x10, 0}}, {{0x02, 0}}, {{0x01, 0}},
    {{'W', 0}}, {{'S', 0}}, {{'A', 0}}, {{'D', 0}},
    {{0xDD, 0}}, {{0xDB, 0}}, {{0x14, 0}}, {{'V', 0}}, {{'T', 0}},
}};
PcBindings g_pc_bindings = kDefaultBindings;
constexpr PadBindings kDefaultPadBindings{0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15};
PadBindings g_pad_bindings[4]{kDefaultPadBindings, kDefaultPadBindings, kDefaultPadBindings, kDefaultPadBindings};
uint16_t g_pad_blocked[4]{};
uint64_t g_pad_revision = 0;
int g_pad_capture_port = -1, g_pad_capture_wait = -1;
bool g_pad_capture_ready = false;
uint32_t g_pad_captured = 0;

int PhysicalPort(int port) {
    if (port < 0 || port >= 4) return -1;
    return g_coop_keyboard ? port - 1 : port;
}

void Device(bool controller, ControllerFamily family = ControllerFamily::Xbox, int port = -1) {
    if (g_device.controller != controller || g_device.family != family || g_device_port != port) {
        LOGI("input: active device=%s family=%u physical_port=%d", controller ? "controller" : "keyboard/mouse", unsigned(family), port);
        g_device.controller = controller; g_device.family = family; g_device_port = port;
        ++g_device.revision;
    }
}

ControllerFamily Family(SDL_GamepadType type) {
    switch (type) {
        case SDL_GAMEPAD_TYPE_PS3:
        case SDL_GAMEPAD_TYPE_PS4:
        case SDL_GAMEPAD_TYPE_PS5: return ControllerFamily::PlayStation;
        case SDL_GAMEPAD_TYPE_NINTENDO_SWITCH_PRO:
        case SDL_GAMEPAD_TYPE_NINTENDO_SWITCH_JOYCON_LEFT:
        case SDL_GAMEPAD_TYPE_NINTENDO_SWITCH_JOYCON_RIGHT:
        case SDL_GAMEPAD_TYPE_NINTENDO_SWITCH_JOYCON_PAIR: return ControllerFamily::Switch;
        default: return ControllerFamily::Xbox;
    }
}

void ResetPointer() {
    ++g_pointer.epoch;
    g_pointer_held.fill(false);
    g_pointer.active = g_pc_active && g_menu_mode;
}

void EnablePointer(bool enabled) {
    if (g_pointer.enabled == enabled) return;
    g_pointer.enabled = enabled;
    if (!enabled) {
        ResetPointer(); // Discard old edges, but keep the first returning mouse movement.
        if (g_menu_mode) for (unsigned key : {1u, 2u, 4u, 5u, 6u})
            g_held[key] = g_pressed[key] = g_frame_keys[key] = false;
    }
}

void PhysicalActivity(const Pad& p, int port) {
    // A held action on another port must not look like a new device each poll.
    auto& prior = g_previous_physical[port];
    bool changed = (p.buttons & ~prior.buttons) != 0;
    for (unsigned i = 0; i < 8; ++i)
        changed |= p.analog[i] > 30 && int(p.analog[i]) - prior.analog[i] > 8;
    const int current[] = {p.lx, p.ly, p.rx, p.ry};
    const int previous[] = {prior.lx, prior.ly, prior.rx, prior.ry};
    for (unsigned i = 0; i < 4; ++i)
        changed |= std::abs(current[i]) > 8000 && std::abs(current[i] - previous[i]) > 512;
    if (p.connected && changed) {
        Device(true, Family(SDL_GetGamepadType(g_pads[port])), port);
        if (!g_coop_keyboard && port == 0) EnablePointer(false);
    }
    prior = p;
}

uint16_t ButtonMask(const Pad& p, uint8_t threshold = 30) {
    uint16_t mask = p.buttons & 0xFF;
    for (unsigned i = 0; i < 8; ++i) if (p.analog[i] > threshold) mask |= uint16_t(1u << (i + 8));
    return mask;
}

Pad ReadPhysical(int physical) {
    Pad p;
    SDL_Gamepad* pad = physical >= 0 && physical < 4 ? g_pads[physical] : nullptr;
    if (!pad || !SDL_GamepadConnected(pad)) return p;
    p.connected = true;
    constexpr SDL_GamepadButton kButtons[] = {
        SDL_GAMEPAD_BUTTON_DPAD_UP, SDL_GAMEPAD_BUTTON_DPAD_DOWN, SDL_GAMEPAD_BUTTON_DPAD_LEFT,
        SDL_GAMEPAD_BUTTON_DPAD_RIGHT, SDL_GAMEPAD_BUTTON_START, SDL_GAMEPAD_BUTTON_BACK,
        SDL_GAMEPAD_BUTTON_LEFT_STICK, SDL_GAMEPAD_BUTTON_RIGHT_STICK};
    for (unsigned i = 0; i < 8; ++i) p.buttons |= uint16_t(SDL_GetGamepadButton(pad, kButtons[i]) << i);
    constexpr SDL_GamepadButton kAnalog[] = {SDL_GAMEPAD_BUTTON_SOUTH, SDL_GAMEPAD_BUTTON_EAST,
        SDL_GAMEPAD_BUTTON_WEST, SDL_GAMEPAD_BUTTON_NORTH, SDL_GAMEPAD_BUTTON_RIGHT_SHOULDER, SDL_GAMEPAD_BUTTON_LEFT_SHOULDER};
    for (unsigned i = 0; i < 6; ++i) p.analog[i] = SDL_GetGamepadButton(pad, kAnalog[i]) ? 0xFF : 0;
    auto axis = [&](SDL_GamepadAxis a) { return int(SDL_GetGamepadAxis(pad, a)); };
    p.analog[6] = uint8_t(std::max(axis(SDL_GAMEPAD_AXIS_LEFT_TRIGGER), 0) >> 7);
    p.analog[7] = uint8_t(std::max(axis(SDL_GAMEPAD_AXIS_RIGHT_TRIGGER), 0) >> 7);
    p.lx = int16_t(axis(SDL_GAMEPAD_AXIS_LEFTX));
    p.ly = int16_t(-1 - axis(SDL_GAMEPAD_AXIS_LEFTY)); // SDL Y is down; -32768 has no positive int16.
    p.rx = int16_t(axis(SDL_GAMEPAD_AXIS_RIGHTX));
    p.ry = int16_t(-1 - axis(SDL_GAMEPAD_AXIS_RIGHTY));
    return p;
}

void SelectSinglePlayerController(bool updated) {
    if (!g_single_player_controller) return;
    const bool baseline = g_selection_baseline;
    if (updated) g_selection_baseline = false;
    int selected = -1;
    for (int port = 0; port < 4; ++port) {
        const Pad p = ReadPhysical(port), prior = g_selection_previous[port];
        g_selection_previous[port] = p;
        bool changed = (p.buttons & ~prior.buttons) != 0;
        for (unsigned i = 0; i < 6; ++i)
            changed |= p.analog[i] > 30 && int(p.analog[i]) - prior.analog[i] > 8;
        // Steam may initially report both triggers held; that is not a claim.
        if ((p.analog[6] > 30) != (p.analog[7] > 30))
            for (unsigned i = 6; i < 8; ++i)
                changed |= p.analog[i] > 30 && int(p.analog[i]) - prior.analog[i] > 8;
        const int current[] = {p.lx, p.ly, p.rx, p.ry};
        const int previous[] = {prior.lx, prior.ly, prior.rx, prior.ry};
        for (unsigned i = 0; i < 4; ++i)
            changed |= std::abs(current[i]) > 8000 && std::abs(current[i] - previous[i]) > 512;
        if (!baseline && selected < 0 && p.connected && changed) selected = port;
    }
    if (selected < 0 || !g_foreground || g_coop_keyboard || g_pad_capture_port >= 0) return;
    if (selected != 0) {
        for (int port : {0, selected}) if (g_pads[port]) SDL_RumbleGamepad(g_pads[port], 0, 0, 0);
        std::swap(g_pads[0], g_pads[selected]);
        std::swap(g_previous_physical[0], g_previous_physical[selected]);
        std::swap(g_selection_previous[0], g_selection_previous[selected]);
        std::swap(g_pad_blocked[0], g_pad_blocked[selected]);
        if (g_device_port == 0) g_device_port = selected;
        else if (g_device_port == selected) g_device_port = 0;
        ++g_pad_revision;
    }
    Device(true, Family(SDL_GetGamepadType(g_pads[0])), 0);
    EnablePointer(false);
}

void FinishPadCapture(uint32_t result) {
    const int physical = PhysicalPort(g_pad_capture_port);
    if (physical >= 0) g_pad_blocked[physical] |= ButtonMask(ReadPhysical(physical), 0);
    g_pad_capture_port = g_pad_capture_wait = -1;
    g_pad_capture_ready = false;
    g_pad_captured = result;
    g_selection_baseline = true;
}

bool CapturePad(int port, const Pad& raw) {
    if (port != g_pad_capture_port) return false;
    if (!raw.connected) { FinishPadCapture(kPadCaptureCancelled); return true; }
    const uint16_t mask = ButtonMask(raw);
    if (!g_pad_capture_ready) { if (!mask) g_pad_capture_ready = true; return true; }
    if ((mask & 0x30) == 0x30) { FinishPadCapture(kPadCaptureCancelled); return true; }
    // Defer Start/Back until release so either order of the cancellation chord works.
    if (g_pad_capture_wait >= 0) {
        if (!(mask & (1u << g_pad_capture_wait))) FinishPadCapture(uint32_t(g_pad_capture_wait + 1));
    } else for (unsigned i = 0; i < 16; ++i) if (mask & (1u << i)) {
        if (i == 4 || i == 5) g_pad_capture_wait = int(i);
        else FinishPadCapture(i + 1);
        break;
    }
    return true;
}

void FilterPad(int port, int physical, Pad& p) {
    if (physical < 0) return;
    g_pad_blocked[physical] &= ButtonMask(p, 0);
    for (unsigned i = 0; i < 16; ++i) if (g_pad_blocked[physical] & (1u << i)) {
        if (i < 8) p.buttons &= uint16_t(~(1u << i)); else p.analog[i - 8] = 0;
    }
    if (g_menu_mode || port < 0 || port >= 4) return;
    const Pad raw = p;
    if (g_pc_active) p.physical_buttons = ButtonMask(raw);
    p.buttons = 0;
    for (unsigned action = 0; action < 16; ++action) {
        const auto source = g_pad_bindings[port][action];
        const uint8_t strength = source < 8 ? uint8_t((raw.buttons & (1u << source)) ? 255 : 0) : raw.analog[source - 8];
        if (action < 8) { if (strength > 30) p.buttons |= uint16_t(1u << action); }
        else p.analog[action - 8] = strength;
    }
}

void ResetWheel() {
    g_wheel_remainder = 0; g_wheel_started = 0;
    g_wheel_pending = g_frame_wheel = false;
    g_directional_remainder = 0; g_directional_pending = g_frame_directional = 0;
    g_directional_started[0] = g_directional_started[1] = 0;
}

void ResetMouse() {
    ResetWheel();
    g_mouse_x = g_mouse_y = 0; g_frame_rx = g_frame_ry = 0;
    g_frame_time = 0; g_frame_valid = false;
    ++g_mouse_snapshot.active_epoch;
    g_mouse_snapshot.published_us = 0;
    g_mouse_snapshot.accumulated_x = g_mouse_snapshot.accumulated_y = 0;
    g_mouse_snapshot.dx = g_mouse_snapshot.dy = 0;
    g_mouse_snapshot.active = g_pc_active && !g_menu_mode;
}

bool KeyDown(uint32_t key) {
    if (key == kMouseWheel) return g_frame_wheel;
    if (key == kMouseWheelUp) return (g_frame_directional & 1) != 0;
    if (key == kMouseWheelDown) return (g_frame_directional & 2) != 0;
    return key && key < g_frame_keys.size() && g_frame_keys[key];
}

void MergePc(Pad& p) {
    p.connected |= g_pc_connected;
    if (!g_pc_active) return;
    auto held = [](unsigned action) {
        const auto& b = g_pc_bindings[action];
        return KeyDown(b.keys[0]) || KeyDown(b.keys[1]);
    };
    for (unsigned i = 0; i < 8; ++i)
        if (!(g_title_screen && i == unsigned(PcAction::Start)) && held(i)) p.buttons |= uint16_t(1u << i);
    for (unsigned i = 0; i < 8; ++i) if (held(i + 8)) p.analog[i] = 255;
    const bool forward = held(unsigned(PcAction::MoveForward)), backward = held(unsigned(PcAction::MoveBackward));
    const bool left = held(unsigned(PcAction::MoveLeft)), right = held(unsigned(PcAction::MoveRight));
    if (forward || backward || left || right) {
        int x = int(right) - int(left);
        int y = int(forward) - int(backward);
        int scale = x && y ? 23170 : 32767;
        p.lx = int16_t(x * scale); p.ly = int16_t(y * scale);
    }
    if (g_mouse_to_stick && (g_frame_rx || g_frame_ry)) { p.rx = g_frame_rx; p.ry = g_frame_ry; }
}

void AddPad(SDL_JoystickID id) {
    for (SDL_Gamepad* pad : g_pads)
        if (pad && SDL_GetGamepadID(pad) == id) return;
    SDL_Gamepad** slot = std::find(std::begin(g_pads), std::end(g_pads), nullptr);
    if (slot == std::end(g_pads)) return;
    *slot = SDL_OpenGamepad(id);
    g_previous_physical[slot - g_pads] = {};
    g_selection_previous[slot - g_pads] = ReadPhysical(int(slot - g_pads));
    g_pad_blocked[slot - g_pads] = 0;
    const char* name = *slot ? SDL_GetGamepadName(*slot) : SDL_GetError();
    LOGI("input: controller %d %s: %s", int(slot - g_pads) + 1, *slot ? "plugged in" : "failed to open", name ? name : "");
}

void RemovePad(SDL_JoystickID id) {
    for (int i = 0; i < 4; i++) {
        if (!g_pads[i] || SDL_GetGamepadID(g_pads[i]) != id) continue;
        SDL_CloseGamepad(g_pads[i]);
        g_pads[i] = nullptr;
        g_previous_physical[i] = {};
        g_selection_previous[i] = {};
        g_pad_blocked[i] = 0;
        if (PhysicalPort(g_pad_capture_port) == i) FinishPadCapture(kPadCaptureCancelled);
        if (g_device_port == i) Device(false);
        LOGI("input: controller %d unplugged", i + 1);
    }
}

// once a millisecond at most, however many ports and threads read
bool UpdatePads() {
    static uint64_t last = 0;
    uint64_t now = SDL_GetTicks();
    if (!g_sdl || now == last) return false;
    last = now;
    // SDL_PollEvent on the window thread owns the queue. Guest queries must
    // never pump it or drain keyboard, pointer and quit events.
    return true;
}

}  // namespace

void GamepadEvent(const SDL_Event& event) {
    std::lock_guard lock(g_lock);
    if (!g_sdl) return;
    if (event.type == SDL_EVENT_GAMEPAD_ADDED) AddPad(event.gdevice.which);
    else if (event.type == SDL_EVENT_GAMEPAD_REMOVED) RemovePad(event.gdevice.which);
}

PcBindings DefaultPcBindings() { return kDefaultBindings; }

PadBindings DefaultPadBindings() { return kDefaultPadBindings; }
PadBindings GetPadBindings(int port) {
    std::lock_guard lock(g_lock);
    return port >= 0 && port < 4 ? g_pad_bindings[port] : kDefaultPadBindings;
}
bool SetPadBindings(int port, const PadBindings& bindings) {
    if (port < 0 || port >= 4) return false;
    uint32_t mask = 0;
    for (auto button : bindings) {
        if (button >= bindings.size() || (mask & (1u << button))) return false;
        mask |= 1u << button;
    }
    std::lock_guard lock(g_lock);
    if (g_pad_bindings[port] == bindings) return true;
    UpdatePads();
    if (g_pad_capture_port == port) FinishPadCapture(kPadCaptureCancelled);
    const int physical = PhysicalPort(port);
    if (physical >= 0) g_pad_blocked[physical] |= ButtonMask(ReadPhysical(physical), 0);
    g_pad_bindings[port] = bindings;
    ++g_pad_revision;
    return true;
}
bool BeginPadCapture(int port) {
    std::lock_guard lock(g_lock);
    UpdatePads();
    FinishPadCapture(0);
    const int physical = PhysicalPort(port);
    const Pad raw = ReadPhysical(physical);
    if (port < 0 || port >= 4 || !raw.connected) return false;
    g_pad_capture_port = port;
    g_pad_capture_ready = !ButtonMask(raw);
    return true;
}
void CancelPadCapture() {
    std::lock_guard lock(g_lock);
    FinishPadCapture(g_pad_capture_port >= 0 ? kPadCaptureCancelled : 0);
}
bool PadCapturing() { std::lock_guard lock(g_lock); return g_pad_capture_port >= 0; }
uint32_t TakePadCapture() {
    std::lock_guard lock(g_lock);
    const auto result = g_pad_captured;
    g_pad_captured = 0;
    return result;
}

DeviceSnapshot GetLastDevice() { std::lock_guard lock(g_lock); return g_device; }
ControllerPromptSnapshot GetControllerPromptSnapshot() {
    return GetControllerPromptSnapshot(-1);
}
ControllerPromptSnapshot GetControllerPromptSnapshot(int owner) {
    std::lock_guard lock(g_lock);
    ControllerPromptSnapshot result{g_device, kDefaultPadBindings};
    result.device.revision += g_pad_revision;
    if (!g_menu_mode && owner >= 0 && owner < 4) {
        const int physical = PhysicalPort(owner);
        const bool connected = physical >= 0 && g_pads[physical] && SDL_GamepadConnected(g_pads[physical]);
        result.device.controller = physical >= 0 && (owner != 0 || connected || !g_pc_connected);
        result.device.family = connected ? Family(SDL_GetGamepadType(g_pads[physical])) : ControllerFamily::Xbox;
        if (result.device.controller) result.bindings = g_pad_bindings[owner];
        return result;
    }
    const int port = g_device_port < 0 ? -1 : g_device_port + int(g_coop_keyboard);
    if (!g_menu_mode && g_device.controller && port >= 0 && port < 4) result.bindings = g_pad_bindings[port];
    return result;
}
ControllerFamily GetControllerFamily(int port) {
    std::lock_guard lock(g_lock);
    UpdatePads();
    port = PhysicalPort(port);
    if (port < 0 || !g_pads[port] || !SDL_GamepadConnected(g_pads[port]))
        return ControllerFamily::Xbox;
    return Family(SDL_GetGamepadType(g_pads[port]));
}
void NotePcActivity(bool pointer_motion) {
    std::lock_guard lock(g_lock);
    if (pointer_motion) EnablePointer(true);
    Device(false);
}
PointerSnapshot GetPointerSnapshot() { std::lock_guard lock(g_lock); return g_pointer; }

void SetMenuMode(bool enabled) {
    std::lock_guard lock(g_lock);
    if (g_menu_mode == enabled) return;
    if (g_pad_capture_port >= 0) FinishPadCapture(kPadCaptureCancelled);
    for (int port = 0; port < 4; ++port) if (g_pad_bindings[port] != kDefaultPadBindings) {
        const int physical = PhysicalPort(port);
        if (physical >= 0) g_pad_blocked[physical] |= ButtonMask(ReadPhysical(physical), 0);
    }
    g_menu_mode = enabled;
    ++g_pad_revision;
    g_held.fill(false); g_pressed.fill(false); g_frame_keys.fill(false);
    ResetMouse(); ResetPointer();
}

void SetTitleScreen(bool enabled) {
    std::lock_guard lock(g_lock);
    g_title_screen = enabled;
}

void PointerPosition(int32_t x, int32_t y, uint32_t width, uint32_t height, bool motion) {
    std::lock_guard lock(g_lock);
    if (g_pointer.x == x && g_pointer.y == y && g_pointer.width == width && g_pointer.height == height) return;
    const bool moved = g_pointer.x != x || g_pointer.y != y;
    const bool resized = g_pointer.width != width || g_pointer.height != height;
    if (resized) ResetPointer();
    g_pointer.x = x; g_pointer.y = y; g_pointer.width = width; g_pointer.height = height;
    ++g_pointer.sequence;
    if (g_pc_active && motion && moved && !resized) { EnablePointer(true); Device(false); }
}

void PointerButton(uint32_t key, bool down) {
    std::lock_guard lock(g_lock);
    if (!g_pointer.active || (key != 1 && key != 2 && key != 0x1B)) return;
    if (!g_pointer.enabled && key != 0x1B) return;
    unsigned slot = key == 1 ? 0 : key == 2 ? 1 : 2;
    if (down && !g_pointer_held[slot]) {
        if (slot == 0) {
            ++g_pointer.left_presses;
            g_pointer.left_x = g_pointer.x; g_pointer.left_y = g_pointer.y;
            g_pointer.left_width = g_pointer.width; g_pointer.left_height = g_pointer.height;
        }
        else if (slot == 1) ++g_pointer.right_presses;
        else ++g_pointer.back_presses;
        ++g_pointer.sequence; Device(false);
    }
    g_pointer_held[slot] = down;
}

void PointerWheel(int32_t delta) {
    std::lock_guard lock(g_lock);
    if (!g_pointer.active || !g_pointer.enabled || !delta) return;
    g_pointer.wheel = std::clamp(g_pointer.wheel, INT64_MIN + int64_t(INT32_MAX) + 1,
                               INT64_MAX - int64_t(INT32_MAX)) + delta;
    ++g_pointer.sequence; Device(false);
}

bool BindingKeysOverlap(uint32_t a, uint32_t b) {
    return a && b && (a == b || (a == kMouseWheel && b >= kMouseWheel && b <= kMouseWheelDown) ||
                     (b == kMouseWheel && a >= kMouseWheel && a <= kMouseWheelDown));
}

bool PcActionDown(PcAction action) {
    std::lock_guard lock(g_lock);
    const auto index = unsigned(action);
    if (!g_pc_active || g_menu_mode || g_title_screen || index >= g_pc_bindings.size()) return false;
    const auto& keys = g_pc_bindings[index].keys;
    return KeyDown(keys[0]) || KeyDown(keys[1]);
}

bool PcKeyDown(uint32_t key) {
    std::lock_guard lock(g_lock);
    return g_pc_active && !g_menu_mode && !g_title_screen && KeyDown(key);
}

PcBindings GetPcBindings() {
    std::lock_guard lock(g_lock);
    return g_pc_bindings;
}

bool SetPcBindings(const PcBindings& bindings) {
    for (unsigned i = 0; i < bindings.size(); ++i) {
        for (uint32_t key : bindings[i].keys) {
            if (!key) continue;
            if (key > kMouseWheelDown || key == 0x70 || key == 0x72 || key == 0x79 || key == 0x5B || key == 0x5C) return false;
            for (unsigned j = 0; j < i; ++j)
                for (uint32_t other : bindings[j].keys) if (BindingKeysOverlap(key, other)) return false;
        }
    }
    std::lock_guard lock(g_lock);
    g_pc_bindings = bindings;
    g_held.fill(false); g_pressed.fill(false); g_frame_keys.fill(false);
    ResetMouse();
    return true;
}

void SetCoopKeyboard(bool enabled) {
    std::lock_guard lock(g_lock);
    if (g_coop_keyboard == enabled) return;
    for (auto* pad : g_pads) if (pad) SDL_RumbleGamepad(pad, 0, 0, 0);
    if (g_pad_capture_port >= 0) FinishPadCapture(kPadCaptureCancelled);
    for (int physical = 0; physical < 4; ++physical) {
        const int old_port = physical + int(g_coop_keyboard), new_port = physical + int(enabled);
        if ((old_port < 4 && g_pad_bindings[old_port] != kDefaultPadBindings) ||
            (new_port < 4 && g_pad_bindings[new_port] != kDefaultPadBindings))
            g_pad_blocked[physical] |= ButtonMask(ReadPhysical(physical), 0);
    }
    g_coop_keyboard = enabled;
    ++g_pad_revision;
    g_held.fill(false); g_pressed.fill(false); g_frame_keys.fill(false);
    ResetMouse(); ResetPointer();
}

void SetSinglePlayerController(bool enabled) {
    std::lock_guard lock(g_lock);
    if (g_single_player_controller == enabled) return;
    g_single_player_controller = enabled;
    g_selection_baseline = true;
}

void SetActive(bool active) {
    std::lock_guard lock(g_lock);
    bool changed = active != g_pc_active;
    g_pc_active = active;
    if (changed) { ResetMouse(); ResetPointer(); }
    if (!active) {
        g_held.fill(false); g_pressed.fill(false); g_frame_keys.fill(false);
        g_menu_key_held.fill(false); // Key-up can belong to another window after focus loss.
    }
}

void SetForeground(bool foreground) {
    std::lock_guard lock(g_lock);
    if (g_foreground == foreground) return;
    g_foreground = foreground;
    g_selection_baseline = true; // Sample after SDL pumps any queued background input.
}

MouseSnapshot GetMouseSnapshot() {
    std::lock_guard lock(g_lock);
    return g_mouse_snapshot;
}

void SetMouseToStick(bool enabled) {
    std::lock_guard lock(g_lock);
    if (g_mouse_to_stick == enabled) return;
    g_mouse_to_stick = enabled;
    ResetMouse();
}

void Key(uint32_t key, bool down, bool repeat, bool modified) {
    std::lock_guard lock(g_lock);
    if (key >= g_held.size()) return;
    const bool fresh = down && !repeat && !g_menu_key_held[key];
    g_menu_key_held[key] = down;
    if (!g_pc_active) return;
    if (g_menu_mode && !g_pointer.enabled && (key == 1 || key == 2 || key == 4 || key == 5 || key == 6)) {
        g_held[key] = g_pressed[key] = g_frame_keys[key] = false;
        return;
    }
    const bool ordinary = key == 8 || key == 9 || key == 13 || key == 27 ||
        (key >= 0x20 && key <= 0x28) || key == 0x2D || key == 0x2E ||
        (key >= '0' && key <= '9') || (key >= 'A' && key <= 'Z') ||
        (key >= 0x60 && key <= 0x87 && key != 0x70 && key != 0x72 && key != 0x79) ||
        (key >= 0xBA && key <= 0xC0) || (key >= 0xDB && key <= 0xDF) || key == 0xE2;
    const bool shortcut = modified || g_menu_key_held[0x10] || g_menu_key_held[0x11] || g_menu_key_held[0x12] ||
        g_menu_key_held[0x5B] || g_menu_key_held[0x5C] ||
        std::any_of(g_menu_key_held.begin() + 0xA0, g_menu_key_held.begin() + 0xA6, [](bool held) {return held;});
    if (g_pointer.active && fresh && ordinary && !shortcut) ++g_pointer.key_presses;
    if (down) Device(false);
    if (g_menu_mode && (key == 1 || key == 2 || key == 0x1B)) return;
    if (down && !g_held[key]) g_pressed[key] = true;
    g_held[key] = down;
}

void Mouse(int32_t dx, int32_t dy) {
    std::lock_guard lock(g_lock);
    if (!g_pc_active || g_menu_mode) return;
    if (dx || dy) { EnablePointer(true); Device(false); }
    g_mouse_x = std::clamp(g_mouse_x + dx, int64_t(INT32_MIN), int64_t(INT32_MAX));
    g_mouse_y = std::clamp(g_mouse_y + dy, int64_t(INT32_MIN), int64_t(INT32_MAX));
}

void Wheel(int32_t delta) {
    std::lock_guard lock(g_lock);
    if (!g_pc_active || g_menu_mode || !delta) return;
    Device(false);
    const uint64_t counts = g_wheel_remainder + uint64_t(std::abs(int64_t(delta)));
    g_wheel_remainder = uint32_t(counts % 120);
    if (counts >= 120) g_wheel_pending = true; // Coalesce bursts instead of queuing delayed switches.
    const int64_t directional = int64_t(g_directional_remainder) + delta;
    if (directional >= 120) g_directional_pending |= 1;
    if (directional <= -120) g_directional_pending |= 2;
    g_directional_remainder = int32_t(directional % 120);
}

void SetWheelPulseDuration(uint32_t microseconds) {
    std::lock_guard lock(g_lock);
    const uint32_t duration = std::min(microseconds, 1000000u);
    if (g_wheel_duration == duration) return;
    g_wheel_duration = duration; ResetWheel();
}

void AdvanceFrame(uint64_t now_us) {
    std::lock_guard lock(g_lock);
    if (!g_pc_active || (g_frame_valid && now_us <= g_frame_time)) return;
    for (size_t i = 0; i < g_held.size(); ++i) g_frame_keys[i] = g_held[i] || g_pressed[i];
    g_pressed.fill(false);
    uint64_t elapsed = g_frame_valid ? now_us - g_frame_time : 0;
    if (elapsed > 250000) ResetWheel();
    // Each direction uses the same native minimum-hold contract as legacy wheel bindings.
    for (unsigned i = 0; i < 2; ++i) {
        const uint8_t bit = uint8_t(1u << i);
        if (g_frame_directional & bit) {
            if (now_us - g_directional_started[i] >= g_wheel_duration) g_frame_directional &= uint8_t(~bit);
        } else if (g_directional_pending & bit) {
            g_frame_directional |= bit; g_directional_pending &= uint8_t(~bit); g_directional_started[i] = now_us;
        }
    }
    if (g_frame_wheel) {
        // Publish a released frame before another pulse, including one queued while held.
        if (now_us - g_wheel_started >= g_wheel_duration) g_frame_wheel = false;
    } else if (g_wheel_pending) {
        g_frame_wheel = true; g_wheel_pending = false; g_wheel_started = now_us;
    }
    auto axis = [&](int64_t delta) {
        // shortcut: mouse velocity drives the original stick; calibrate against the game's dead zone/camera limits.
        if (!elapsed || elapsed > 250000) return int16_t(0);
        return int16_t(std::clamp(double(delta) * 17066667.0 / double(elapsed), -32768.0, 32767.0));
    };
    g_frame_rx = axis(g_mouse_x); g_frame_ry = axis(-g_mouse_y);
    ++g_mouse_snapshot.generation;
    if (elapsed > 250000) {
        ++g_mouse_snapshot.active_epoch;
        g_mouse_snapshot.accumulated_x = g_mouse_snapshot.accumulated_y = 0;
    }
    g_mouse_snapshot.published_us = now_us;
    g_mouse_snapshot.dx = elapsed && elapsed <= 250000 ? int32_t(g_mouse_x) : 0;
    g_mouse_snapshot.dy = elapsed && elapsed <= 250000 ? int32_t(g_mouse_y) : 0;
    g_mouse_snapshot.accumulated_x += uint64_t(int64_t(g_mouse_snapshot.dx));
    g_mouse_snapshot.accumulated_y += uint64_t(int64_t(g_mouse_snapshot.dy));
    g_mouse_snapshot.active = !g_menu_mode;
    g_mouse_x = g_mouse_y = 0; g_frame_time = now_us; g_frame_valid = true;
}

void Init() {
#ifdef XBE_RELEASE
    SDL_SetLogOutputFunction(ReportSdlError, nullptr);
    SDL_SetHintWithPriority(SDL_HINT_LOGGING, "error", SDL_HINT_OVERRIDE);
#endif
    { std::lock_guard lock(g_lock); g_pc_connected = true; }
    SDL_SetHint(SDL_HINT_JOYSTICK_ALLOW_BACKGROUND_EVENTS, "1");
    if (!SDL_InitSubSystem(SDL_INIT_GAMEPAD)) {
        LOGE("input: SDL failed to start, no controllers: %s", SDL_GetError());
        return;
    }
    int v = SDL_GetVersion();
    LOGI("input: SDL %d.%d.%d", SDL_VERSIONNUM_MAJOR(v), SDL_VERSIONNUM_MINOR(v), SDL_VERSIONNUM_MICRO(v));
    std::lock_guard lock(g_lock);
    g_sdl = true;
    int count = 0;
    if (SDL_JoystickID* ids = SDL_GetGamepads(&count)) {
        for (int i = 0; i < count; i++) AddPad(ids[i]);
        SDL_free(ids);
    }
}

Pad Poll(int port, bool notify_title) {
    Pad p;
    {
        std::lock_guard lock(g_lock);
        const bool updated = UpdatePads();
        if (port == 0) SelectSinglePlayerController(updated);
        const int physical = PhysicalPort(port);
        p = ReadPhysical(physical);
        if (logx::SessionEnabled() && port >= 0 && port < 4) {
            static uint32_t previous[4]{~0u, ~0u, ~0u, ~0u};
            const uint32_t state = ButtonMask(p) | (uint32_t(p.connected) << 16);
            if (state != previous[port]) {
                LOGI("input: guest_port=%d physical_port=%d connected=%u buttons=%04X menu=%u pc_active=%u capture_port=%d", port, physical, unsigned(p.connected), ButtonMask(p), unsigned(g_menu_mode), unsigned(g_pc_active), g_pad_capture_port);
                previous[port] = state;
            }
        }
        if (physical >= 0 && (!g_single_player_controller || physical == 0)) PhysicalActivity(p, physical);
        if (CapturePad(port, p)) { const bool connected = p.connected; p = {}; p.connected = connected; }
        else { FilterPad(port, physical, p); if (port == 0) MergePc(p); }
    }
    if (notify_title && app::kGame.pad) app::kGame.pad(port, p);
    return p;
}

// the motors run until set again
void Rumble(int port, uint16_t left, uint16_t right) {
    if (app::kGame.rumble) app::kGame.rumble(port, left, right);
    std::lock_guard lock(g_lock);
    UpdatePads();
    port = PhysicalPort(port);
    if (port >= 0 && g_pads[port] && SDL_GamepadConnected(g_pads[port])) SDL_RumbleGamepad(g_pads[port], left, right, 0);
}

}  // namespace input
