#undef NDEBUG
#define DARKWATCH_PRIVATE_ONLINE
#include "common/online_menu.cpp"
#include <cassert>
#include <cstdio>
static input::Pad controller;
static bool content=true;
static unsigned service_hosts=0,invite_pages=0;
namespace darkwatch::language {
static bool russian=false;
bool Russian(){return russian;}
const char* Text(const char* source){
 assert(strcmp(source,"Player Name")!=0);
 return source;
}
}
bool DarkwatchOnlineHost(){++service_hosts;return true;}
void DarkwatchOnlineInvites(){++invite_pages;}
namespace darkwatch::native_setup {
static std::optional<bool> request,complete;
bool Begin(system_link::Mode,bool service){request=service;system_link::menu_visible=false;return true;}
std::optional<bool> TakeCompleted(){auto value=complete;complete.reset();return value;}
}
static std::array<darkwatch::settings::Character,2> choices{};
namespace input { Pad Poll(int,bool){return controller;}void SetActive(bool){}DeviceSnapshot GetLastDevice(){return {};} }
namespace app { void SetMenuPointer(bool){} }
namespace darkwatch {
void DrawMenuCursor(){}
namespace view {Settings Snapshot(uint32_t){return {};}}
namespace settings {
std::array<Character,2> characters(){return choices;}
Character configured_character(unsigned p){return choices[p];}
bool set_characters(std::array<Character,2> value){choices=value;return true;}
}}
bool DarkwatchCharacterContentReady(){return content;}
int main(){
 using namespace darkwatch::system_link;
 darkwatch::lobby::Config config;
 assert(LobbyRules(config)=="DIFFICULTY: COWBOY");
 config.mode=1;
 assert(LobbyRules(config)=="DEATHMATCH - UNLIMITED - UNLIMITED");
 config.time=config.score=5;
 assert(LobbyRules(config)=="DEATHMATCH - 5 MIN - 5");
 std::string map{char(darkwatch::russian::codes[0]),'-',char(darkwatch::russian::codes[32])};
 assert(LobbyMapTitle(map)==map);
 darkwatch::language::russian=true;
 assert(LobbyMapTitle(map)=="\xD0\x90-\xD0\x81");
 darkwatch::language::russian=false;
 ImGui::CreateContext();auto& io=ImGui::GetIO();io.IniFilename=nullptr;io.Fonts->AddFontDefault();io.Fonts->Build();io.DeltaTime=1.f/60;
 auto frame=[&]{ImGui::NewFrame();DarkwatchOnlineMenuDraw();ImGui::Render();};
 // The runtime enables ImGui navigation as well as our explicit key handler.
 // Join becomes Back while connecting, then Leave once the guest lobby opens.
 io.ConfigFlags|=ImGuiConfigFlags_NavEnableKeyboard|ImGuiConfigFlags_NavEnableGamepad;
 auto key=[&](ImGuiKey value){io.AddKeyEvent(value,true);frame();frame();io.AddKeyEvent(value,false);frame();frame();};
 for(auto confirm:{ImGuiKey_Enter,ImGuiKey_Space})for(Mode mode:{Mode::Campaign,Mode::Versus}){
  namespace l=darkwatch::lobby;
  io.DisplaySize={960,540};content=false;
  Status("Ready",false,true);Open(mode);frame();frame();
  key(ImGuiKey_DownArrow);key(ImGuiKey_DownArrow);key(confirm);
  auto request=TakeRequest();assert(request&&request->role==2&&request->mode==mode&&!TakeCancel());
  const bool versus=mode==Mode::Versus;
  l::Begin(2,versus);l::Catalog({{"Map","Map",3}});
  l::Config match;match.level="Map";match.mode=versus?1:0;l::Observe(match);
  const uint32_t remote[]{1,l::Snapshot().hash,1,match.difficulty};l::Receive(remote);
  Lobby(2,{{"HOST"},{"GUEST",true}},false);frame();frame();
  key(ImGuiKey_UpArrow);key(confirm);
  assert(!TakeCancel()&&l::Snapshot().ready);
  key(confirm);assert(!TakeCancel()&&!l::Snapshot().ready);
  key(ImGuiKey_DownArrow);key(confirm);assert(TakeCancel());
 }
 auto press=[&](unsigned key){controller={};frame();controller.buttons=key&3;controller.analog[0]=(key&4)?255:0;controller.analog[1]=(key&8)?255:0;frame();controller={};frame();};
 for(bool enhanced:{false,true})for(Mode mode:{Mode::Campaign,Mode::Versus})for(auto size:{ImVec2{640,480},ImVec2{1280,720},ImVec2{3440,1440}}){
  io.DisplaySize=size;content=enhanced;Status("Ready",false,true);Open(mode);frame();assert(DarkwatchOnlineMenuVisible());
  // Host selection uses the production keyboard/controller navigation and request queue.
  press(2);if(enhanced)press(2);press(4);
  assert(darkwatch::native_setup::request==false&&!TakeRequest()&&!DarkwatchOnlineMenuVisible());
  darkwatch::native_setup::request.reset();darkwatch::native_setup::complete=false;Open(mode);frame();
  auto request=TakeRequest();assert(request&&request->role==1&&request->mode==mode);
  Lobby(1,{{"",true}},false);frame();assert(!StartMatch());
  Lobby(1,{{"Player Name",true},{"Player Name"}},true);Open(mode);frame();press(4);
  assert(!StartMatch());assert(TakeStartMatch());assert(!TakeStartMatch());
  assert(StartMatch());Cancel();assert(!TakeStartMatch());assert(TakeCancel());
  Lobby(2,{{"HOST"},{"GUEST",true}},true);assert(!StartMatch());
  Status("Connecting",true,false);frame();
  // A held B used to dismiss the Guide must not cancel the pending session.
  trial_online_guide_epoch+=2;
  controller.analog[1]=255;frame();frame();assert(!TakeCancel());
  controller={};frame();
  press(4);assert(TakeCancel());Status("Session ended",false,true);
  press(8);assert(!DarkwatchOnlineMenuVisible());
  Open(mode);frame();press(2);if(enhanced)press(2);press(2);press(4);
  request=TakeRequest();assert(request&&request->role==2&&request->mode==mode);
  Status("Match in progress",true,false);frame();assert(!DarkwatchOnlineMenuVisible());
  Status("Ready",false,true);Open(mode);frame();press(4); // Switch to Xbox Live.
  press(2);if(enhanced)press(2);press(4);
  assert(darkwatch::native_setup::request==true&&!TakeRequest());
  darkwatch::native_setup::request.reset();darkwatch::native_setup::complete=true;menu_visible=true;frame();
  assert(service_hosts&&!TakeXboxLive()&&!TakeRequest());
  press(2);press(4);assert(invite_pages);
  Open(mode);frame();press(4);press(1);press(4); // Back wraps from backend row.
  assert(!DarkwatchOnlineMenuVisible()&&!TakeXboxLive());
 }
 for(int role:{1,2})for(bool enhanced:{false,true})for(auto size:{ImVec2{640,480},ImVec2{1280,720},ImVec2{3440,1440}}){
  namespace l=darkwatch::lobby;io.DisplaySize=size;content=enhanced;
  Status("Waiting",true,false);Open(Mode::Campaign);l::Begin(role,false);
  l::Catalog({{"WrongTrain","Wrong Train",1}});l::Observe({"WrongTrain"});
  Lobby(role,{{"HOST"},{"GUEST"}},false);frame();
  const auto before=l::Snapshot().config;
  // Lobby exposes character/ready/start/leave/back, never editable match rules.
  const unsigned rows=(role==1?4u:3u)+(enhanced?1u:0u);
  for(unsigned i=0;i<rows-2;++i){press(4);assert(!l::TakeChange());press(2);}
  assert(l::Snapshot().config==before);press(4);assert(TakeCancel());
 }
 puts("PASS native host setup handoff, read-only lobby rules, host/join/cancel/back and 4:3/16:9/ultrawide layouts.");
 ImGui::DestroyContext();
}
