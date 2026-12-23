#undef NDEBUG
#include <cassert>
#include <cstdio>
#include "common/online_notifications.cpp"
static bool active=true,pointer=false;static int controls=0,releases=0;
static std::array<input::Pad,4> pads{};
static unsigned polled=0;
namespace input {
void SetActive(bool value){active=value;}
DeviceSnapshot GetLastDevice(){return {1,true,ControllerFamily::Xbox};}
Pad Poll(int port,bool notify){
    assert(!notify && port>=0 && port<4);
    polled|=1u<<port;
    return pads[port];
}
}
namespace app {
std::filesystem::path ExeDir(){return std::filesystem::temp_directory_path()/"darkwatch-guide-host-fixture";}
void SetMenuPointer(bool enabled){pointer=enabled;}
}
namespace darkwatch {
bool ControlsMessage(void*,uint32_t,uintptr_t,intptr_t,intptr_t*){++controls;return false;}
}
static bool menu_visible=false;
bool DarkwatchOnlineMenuVisible(){return menu_visible;}
void DarkwatchGraphicsWindow(void*){}
void DarkwatchGraphicsReleasePad(){++releases;}
uint64_t TrialGuidePictureTexture(const uint8_t*,size_t,uint64_t){return 0;}
namespace rexglue_guide {
struct GuideFixture {
    static void Navigation(){
        ImGui::CreateContext();
        auto& io=ImGui::GetIO();io.IniFilename=nullptr;io.DisplaySize={1280,720};
        io.ConfigFlags|=ImGuiConfigFlags_NavEnableGamepad;
        DarkwatchOnlineWindow(nullptr);io.Fonts->Build();DarkwatchOnlineFinalize();
        for(auto& pad:pads)pad.connected=true;
        GuideDialog guide;
        const ImGuiKey shared[]={ImGuiKey_GamepadDpadUp,ImGuiKey_GamepadDpadDown,
            ImGuiKey_GamepadDpadLeft,ImGuiKey_GamepadDpadRight,ImGuiKey_GamepadFaceDown,
            ImGuiKey_GamepadFaceRight};
        bool settings_a=false;
        // Same event timing as DrawUi. Keep the client and all account actions offline.
        auto frame=[&]{
            ImGui::NewFrame();
            const bool open=DarkwatchOnlineGuideOpen();
            if(!open)for(auto key:shared)io.AddKeyEvent(key,settings_a&&key==ImGuiKey_GamepadFaceDown);
            polled=0;
            GuidePadNavigation(open);
            assert(polled==(open?15u:0u));
            if(open)guide.Frame({},[](trial_online::Command){assert(false);return false;});
            ImGui::Render();
        };
        auto hold=[&](uint8_t& button){
            button=255;for(int i=0;i<36;++i)frame();button=0;frame();frame();
        };
        intptr_t result=0;
        const int before=releases;
        pads[0].analog[0]=255; // A used to enter the Guide must not also choose Sign In.
        assert(DarkwatchOnlineMessage(nullptr,WM_KEYDOWN,VK_F10,0,&result));
        assert(DarkwatchOnlineMessage(nullptr,WM_KEYDOWN,VK_F10,1LL<<30,&result));
        assert(DarkwatchOnlineGuideOpen()&&releases==before+1);
        frame();frame();assert(guide.pad_&&guide.blade_==2&&ImGui::GetDrawData()->TotalVtxCount>0);
        assert(!ImGui::IsKeyDown(ImGuiKey_GamepadFaceDown)&&guide.Current().kind==PageKind::kHome);
        pads[0].analog[0]=0;frame();frame();
        hold(pads[0].analog[5]);assert(guide.blade_==1);
        hold(pads[1].analog[4]);assert(guide.blade_==2);
        pads[2].ly=-30000;frame();frame();pads[2].ly=0;frame();frame();
        assert(guide.Current().selected==1);
        for(int i=0;i<4;++i){pads[3].buttons=2;frame();frame();pads[3].buttons=0;frame();frame();}
        assert(guide.list_.rows[guide.Current().selected].label=="Credits");
        hold(pads[1].analog[0]);assert(guide.Current().kind==PageKind::kCredits);
        hold(pads[1].analog[1]);assert(guide.Current().kind==PageKind::kHome&&DarkwatchOnlineGuideOpen());
        pads[1].analog[1]=255;frame();frame();
        assert(!DarkwatchOnlineGuideOpen()&&releases==before+2);
        auto held=pads[1];assert(DarkwatchOnlinePad(1,held)&&!held.analog[1]);
        pads[1].analog[1]=0;assert(!DarkwatchOnlinePad(1,pads[1]));
        // Closed Guide must leave settings' held A alone, including the first tap back.
        int presses=0;
        for(int i=0;i<16;++i){
            settings_a=i<6;
            frame();presses+=ImGui::IsKeyPressed(ImGuiKey_GamepadFaceDown,false);
        }
        assert(presses==1&&!ImGui::IsKeyDown(ImGuiKey_GamepadFaceDown));
        // Opening Invites from the lobby should re-arm the gate even after a previous session.
        pads[3].analog[0]=255;
        DarkwatchOnlineInvites();frame();frame();
        assert(guide.blade_==3&&!ImGui::IsKeyDown(ImGuiKey_GamepadFaceDown));
        pads[3].analog[0]=0;frame();frame();
        pads[3].analog[4]=255;frame();frame();
        assert(ImGui::IsKeyDown(ImGuiKey_GamepadR1));
        assert(DarkwatchOnlineMessage(nullptr,WM_KEYDOWN,VK_F10,0,&result));
        frame();frame();
        for(auto key:shared)assert(!ImGui::IsKeyDown(key));
        assert(!ImGui::IsKeyDown(ImGuiKey_GamepadR1)&&!ImGui::IsKeyDown(ImGuiKey_GamepadL1));
        ImGui::DestroyContext();
        std::puts("PASS Guide navigation: four ports, LB/RB, stick, D-pad, A, B, F10 and settings handoff.");
    }
};
}
int main(){
    intptr_t result=1;
    assert(!DarkwatchOnlineMessage(nullptr,WM_KEYDOWN,'W',0,&result)&&controls==1);
    assert(DarkwatchOnlineMessage(nullptr,WM_KEYDOWN,VK_F10,0,&result)&&DarkwatchOnlineGuideOpen()&&!active);
    for(auto msg:{WM_KEYDOWN,WM_KEYUP,WM_CHAR,WM_LBUTTONDOWN,WM_LBUTTONUP,WM_MOUSEWHEEL,WM_INPUT})
        assert(DarkwatchOnlineMessage(nullptr,msg,'A',0,&result)&&controls==1);
    for(int port=0;port<4;++port){input::Pad p;p.connected=true;p.buttons=0xffff;p.analog[0]=255;p.lx=12000;
        assert(DarkwatchOnlinePad(port,p)&&p.connected&&!p.buttons&&!p.analog[0]&&!p.lx);}
    assert(DarkwatchOnlineMessage(nullptr,WM_KEYDOWN,VK_F10,0,&result)&&!DarkwatchOnlineGuideOpen());
    assert(releases==2);
    for(int port=0;port<4;++port){input::Pad p;p.connected=true;p.analog[1]=255;
        assert(DarkwatchOnlinePad(port,p)&&p.connected&&!p.analog[1]);
        p.lx=-18000;assert(DarkwatchOnlinePad(port,p)&&!p.lx);
        p.ly=18000;assert(DarkwatchOnlinePad(port,p)&&!p.ly);
        p.ly=12000;
        assert(!DarkwatchOnlinePad(port,p));p.analog[1]=255;assert(!DarkwatchOnlinePad(port,p)&&p.analog[1]==255);}
    assert(!DarkwatchOnlineMessage(nullptr,WM_KEYDOWN,'W',0,&result)&&controls==2);
    menu_visible=true;
    assert(DarkwatchOnlineMessage(nullptr,WM_KEYDOWN,'W',0,&result));
    for(int port=0;port<4;++port){input::Pad p;p.connected=true;p.analog[0]=255;
        assert(DarkwatchOnlinePad(port,p)&&p.connected&&!p.analog[0]);}
    menu_visible=false;
    for(int port=0;port<4;++port){input::Pad p;p.connected=true;p.analog[0]=255;
        assert(DarkwatchOnlinePad(port,p)&&!p.analog[0]);assert(!DarkwatchOnlinePad(port,p));}
    rexglue_guide::GuideFixture::Navigation();
    std::puts("PASS production Guide host: keyboard/mouse capture, four pad ports, connected state, close-button release gates and restored input.");
}
