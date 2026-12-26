#pragma once
#include <cstdint>
#include <string>
#include "core/input.h"

#ifdef DARKWATCH_NATIVE_LINUX
struct SDL_Window;
union SDL_Event;
#endif

namespace darkwatch {
struct ControlsSettings {
    input::PcBindings bindings;
    input::PcBinding pound_keys{};
    std::array<int, 4> pound_buttons{{-1,-1,-1,-1}};
    uint32_t mouse_millidegrees = 50;
    uint32_t zoom_sensitivity_percent = 100;
    std::array<bool, 4> sight_toggle{{true, true, true, true}};
    // -1 preserves the original stick and action-map thresholds.
    std::array<int, 4> aim_deadzone{{-1, -1, -1, -1}};
    bool aim_assistance = true;
    bool aim_centering = true;
    bool hit_marker = false; // Solo: brief X on the crosshair when the player's attack damages an enemy.
    bool carry_all_weapons = false;
    bool keep_starting_revolver = false;
    bool weapon_wheel = true;
    bool jump_cancel_look = true; // Solo: mouse or stick look while a cancelled vampire jump drops.
    std::array<std::array<int, 2>, 4> weapon_buttons{{{{-1, -1}}, {{-1, -1}}, {{-1, -1}}, {{-1, -1}}}};
    std::array<bool, 4> walk_toggle{};
    std::array<int, 4> walk_buttons{{-1, -1, -1, -1}};
    std::array<int, 4> shoulder_buttons{{-1, -1, -1, -1}};
    std::array<int, 4> camera_buttons{{-1, -1, -1, -1}};
};

bool GetCarryAllWeapons();
bool GetKeepStartingRevolver();
ControlsSettings ControlsDefaults();
ControlsSettings ControlsSnapshot();
bool ControlsApply(const ControlsSettings& settings); // Live changes; app::Save persists them.
void ControlsLoad(const void* table);
void ControlsSave(void* table);
void ControlsWalkInput(int port, input::Pad& pad, bool on_foot, bool right_stick, uint32_t owner);

constexpr uint32_t kCaptureCancelled = UINT32_MAX;
constexpr uint32_t kCaptureClear = UINT32_MAX - 1;
constexpr uint32_t kCaptureReserved = UINT32_MAX - 2;
void ControlsBeginCapture();
void ControlsCancelCapture();
bool ControlsCapturing();
uint32_t ControlsTakeCapture(); // 0 pending, a virtual key/kMouseWheel, or a kCapture result.
std::string ControlsKeyName(uint32_t key);
#ifdef DARKWATCH_NATIVE_LINUX
void ControlsEvent(SDL_Window* window, const SDL_Event& event);
#else
bool ControlsMessage(void* window, uint32_t message, uintptr_t wp, intptr_t lp, intptr_t* result);
#endif
} // namespace darkwatch
