#include "online_menu.h"
#if defined(DARKWATCH_PRIVATE_ONLINE) || defined(DARKWATCH_ONLINE)
#include "online_system_link.h"
#include "online_native_setup.h"
#include "online_guide/xbe_online_guide_input.h"
#include "character_selection.h"
#include "character_runtime.h"
#include "graphics_view.h"
#include "settings_skin.h"
#include "menu_cursor.h"
#include "app/app.h"
#include "core/input.h"
#include <imgui.h>
#include <algorithm>
#include <string>
bool DarkwatchOnlineHost();
void DarkwatchOnlineInvites();

bool DarkwatchOnlineMenuVisible() { return darkwatch::system_link::menu_visible.load(); }
void DarkwatchOnlineMenuDraw() {
    using namespace darkwatch::system_link;
    static unsigned selected=0,held=0;
    static bool released=false,live=false;
    static uint64_t guide_epoch=0;
    // The lobby polls directly. Wait for the Guide's closing button to lift.
    const auto epoch=trial_online_guide_epoch.load();
    if(epoch!=guide_epoch){guide_epoch=epoch;released=false;held=0;}
    if(TakeOpen()){selected=0;held=0;released=false;live=false;}
    if(auto completed=darkwatch::native_setup::TakeCompleted()){
        if(*completed)DarkwatchOnlineHost();else Start(1,MenuMode());
    }
    if(!DarkwatchOnlineMenuVisible())return;
    const auto session=Snapshot();
    auto& io=ImGui::GetIO();const auto size=io.DisplaySize;
    if(size.x<=0 || size.y<=0)return;
    ImGui::SetNextFrameWantCaptureKeyboard(true);ImGui::SetNextFrameWantCaptureMouse(true);
    input::SetActive(false);app::SetMenuPointer(true);
    const auto pad=input::Poll(0,false);
    unsigned keys=(pad.buttons&3)|(pad.ly>16000?1:pad.ly<-16000?2:0)|
        (pad.analog[0]>30?4:0)|(pad.analog[1]>30?8:0);
    if(ImGui::IsKeyDown(ImGuiKey_UpArrow))keys|=1;
    if(ImGui::IsKeyDown(ImGuiKey_DownArrow))keys|=2;
    if(ImGui::IsKeyDown(ImGuiKey_Enter)||ImGui::IsKeyDown(ImGuiKey_Space))keys|=4;
    if(ImGui::IsKeyDown(ImGuiKey_Escape))keys|=8;
    if(!keys)released=true;
    const unsigned pressed=io.AppFocusLost||!released?0:keys&~held;held=keys;
    const bool characters=DarkwatchCharacterContentReady();
    const bool lobby=session.lobby_role!=0;
    const auto settings=darkwatch::lobby::Snapshot();
    const bool options=lobby&&settings.active;
    const unsigned count=session.can_start?unsigned(characters?5:4):
        unsigned(lobby && session.lobby_role==1?3:2)+(options?1u+(characters?1u:0u):0u);
    selected=std::min(selected,count-1);
    if(pressed&1)selected=(selected+count-1)%count;
    if(pressed&2)selected=(selected+1)%count;
    const float scale=std::min(size.x/960.f,size.y/540.f);
    const ImVec2 origin{(size.x-700*scale)/2,(size.y-460*scale)/2};
    ImGui::SetNextWindowPos({0,0});ImGui::SetNextWindowSize(size);
    ImGui::PushStyleVar(ImGuiStyleVar_WindowPadding,{0,0});
    ImGui::Begin("Online Multiplayer Setup",nullptr,ImGuiWindowFlags_NoDecoration|ImGuiWindowFlags_NoMove|
        ImGuiWindowFlags_NoSavedSettings|ImGuiWindowFlags_NoBackground|ImGuiWindowFlags_NoScrollWithMouse);
    auto* draw=ImGui::GetWindowDrawList();
    draw->AddRectFilled({0,0},size,IM_COL32(0,0,0,170));
    const auto fonts=darkwatch::skin::Select(darkwatch::view::Snapshot().hd_ui);
    auto* font=fonts.body?fonts.body:ImGui::GetFont();
    darkwatch::skin::Frame(draw,origin,{700*scale,460*scale});
    auto text=[&](const char* label,float y,float height,float width){
        auto extent=font->CalcTextSizeA(height,10000,0,label);
        if(extent.x>width){height*=width/extent.x;extent=font->CalcTextSizeA(height,10000,0,label);}
        draw->AddText(font,height,{size.x/2-extent.x/2,y},IM_COL32(238,225,203,255),label);
    };
    text(MenuMode()==Mode::Campaign?"ONLINE CO-OP":"ONLINE MULTIPLAYER",origin.y-28*scale,25*scale,650*scale);
    unsigned row=0;
    auto button=[&](const std::string& label){
        const unsigned index=row++;
        ImVec2 at{origin.x+125*scale,origin.y+((options?200:lobby?176:76)+index*(options?34:49))*scale},extent{450*scale,(options?29:39)*scale};
        ImGui::PushID(int(index));ImGui::SetCursorPos(at);
        const bool clicked=ImGui::InvisibleButton("row",extent);
        if(ImGui::IsItemHovered() && (io.MouseDelta.x!=0 || io.MouseDelta.y!=0))selected=index;
        darkwatch::skin::Row(draw,at,{at.x+extent.x,at.y+extent.y},selected==index);
        text(label.c_str(),at.y+(options?7:10)*scale,(options?14:18)*scale,extent.x-20*scale);
        ImGui::PopID();return clicked||((pressed&4)&&selected==index);
    };
    if(session.can_start){
        if(button(live?"XBOX LIVE":"SYSTEM LINK"))live=!live;
        if(characters && button(std::string("CHARACTER: ")+darkwatch::settings::CharacterName(darkwatch::settings::configured_character(0)))){
            auto choices=darkwatch::settings::characters();
            choices[0]=darkwatch::settings::Character((unsigned(choices[0])+1)%darkwatch::settings::kCharacterCount);
            darkwatch::settings::set_characters(choices);
        }
        if(live){
            // Account preparation remains in the guide; match setup stays here.
            if(button("HOST INVITE LOBBY"))darkwatch::native_setup::Begin(MenuMode(),true);
            if(button("JOIN INVITATION"))DarkwatchOnlineInvites();
        }else{
            if(button("HOST"))darkwatch::native_setup::Begin(MenuMode(),false);
            if(button("JOIN"))Start(2,MenuMode());
        }
    }else{
        if(lobby){
            text("LOBBY",origin.y+66*scale,20*scale,560*scale);
            for(unsigned i=0;i<session.members.size();++i)
                text(session.members[i].name.c_str(),origin.y+(options?96+i*20:103+i*27)*scale,16*scale,560*scale);
            if(options){
                const auto& config=settings.config;
                std::string map=config.level;
                for(const auto& entry:settings.maps)if(entry.key==config.level&&!entry.label.empty()){map=entry.label;break;}
                text(map.empty()?"WAITING FOR MATCH SETTINGS":map.c_str(),origin.y+148*scale,16*scale,550*scale);
                auto limit=[](uint32_t value){return value==~0u?std::string("UNLIMITED"):std::to_string(value);};
                const std::string rules=config.mode?std::string(darkwatch::lobby::modes[config.mode])+" / "+limit(config.time)+" MIN / "+limit(config.score):
                    std::string("DIFFICULTY: ")+darkwatch::lobby::difficulties[config.difficulty];
                text(rules.c_str(),origin.y+172*scale,14*scale,550*scale);
                if(characters&&button(std::string("CHARACTER: ")+darkwatch::settings::CharacterName(darkwatch::settings::configured_character(0)))&&!settings.locked){
                    auto choices=darkwatch::settings::characters();choices[0]=darkwatch::settings::Character((unsigned(choices[0])+1)%darkwatch::settings::kCharacterCount);
                    darkwatch::settings::set_characters(choices);darkwatch::lobby::Invalidate();
                }
                if(button(settings.ready?"CANCEL READY":"READY"))darkwatch::lobby::ToggleReady();
            }
            if(session.lobby_role==1 && button(session.match_ready?"START MATCH":"WAITING FOR PLAYERS"))StartMatch();
        }
        if(button(lobby?"LEAVE LOBBY":"CANCEL"))Cancel();
    }
    if(button("BACK")||(pressed&8)){Cancel();if(!session.busy)menu_visible=false;}
    text(session.status.c_str(),origin.y+(options?384:338)*scale,13*scale,560*scale);
    text(input::GetLastDevice().controller?"A: SELECT    B: BACK":"ENTER: SELECT    ESC: BACK",origin.y+(options?408:367)*scale,13*scale,550*scale);
    ImGui::End();ImGui::PopStyleVar();darkwatch::DrawMenuCursor();
}
#else
bool DarkwatchOnlineMenuVisible(){return false;}
void DarkwatchOnlineMenuDraw(){}
#endif
