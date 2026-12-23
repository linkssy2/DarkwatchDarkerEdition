#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <imgui.h>
#include <algorithm>
#include <cfloat>
#include <cstdlib>
#include <mutex>
#include "app/app.h"
#include "core/input.h"
#include "common/controls.h"
#include "common/graphics.h"
#include "common/online_notifications.h"
#include "common/online_menu.h"
#include "online_guide/xbe_xrevive_popups_ui.inc"
#include "online_guide/xbe_online_guide_input.h"

static std::filesystem::path DarkwatchGuideDataPath() { return app::ExeDir(); }
static bool xbox_KeyboardMode() { return !input::GetLastDevice().controller; }
static std::array<std::atomic<bool>,4> guide_release_gate{};
void TrialGraphicsInputChanged() {
    input::SetActive(false);
    DarkwatchGraphicsReleasePad();
    for(auto& gate:guide_release_gate) gate=true;
}
#include "online_guide/xbe_online_guide_ui.inc"

bool DarkwatchOnlineGuideOpen() { return TrialOnlineGuideOpen(); }
bool DarkwatchOnlineHost(){
    const bool queued=trial_online::GuideClient().Submit({trial_online::Action::HostSession});
    TrialOnlineGuideSetOpen(true);return queued;
}
void DarkwatchOnlineInvites(){trial_online_invites_open=true;TrialOnlineGuideSetOpen(true);}
void DarkwatchOnlineWindow(void* window) {
    DarkwatchGraphicsWindow(window);
    rexglue_guide::ui::ConfigureFonts(ImGui::GetIO().Fonts);
}
void DarkwatchOnlineFinalize() { rexglue_guide::ui::FinalizeGamerpics(); }
bool DarkwatchOnlineMessage(void* window,uint32_t message,uintptr_t wp,intptr_t lp,intptr_t* result) {
    if (TrialOnlineGuideHotkey(message,wp,lp)) { *result=0; return true; }
    if (TrialOnlineGuideOpen() || DarkwatchOnlineMenuVisible()) {
        if (message==WM_SYSKEYDOWN && wp==VK_F4) PostMessageW(static_cast<HWND>(window),WM_CLOSE,0,0);
        if ((message>=WM_KEYFIRST && message<=WM_KEYLAST) || (message>=WM_MOUSEFIRST && message<=WM_MOUSELAST) || message==WM_INPUT) {
            *result=0; return true;
        }
    }
    return darkwatch::ControlsMessage(window,message,wp,lp,result);
}
bool DarkwatchOnlinePad(int port,input::Pad& pad) {
    if (!TrialOnlineGuideOpen() && !DarkwatchOnlineMenuVisible()) {
        if(port<0 || port>=4 || !guide_release_gate[port]) return false;
        bool held=pad.buttons!=0 || std::abs(int(pad.lx))>16000 || std::abs(int(pad.ly))>16000;
        for(auto value:pad.analog) held|=value>30;
        if(!held){guide_release_gate[port]=false;return false;}
    }
    if(DarkwatchOnlineMenuVisible() && port>=0 && port<4)guide_release_gate[port]=true;
    const bool connected=pad.connected; pad={}; pad.connected=connected; return true;
}
static void GuidePadNavigation(bool open) {
    auto& io=ImGui::GetIO();
    static bool was_open=false;
    static std::array<bool,4> ready{};
    if(!open){
        // Settings already publishes the D-pad and A/B on every non-Guide
        // frame. A second writer would turn a hold into alternating edges.
        if(was_open){
            io.AddKeyEvent(ImGuiKey_GamepadL1,false);
            io.AddKeyEvent(ImGuiKey_GamepadR1,false);
            ready.fill(false);
            was_open=false;
        }
        return;
    }
    was_open=true;
    // The Win32 ImGui backend has controller navigation disabled. Poll without
    // title callbacks to avoid recursion, and combine local Guide navigation.
    input::Pad combined{};
    if(io.AppFocusLost) ready.fill(false);
    else for(int port=0;port<4;++port){
        const auto p=input::Poll(port,false);
        // A held to open the invite page must not select its first entry.
        if(!ready[port]){
            ready[port]=!(p.buttons&15) && std::abs(int(p.lx))<=16000 && std::abs(int(p.ly))<=16000 &&
                p.analog[0]<=30 && p.analog[1]<=30 && p.analog[4]<=30 && p.analog[5]<=30;
            continue;
        }
        combined.buttons|=p.buttons;
        for(int i=0;i<8;++i)combined.analog[i]=std::max(combined.analog[i],p.analog[i]);
        if(p.ly>16000)combined.buttons|=1; if(p.ly<-16000)combined.buttons|=2;
        if(p.lx<-16000)combined.buttons|=4; if(p.lx>16000)combined.buttons|=8;
    }
    io.BackendFlags|=ImGuiBackendFlags_HasGamepad;
    const ImGuiKey directions[]={ImGuiKey_GamepadDpadUp,ImGuiKey_GamepadDpadDown,ImGuiKey_GamepadDpadLeft,ImGuiKey_GamepadDpadRight};
    for(int i=0;i<4;++i)io.AddKeyEvent(directions[i],(combined.buttons&(1<<i))!=0);
    io.AddKeyEvent(ImGuiKey_GamepadFaceDown,combined.analog[0]>30);
    io.AddKeyEvent(ImGuiKey_GamepadFaceRight,combined.analog[1]>30);
    io.AddKeyEvent(ImGuiKey_GamepadL1,combined.analog[5]>30);
    io.AddKeyEvent(ImGuiKey_GamepadR1,combined.analog[4]>30);
}
void DarkwatchOnlineNotificationsDraw() {
    const bool open=TrialOnlineGuideOpen();
    if(open){
        ImGui::SetNextFrameWantCaptureKeyboard(true);
        ImGui::SetNextFrameWantCaptureMouse(true);
        app::SetMenuPointer(true); input::SetActive(false);
    }
    GuidePadNavigation(open);
    TrialOnlineGuideUi(); TrialXrevivePopupsUi();
}
