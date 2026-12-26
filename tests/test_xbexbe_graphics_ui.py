"""Real ImGui page, draft/apply/revert and guest-input separation, without a game launch."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SDK = ROOT / "third_party/XboxXBERecomp/runtime"
IMGUI = ROOT / "build/xbexbe/_deps/imgui-src"
FIXTURE = r'''
#include <imgui.h>
#include <imgui_internal.h>
#include <map>
#include <string>
#include <fstream>
#include <cstdarg>
#include <cstring>
#include <vector>
#include "common/graphics_route.h"
#include "common/coop_characters.h"
static std::map<std::string,ImVec2> button_centers;
static std::map<std::string,ImVec4> button_bounds;
static std::map<std::string,ImGuiID> button_ids;
static std::map<std::string,ImGuiID> field_ids;
static std::map<std::string,ImVec4> field_bounds;
static std::map<std::string,std::string> combo_text;
static std::map<std::string,bool> combo_disabled;
static std::map<std::string,std::string> slider_formats;
static std::map<std::string,std::pair<int,int>> slider_ranges;
static std::map<std::string,bool> slider_disabled;
static std::vector<std::string> rendered_text;
static std::map<std::string,ImVec4> text_bounds;
static std::map<std::string,ImVec4> text_clip_bounds;
static std::map<std::string,float> text_font_sizes;
static std::map<std::string,std::pair<float,float>> header_widths;
static std::vector<std::pair<ImGuiID,ImVec4>> layout_rows;
static std::map<std::string,std::vector<ImVec2>> repeated_buttons;
static std::string active_msaa_text;
static bool record_combo_text=true;
static bool split_view=false;
bool DarkwatchHudSplitView(){return split_view;}
static bool probe_navigation=false,child_navigation_kept=true;
static std::map<std::string,int> child_outline_vertices,child_outline_indices,widget_outline_vertices;
namespace ImGui {
struct WidgetHighlightProbe {
 bool enabled; ImGuiWindow* window; ImGuiID previous_id; bool previous_hidden; int first_vertex;
 WidgetHighlightProbe(const char* label):enabled(probe_navigation&&(std::strcmp(label,"##display")==0||std::strcmp(label,"##mouse sensitivity")==0)){
  if(!enabled)return;
  window=GetCurrentWindow();previous_id=GImGui->NavId;previous_hidden=GImGui->NavDisableHighlight;
  GImGui->NavId=window->GetID(label);GImGui->NavDisableHighlight=false;first_vertex=window->DrawList->VtxBuffer.Size;
 }
 ~WidgetHighlightProbe(){
  if(!enabled)return;
  auto a=GetItemRectMin(),b=GetItemRectMax();int count=0;
  const auto ivory=GetColorU32(ImVec4(.94f,.94f,.91f,1));
  for(int i=first_vertex;i<window->DrawList->VtxBuffer.Size;++i){auto& v=window->DrawList->VtxBuffer[i];
   if(v.col==ivory&&(v.pos.x<a.x||v.pos.x>b.x||v.pos.y<a.y||v.pos.y>b.y))++count;}
  widget_outline_vertices[window->Name]=count;
  GImGui->NavId=previous_id;GImGui->NavDisableHighlight=previous_hidden;
 }
};
void ObservedEndChild(){
 if(!probe_navigation){EndChild();return;}
 auto* child=GetCurrentWindow();auto* parent=child->ParentWindow;const std::string name=child->Name;
 const auto previous_id=GImGui->NavId;const bool previous_hidden=GImGui->NavDisableHighlight;
 const auto flags=child->Flags;const auto child_flags=child->ChildFlags;
 GImGui->NavId=child->ChildId;GImGui->NavDisableHighlight=false;
 const int vertices=parent->DrawList->VtxBuffer.Size,indices=parent->DrawList->IdxBuffer.Size;
 EndChild();
 child_outline_vertices[name]=parent->DrawList->VtxBuffer.Size-vertices;
 child_outline_indices[name]=parent->DrawList->IdxBuffer.Size-indices;
 child_navigation_kept&=GImGui->LastItemData.ID==child->ChildId&&child->Flags==flags&&child->ChildFlags==child_flags&&
  !(child->Flags&ImGuiWindowFlags_NoNav);
 GImGui->NavId=previous_id;GImGui->NavDisableHighlight=previous_hidden;
}
void ObservedTextUnformatted(const char* text,const char* end=nullptr){
 rendered_text.emplace_back(text,end?size_t(end-text):std::strlen(text));TextUnformatted(text,end);
 auto a=GetItemRectMin(),b=GetItemRectMax();text_bounds[rendered_text.back()]={a.x,a.y,b.x,b.y};
 text_font_sizes[rendered_text.back()]=GetFontSize();
}
void ObservedTextDisabled(const char* format,...){
 va_list args;va_start(args,format);va_list copy;va_copy(copy,args);
 char text[512];std::vsnprintf(text,sizeof(text),format,copy);va_end(copy);
 rendered_text.emplace_back(text);
 if(std::string(text).starts_with("Active: "))active_msaa_text=text;
 TextDisabledV(format,args);va_end(args);
 auto a=GetItemRectMin(),b=GetItemRectMax();text_bounds[text]={a.x,a.y,b.x,b.y};
 text_font_sizes[text]=GetFontSize();
 auto clip=GetCurrentWindow()->InnerClipRect;text_clip_bounds[text]={clip.Min.x,clip.Min.y,clip.Max.x,clip.Max.y};
}
void ObservedTableHeadersRow(){
 TableHeadersRow();auto* table=GetCurrentTable();
 for(int column=0;column<table->ColumnsCount;++column){
  const char* name=TableGetColumnName(column);auto& cell=table->Columns[column];
  header_widths[name]={CalcTextSize(name,nullptr,true).x,cell.WorkMaxX-cell.WorkMinX};
 }
}
bool ObservedCombo(const char* label,int* current,const char* items,int maximum=-1){
 field_ids[label]=GetCurrentWindow()->GetID(label);
 combo_disabled[label]=(GImGui->CurrentItemFlags&ImGuiItemFlags_Disabled)!=0;
 WidgetHighlightProbe highlight(label);
 auto p=GetCursorScreenPos();float width=CalcItemWidth(),height=GetFrameHeight();
 bool observe=record_combo_text&&(std::string(label)=="##carry all weapons"||std::string(label)=="##walk mode"||std::string(label)=="##first_person_body"||std::string(label)=="##show_hud"||std::string(label)=="##reticle target"||std::string(label)=="##reticle color mode"||std::string(label)=="##fps"||std::string(label)=="##vsync"||std::string(label)=="##msaa"||std::string(label)=="##aniso"||std::string(label)=="##hd_ui"||std::string(label)=="##subtitles"||std::string(label)=="##cutscene_borders"||std::string(label)=="##movie_scaling"||std::string(label)=="##hd_textures"||std::string(label)=="##forever_ragdolls"||std::string(label)=="##player one character"||std::string(label)=="##player two character"||std::string(label)=="##sound output");
 observe|=record_combo_text&&std::string(label)=="##keep starting revolver";
 observe|=record_combo_text&&std::string(label)=="##ground pound anytime";
 observe|=record_combo_text&&std::string(label)=="##sight mode";
 observe|=record_combo_text&&std::string(label)=="##motion_blur";
 observe|=record_combo_text&&std::string(label)=="##enhanced_blood";
 observe|=record_combo_text&&std::string(label)=="##aspect";
 observe|=record_combo_text&&std::string(label)=="##camera_mode";
 observe|=record_combo_text&&std::string(label)=="##ui_aspect";
 observe|=record_combo_text&&std::string(label)=="##split_layout";
 // A combo popup ends ImGui logging when it closes its window. Use the real
 // rendered-text file sink so that EndCombo cannot clear the observed options.
 if(observe){std::ofstream("fps-widget.log",std::ios::trunc).close();LogToFile(-1,"fps-widget.log");}
 bool changed=Combo(label,current,items,maximum);
 if(observe){LogFinish();std::ifstream log("fps-widget.log");combo_text[label]={std::istreambuf_iterator<char>(log),{}};}
 field_bounds[label]={p.x,p.y,p.x+width,p.y+height};return changed;
}
bool ObservedBeginCombo(const char* label,const char* preview,ImGuiComboFlags flags=0){
 field_ids[label]=GetCurrentWindow()->GetID(label);
 auto p=GetCursorScreenPos();float width=CalcItemWidth(),height=GetFrameHeight();
 field_bounds[label]={p.x,p.y,p.x+width,p.y+height};return BeginCombo(label,preview,flags);
}
bool ObservedSliderInt(const char* label,int* value,int minimum,int maximum,const char* format="%d",ImGuiSliderFlags flags=0){
 field_ids[label]=GetCurrentWindow()->GetID(label);
 slider_formats[label]=format;slider_ranges[label]={minimum,maximum};
 slider_disabled[label]=(GImGui->CurrentItemFlags&ImGuiItemFlags_Disabled)!=0;
 bool changed=SliderInt(label,value,minimum,maximum,format,flags);auto a=GetItemRectMin(),b=GetItemRectMax();
 field_bounds[label]={a.x,a.y,b.x,b.y};return changed;
}
bool ObservedSliderFloat(const char* label,float* value,float minimum,float maximum,const char* format="%.3f",ImGuiSliderFlags flags=0){
 field_ids[label]=GetCurrentWindow()->GetID(label);
 WidgetHighlightProbe highlight(label);bool changed=SliderFloat(label,value,minimum,maximum,format,flags);
 auto a=GetItemRectMin(),b=GetItemRectMax();field_bounds[label]={a.x,a.y,b.x,b.y};return changed;
}
bool ObservedCheckbox(const char* label,bool* value){
 bool changed=Checkbox(label,value);auto a=GetItemRectMin(),b=GetItemRectMax();
 field_bounds[label]={a.x,a.y,b.x,b.y};return changed;
}
bool ObservedButton(const char* label,const ImVec2& size=ImVec2(0,0)) {
 auto p=GetCursorScreenPos();float w=size.x<0?GetContentRegionAvail().x:size.x;
 bool result=Button(label,size);auto a=GetItemRectMin(),b=GetItemRectMax();
 const char* identity=std::strstr(label,"###");if(identity)identity+=3;else identity=label;
 button_ids[identity]=GImGui->LastItemData.ID;
 button_bounds[identity]={a.x,a.y,b.x,b.y};
 button_centers[identity]=size.y>0?ImVec2(p.x+w/2,p.y+size.y/2):ImVec2((a.x+b.x)/2,(a.y+b.y)/2);
 repeated_buttons[identity].push_back(button_centers[identity]);return result;
}
bool ObservedSelectable(const char* label,bool selected=false,ImGuiSelectableFlags flags=0,const ImVec2& size=ImVec2(0,0)) {
 bool clicked=Selectable(label,selected,flags,size);auto a=GetItemRectMin(),b=GetItemRectMax();
 if(std::strcmp(label,"##layout row")==0)layout_rows.emplace_back(GImGui->LastItemData.ID,ImVec4(a.x,a.y,b.x,b.y));
 return clicked;
}
}
#define Button ObservedButton
#define Selectable ObservedSelectable
#define SliderInt ObservedSliderInt
#define SliderFloat ObservedSliderFloat
#define EndChild ObservedEndChild
#define Checkbox ObservedCheckbox
#define Combo ObservedCombo
#define BeginCombo ObservedBeginCombo
#define TextDisabled ObservedTextDisabled
#define TextUnformatted ObservedTextUnformatted
#define TableHeadersRow ObservedTableHeadersRow
#include "common/language.cpp"
#include "common/graphics.cpp"
#undef Button
#undef Selectable
#undef SliderInt
#undef SliderFloat
#undef EndChild
#undef Checkbox
#undef Combo
#undef BeginCombo
#undef TextDisabled
#undef TextUnformatted
#undef TableHeadersRow
#include "common/graphics_view.cpp"
#include "common/character_selection.cpp"
#include <cstdlib>
#define CHECK(x) do { if (!(x)) {std::fprintf(stderr,"line %d: %s\n",__LINE__,#x);std::exit(90);} } while(0)
static app::Settings actual;
static unsigned unavailable_characters=0;
unsigned DarkwatchCharacterUnavailablePlayers(){return unavailable_characters;}
static bool replay_failure_notice=false;
bool DarkwatchCampaignReplayTakeFailure(){const bool pending=replay_failure_notice;replay_failure_notice=false;return pending;}
static bool save_ok=true, active=true;
static unsigned saves=0, applies=0, displays=0, subtitle_calls=0;
static unsigned quit_confirmations=0;
static bool quit_post_ok=true;
static darkwatch::GraphicsRouteState route;
static uint8_t memory[0x500000];
namespace app {
float RenderAspect(){return 16.f/9.f;}
const GameInfo kGame{.settings="test-settings.toml"};
Settings& Get(){return actual;} Settings Snapshot(){return actual;}
Settings Normalize(Settings s){s.render_percent=std::clamp(s.render_percent,25u,200u);return s;}
void Apply(const Settings& s){actual=Normalize(s);++applies;}
bool Save(){++saves;return save_ok;} void ApplyDisplay(){++displays;}
Mode Desktop(){return {2560,1440};}
Mode RenderSize(const Settings& s){return {2560*s.render_percent/100,1440*s.render_percent/100};}
std::filesystem::path ExeDir(){return ".";}
}
namespace mem {uint8_t* Base(){return memory;} bool IsCommitted(uint32_t at){return at<sizeof(memory);}}
void darkwatch::SyncAudioDevice(uint8_t*){} // Native XACT speaker mode has its own connected fixture.
namespace gpu {static uint32_t effective_samples=1;uint32_t MsaaSamples(){return effective_samples;}}
namespace audio {
static bool surround=false,surround_available=true;
static SoundOutput requested=SoundOutput::Stereo;
static uint32_t output_channels=6;
static unsigned surround_changes=0;
void SetSoundOutput(SoundOutput value){requested=value;surround=value!=SoundOutput::Stereo;++surround_changes;}
SoundOutput GetSoundOutput(){return requested;}
SoundOutput ActiveSoundOutput(){return !surround_available||output_channels<6?SoundOutput::Stereo:
 requested==SoundOutput::Surround71&&output_channels<8?SoundOutput::Surround51:requested;}
void SetSurroundEnabled(bool value){SetSoundOutput(value?SoundOutput::Surround51:SoundOutput::Stereo);}
bool SurroundEnabled(){return surround;}
bool SurroundAvailable(){return surround_available;}
uint32_t OutputChannels(){return surround_available?output_channels:2;}
}
namespace input {
static DeviceSnapshot device;
static ControllerFamily connected_family=ControllerFamily::Xbox, player_two_family=ControllerFamily::Xbox;
PadBindings DefaultPadBindings(){PadBindings b{};for(unsigned i=0;i<b.size();++i)b[i]=uint8_t(i);return b;}
static PadBindings maps[4]{DefaultPadBindings(),DefaultPadBindings(),DefaultPadBindings(),DefaultPadBindings()};
static bool pad_capture=false,pad_present=true;
static unsigned pad_capture_result=0,pad_applies=0;
static int pad_owner=-1;
PadBindings GetPadBindings(int port){return maps[port];}
bool SetPadBindings(int port,const PadBindings& value){maps[port]=value;++pad_applies;return true;}
void CancelPadCapture(){pad_capture=false;pad_capture_result=0;}
bool BeginPadCapture(int port){CancelPadCapture();pad_owner=port;pad_capture=pad_present;return pad_capture;}
bool PadCapturing(){return pad_capture;}
uint32_t TakePadCapture(){auto result=pad_capture_result;pad_capture_result=0;if(result)pad_capture=false;return result;}
DeviceSnapshot GetLastDevice(){return device;}
ControllerFamily GetControllerFamily(int port){return port==0?connected_family:player_two_family;}
void SetActive(bool value){active=value;}
bool BindingKeysOverlap(uint32_t a,uint32_t b){
 return a&&b&&(a==b||(a==kMouseWheel&&b>=kMouseWheel&&b<=kMouseWheelDown)||
               (b==kMouseWheel&&a>=kMouseWheel&&a<=kMouseWheelDown));
}
}
namespace darkwatch {
static CoopSetupState coop_setup;
static unsigned coop_changes=0,coop_commits=0,coop_backs=0;
static bool coop_apply_ok=true;
CoopSetupState QueryCoopSetup(const uint8_t*){return coop_setup;}
bool SetCoopSetupCharacter(uint8_t*,uint32_t owner,unsigned player,settings::Character character){
 if(!coop_apply_ok||owner!=coop_setup.owner||player>1)return false;
 ++coop_changes;coop_setup.characters[player]=character;return true;
}
bool SetCoopSetupReady(uint8_t*,uint32_t owner,unsigned player,bool ready){
 if(!coop_apply_ok||owner!=coop_setup.owner||player>1)return false;
 coop_setup.ready[player]=ready;
 if(coop_setup.ready[0]&&coop_setup.ready[1]){++coop_commits;coop_setup.owner=0;}
 return true;
}
bool BackCoopSetup(uint8_t*,uint32_t owner,unsigned player){
 if(!coop_apply_ok||owner!=coop_setup.owner||player>1)return false;
 ++coop_backs;if(coop_setup.ready[player])coop_setup.ready[player]=false;else coop_setup.owner=0;return true;
}
static bool gameplay_available=true;
static int monster_screams_volume=100;
int MonsterScreamsVolume(){return monster_screams_volume;}
void SetMonsterScreamsVolume(int value){monster_screams_volume=std::clamp(value,0,100);}
bool GameplayTexturesAvailable(){return gameplay_available;}
static ControlsSettings controls;
static uint32_t capture_result=0;
static bool capture_active=false;
static unsigned controls_applies=0,original_applies=0,configure_calls=0,preset_applies=0;
ControlsSettings ControlsDefaults(){ControlsSettings s;s.bindings[1].keys[0]='J';s.bindings[1].keys[1]='K';s.bindings[16].keys[0]='W';s.bindings[17].keys[0]='S';s.bindings[20].keys[0]=']';s.bindings[21].keys[0]='[';s.bindings[22].keys[0]=VK_CAPITAL;s.bindings[23].keys[0]='V';s.bindings[24].keys[0]='T';return s;}
ControlsSettings ControlsSnapshot(){return controls;}
bool ControlsApply(const ControlsSettings& s){controls=s;++controls_applies;return true;}
void ControlsBeginCapture(){capture_active=true;capture_result=0;}
void ControlsCancelCapture(){capture_active=false;capture_result=0;input::CancelPadCapture();}
bool ControlsCapturing(){return capture_active;}
uint32_t ControlsTakeCapture(){auto result=capture_result;capture_result=0;return result;}
std::string ControlsKeyName(uint32_t key){return key==VK_CAPITAL?"Caps Lock":key==input::kMouseWheel?"Mouse Wheel":key==input::kMouseWheelUp?"Wheel Up":key==input::kMouseWheelDown?"Wheel Down":key?std::string(1,char(key)):"Unbound";}
static uint32_t native_pause_entry=0,native_pause_owner=0;
GraphicsRouteState QueryGraphicsMenuRoute(const uint8_t*){return route;}
GraphicsRouteState PrepareMultiplayerPauseMenu(uint8_t*,uint32_t root){return route.multiplayer_pause&&route.options==root?route:GraphicsRouteState{};}
static unsigned pause_selections=0,pause_selected=99;
bool ActivateMultiplayerPauseEntry(uint8_t*,uint32_t root,unsigned index){
 if(!route.multiplayer_pause||root!=route.options||index>=5)return false;
 ++pause_selections;pause_selected=index;route.multiplayer_pause=false;
 if(index>0&&index<4){native_pause_entry=index;native_pause_owner=root;route.route=GraphicsMenuRoute::Controls;route.page+=4;}
 else route={};
 return true;
}

bool SetGraphicsSubtitles(uint8_t*,uint32_t expected,bool enabled){
 CHECK(expected==route.options);++subtitle_calls;route.subtitles=enabled;return true;
}
bool SetOriginalControls(uint8_t*,uint32_t expected,bool invert,bool vibration,int32_t sensitivity){
 CHECK(expected==route.options);++original_applies;route.invert=invert;route.vibration=vibration;route.sensitivity=sensitivity;return true;
}
static unsigned audio_applies=0;
static bool audio_apply_ok=true;
bool SetOriginalAudio(uint8_t*,uint32_t expected,const AudioSettings& settings){
 ++audio_applies;if(expected!=route.options||!audio_apply_ok)return false;route.audio=settings;return true;
}
bool SetControllerPreset(uint8_t*,uint32_t expected,int32_t preset){
 CHECK(expected==route.options);++preset_applies;if(preset<0||preset>4)return false;route.controller_preset=preset;return true;
}
bool OpenControllerConfiguration(uint8_t*,uint32_t expected){CHECK(expected==route.options);++configure_calls;route.route=GraphicsMenuRoute::Hidden;return true;}

bool EnsureNativePauseEntries(uint8_t*){return route.paused&&route.route==GraphicsMenuRoute::OptionsMain;}
bool EnsureDesktopQuitEntry(uint8_t*){return false;}
static uint32_t character_owner=0;
static unsigned single_player_continues=0;
static bool single_player_ok=true;
uint32_t CharacterMenuOwner(const uint8_t*){return character_owner;}
bool ContinueSinglePlayer(uint8_t*,uint32_t owner){CHECK(owner==character_owner);++single_player_continues;return single_player_ok;}
namespace preview {
static unsigned draws=0;static settings::Character drawn=settings::Character::Jericho;static double elapsed=0;
static std::vector<settings::Character> frame_characters;
static std::vector<std::pair<ImVec2,ImVec2>> frame_bounds;
bool Initialize(ImFontAtlas*,const std::filesystem::path&,const std::filesystem::path&){return false;}
bool Draw(settings::Character character,ImVec2 minimum,ImVec2 maximum,double seconds,bool){
 CHECK(maximum.x>minimum.x&&maximum.y>minimum.y&&seconds>=0);++draws;drawn=character;elapsed=seconds;frame_characters.push_back(character);frame_bounds.push_back({minimum,maximum});return true;
}
}
bool ConfirmDesktopQuit(uint8_t*,uint32_t owner){CHECK(owner==character_owner);++quit_confirmations;return quit_post_ok;}
uint32_t TakeNativePauseEntry(uint8_t*,uint32_t expected){
 auto entry=native_pause_entry;native_pause_entry=0;
 return route.paused&&route.route==GraphicsMenuRoute::Controls&&expected==native_pause_owner?entry:0;
}
}
static double fixture_fps=60;
static ImVec2 fixture_display={1280,720};
static void Frame(float elapsed=1.f/60){
 rendered_text.clear();layout_rows.clear();repeated_buttons.clear();darkwatch::preview::frame_characters.clear();darkwatch::preview::frame_bounds.clear();
 auto& io=ImGui::GetIO();io.DeltaTime=elapsed;io.DisplaySize=fixture_display;
 ImGui::NewFrame();DarkwatchGraphicsUi(fixture_fps);ImGui::Render();
}
static void CheckNavigationOutline(const char* context){
 auto* parent=ImGui::FindWindowByName(g_characters?"Characters":g_audio?"Audio":g_controls?"Controls":"Graphics");CHECK(parent&&parent->DC.ChildWindows.Size);
 auto* child=parent->DC.ChildWindows[0];ImGui::SetScrollY(child,0);Frame();Frame();
 child_outline_vertices.clear();child_outline_indices.clear();widget_outline_vertices.clear();child_navigation_kept=true;
 const auto colors=GImGui->ColorStack.Size;const auto styles=GImGui->StyleVarStack.Size;
 probe_navigation=true;Frame();probe_navigation=false;
 CHECK(child_outline_vertices.count(child->Name)&&child_outline_indices.count(child->Name)&&widget_outline_vertices.count(child->Name));
 std::printf("navigation outline %s: child vertices=%d indices=%d widget ivory vertices=%d\n",context,
  child_outline_vertices[child->Name],child_outline_indices[child->Name],widget_outline_vertices[child->Name]);
 CHECK(child_outline_vertices[child->Name]==0&&child_outline_indices[child->Name]==0);
 CHECK(widget_outline_vertices[child->Name]>0&&child_navigation_kept);
 CHECK(GImGui->ColorStack.Size==colors&&GImGui->StyleVarStack.Size==styles);
 CHECK((ImGui::GetIO().ConfigFlags&(ImGuiConfigFlags_NavEnableKeyboard|ImGuiConfigFlags_NavEnableGamepad))==
  (ImGuiConfigFlags_NavEnableKeyboard|ImGuiConfigFlags_NavEnableGamepad));
}
static void Click(float x,float y){auto& io=ImGui::GetIO();io.AddMousePosEvent(x,y);Frame();
 io.AddMouseButtonEvent(0,true);Frame();io.AddMouseButtonEvent(0,false);Frame();}
static void ClickNamed(const char* name,bool scroll=false){
 CHECK(button_centers.count(name));auto p=button_centers[name];
 if(scroll){Frame();p=button_centers[name];auto* parent=ImGui::FindWindowByName(g_characters?"Characters":g_audio?"Audio":g_controls?"Controls":"Graphics");CHECK(parent&&parent->DC.ChildWindows.Size);
  auto* child=parent->DC.ChildWindows[0];
  ImGui::SetScrollY(child,child->Scroll.y+p.y-(child->InnerRect.Min.y+child->InnerRect.Max.y)/2);Frame();Frame();p=button_centers[name];}
 Click(p.x,p.y);
}
static void ClickField(const char* name,float fraction=.5f){
 CHECK(field_bounds.count(name));Frame();auto r=field_bounds[name];
 auto* parent=ImGui::FindWindowByName(g_characters?"Characters":g_audio?"Audio":g_controls?"Controls":"Graphics");CHECK(parent&&parent->DC.ChildWindows.Size);
 auto* child=parent->DC.ChildWindows[0];
 ImGui::SetScrollY(child,child->Scroll.y+(r.y+r.w)/2-(child->InnerRect.Min.y+child->InnerRect.Max.y)/2);
 Frame();Frame();r=field_bounds[name];
 if(r.y<child->InnerRect.Min.y||r.w>child->InnerRect.Max.y)std::fprintf(stderr,"field %s bounds %.1f..%.1f clip %.1f..%.1f scroll %.1f/%.1f\n",name,r.y,r.w,child->InnerRect.Min.y,child->InnerRect.Max.y,child->Scroll.y,child->ScrollMax.y);
 CHECK(r.y>=child->InnerRect.Min.y&&r.w<=child->InnerRect.Max.y);
 Click(r.x+(r.z-r.x)*fraction,(r.y+r.w)/2);
}
static void ClickLayoutRow(unsigned row){
 Frame();CHECK(row<layout_rows.size());auto r=layout_rows[row].second;
 auto* child=ImGui::FindWindowByName("Controls")->DC.ChildWindows[0];
 ImGui::SetScrollY(child,child->Scroll.y+(r.y+r.w)/2-(child->InnerRect.Min.y+child->InnerRect.Max.y)/2);
 Frame();Frame();r=layout_rows[row].second;
 if(r.y<child->InnerRect.Min.y||r.w>child->InnerRect.Max.y)std::fprintf(stderr,"layout row %u bounds %.1f..%.1f clip %.1f..%.1f scroll %.1f/%.1f focus %d\n",row,r.y,r.w,child->InnerRect.Min.y,child->InnerRect.Max.y,child->Scroll.y,child->ScrollMax.y,g_pad_binding_focus);
 CHECK(r.y>=child->InnerRect.Min.y&&r.w<=child->InnerRect.Max.y);
 Click((r.x+r.z)/2,(r.y+r.w)/2);Frame();
}
static void SelectFps(bool enabled){
 CHECK(field_bounds.count("##fps")&&field_bounds["##fps"].z-field_bounds["##fps"].x>400*ImGui::GetIO().FontGlobalScale*g_font_scale);
 ClickField("##fps",.9f);Frame();
 CHECK(combo_text["##fps"].find("Off")!=std::string::npos&&combo_text["##fps"].find("On")!=std::string::npos);
 auto* popup=ImGui::FindWindowByName("##Combo_00");CHECK(popup&&popup->Active);
 auto point=popup->WorkRect.Min;
 Click(point.x+80,point.y+ImGui::GetTextLineHeight()/2+(enabled?ImGui::GetTextLineHeightWithSpacing():0));Frame();
 CHECK(g_view_draft.show_fps==enabled);
 CHECK(combo_text["##fps"].find(enabled?"On":"Off")!=std::string::npos);
 CHECK(!ImGui::IsPopupOpen(nullptr,ImGuiPopupFlags_AnyPopupId|ImGuiPopupFlags_AnyPopupLevel));
}
static void SelectQuality(const char* label,int index,const char* visible){
 CHECK(field_bounds.count(label)&&field_bounds[label].z-field_bounds[label].x>400*ImGui::GetIO().FontGlobalScale*g_font_scale);
 ClickField(label,.9f);Frame();
 if(std::string(label)!="##cap")CHECK(combo_text[label].find(visible)!=std::string::npos);
 auto* popup=ImGui::FindWindowByName("##Combo_00");CHECK(popup&&popup->Active);
 auto point=popup->WorkRect.Min;
 Click(point.x+80,point.y+ImGui::GetTextLineHeight()/2+index*ImGui::GetTextLineHeightWithSpacing());Frame();
 CHECK(!ImGui::IsPopupOpen(nullptr,ImGuiPopupFlags_AnyPopupId|ImGuiPopupFlags_AnyPopupLevel));
 if(std::string(label)!="##cap")CHECK(combo_text[label].find(visible)!=std::string::npos);
}
static input::Pad Poll(unsigned buttons=0,unsigned a=0,unsigned b=0){
 input::Pad p{};p.connected=true;p.buttons=uint16_t(buttons);p.analog[0]=uint8_t(a);p.analog[1]=uint8_t(b);
 DarkwatchGraphicsPad(0,p);return p;
}
int main(){
 CHECK(BindingLabel('[')=="L Bracket" && BindingLabel(']')=="R Bracket");
 CHECK(BindingLabel('Q')=="Q" && BindingLabel(0)=="Unbound");
 ImGui::CreateContext();auto& io=ImGui::GetIO();io.IniFilename=nullptr;
 io.ConfigFlags|=ImGuiConfigFlags_NavEnableKeyboard|ImGuiConfigFlags_NavEnableGamepad;
 ImFontConfig config;config.SizePixels=22;g_body=io.Fonts->AddFontDefault(&config);g_title=g_body;
 unsigned char* pixels;int w,h;io.Fonts->GetTexDataAsRGBA32(&pixels,&w,&h);
 g_modes={{1280,720},{1920,1080},{2560,1440}};
 Frame();CHECK(!g_open&&ImGui::GetDrawData()->TotalVtxCount==0);
 // The counter is independent of every page/early return and uses the supplied host FPS.
 darkwatch::view::Apply({100,100,true});Frame();CHECK(!g_open&&ImGui::GetDrawData()->TotalVtxCount>0);
 // Observe actual counter vertices, keeping both viewports' health/ammo space free.
 for(const auto& v:ImGui::GetForegroundDrawList()->VtxBuffer)CHECK(v.pos.y<io.DisplaySize.y*.25f);
 split_view=true;Frame();for(const auto& v:ImGui::GetForegroundDrawList()->VtxBuffer)CHECK(v.pos.y>io.DisplaySize.y*.75f&&v.pos.y<io.DisplaySize.y);
 split_view=false;Frame();for(const auto& v:ImGui::GetForegroundDrawList()->VtxBuffer)CHECK(v.pos.y<io.DisplaySize.y*.25f);
 auto fps_vertices=ImGui::GetForegroundDrawList()->VtxBuffer.Size;fixture_fps=144;Frame();
 CHECK(ImGui::GetForegroundDrawList()->VtxBuffer.Size>fps_vertices&&!io.WantCaptureMouse&&!io.WantCaptureKeyboard);
 for(auto& v:ImGui::GetForegroundDrawList()->VtxBuffer)CHECK(v.pos.x>1000&&v.pos.x<1280&&v.pos.y>0&&v.pos.y<70);
 darkwatch::view::Apply({});Frame();CHECK(ImGui::GetDrawData()->TotalVtxCount==0);fixture_fps=60;
 route={darkwatch::GraphicsMenuRoute::Visual,0x123400,0x123500,true,false};
 auto p=Poll(0,255);CHECK(p.connected&&!p.analog[0]&&!active&&!g_pad);Frame();
 CHECK(g_open&&ImGui::GetDrawData()->TotalVtxCount>100&&!io.MouseDrawCursor);
 Poll();Frame();CHECK(g_released);
 CheckNavigationOutline("main Graphics");
 const char* aspects[]={"Automatic","Widescreen 16:9","Original 4:3","Ultrawide 21:9","Super Ultrawide 32:9","Widescreen 16:10"};
 for(int i=0;i<6;++i){SelectQuality("##aspect",i,aspects[i]);CHECK(int(g_draft.aspect_ratio)==i);}
 SelectQuality("##aspect",0,"Automatic");
 auto exclusive=ResolutionModes(app::DisplayMode::Fullscreen),windowed=ResolutionModes(app::DisplayMode::Windowed);
 CHECK(exclusive.size()==g_modes.size()&&windowed.size()==g_modes.size()+11);
 CHECK(std::count_if(windowed.begin(),windowed.end(),[](auto m){return m.width==2560&&m.height==1600;})==1);
 CHECK(std::count_if(windowed.begin(),windowed.end(),[](auto m){return m.width==3440&&m.height==1440;})==1);
 g_modes.push_back({3440,1440});CHECK(ResolutionModes(app::DisplayMode::Windowed).size()==windowed.size());g_modes.pop_back();
 // Actual slider input edits a draft; it must not resize live targets on every drag.
 ClickField("##internal",.75f);CHECK(g_draft.render_percent>100&&actual.render_percent==100&&applies==0);
 // New settings are ordinary draft controls in the same bounded scroll area.
 ClickField("##fov",.8f);CHECK(g_view_draft.fov_percent>100&&darkwatch::view::Snapshot().fov_percent==100);
 const auto world_fov=g_view_draft.fov_percent;
 ClickField("##weapon_fov",.8f);CHECK(g_view_draft.viewmodel_fov_percent>100&&darkwatch::view::Snapshot().viewmodel_fov_percent==100&&g_view_draft.fov_percent==world_fov);
 CHECK(slider_formats["##weapon_fov"]=="%d deg"&&slider_ranges["##weapon_fov"].first==50&&slider_ranges["##weapon_fov"].second==109);
 CHECK(std::find(rendered_text.begin(),rendered_text.end(),"WEAPON FOV")!=rendered_text.end());
 CHECK(std::find(rendered_text.begin(),rendered_text.end(),"Changes gun and hand framing.")!=rendered_text.end());
 CHECK(std::find(rendered_text.begin(),rendered_text.end(),"Level cutscenes only.")!=rendered_text.end());
 ClickField("##reticle",.8f);CHECK(g_view_draft.reticle_percent>100&&darkwatch::view::Snapshot().reticle_percent==100);
 SelectQuality("##movie_scaling",1,"Fill Screen");CHECK(!g_view_draft.movie_aspect_fit&&darkwatch::view::Snapshot().movie_aspect_fit);
 SelectQuality("##movie_scaling",0,"Original Aspect Ratio");CHECK(g_view_draft.movie_aspect_fit);
 SelectQuality("##cutscene_borders",0,"Off");CHECK(!g_view_draft.cutscene_borders&&darkwatch::view::Snapshot().cutscene_borders);
 SelectQuality("##cutscene_borders",1,"On");CHECK(g_view_draft.cutscene_borders);
 SelectQuality("##cutscene_borders",0,"Off");
 auto* graphics=ImGui::FindWindowByName("Graphics");CHECK(graphics&&graphics->DC.ChildWindows[0]->ScrollMax.y>0);
 CHECK(field_bounds["##fov"].w<field_bounds["##weapon_fov"].y&&field_bounds["##weapon_fov"].w<field_bounds["##reticle"].y&&field_bounds["##reticle"].w<field_bounds["##cutscene_borders"].y);
 CHECK(combo_text["##fps"].find("Off")!=std::string::npos);
 SelectFps(true);CHECK(g_view_draft.show_fps&&!darkwatch::view::Snapshot().show_fps);
 // Each quality control uses the actual Combo and mouse input; no live mutation before Apply.
 SelectQuality("##vsync",0,"Off");CHECK(!g_draft.vsync&&actual.vsync);
 SelectQuality("##cap",4,"144 FPS");CHECK(g_draft.fps_cap==144&&actual.fps_cap==60);
 SelectQuality("##cap",7,"Unlimited");CHECK(g_draft.fps_cap==0&&actual.fps_cap==60);
 SelectQuality("##cap",4,"144 FPS");CHECK(g_draft.fps_cap==144);
 SelectQuality("##msaa",1,"2x");CHECK(g_draft.msaa_samples==2&&actual.msaa_samples==1);
 SelectQuality("##msaa",2,"4x");CHECK(g_draft.msaa_samples==4&&actual.msaa_samples==1);
 SelectQuality("##msaa",0,"Off");CHECK(g_draft.msaa_samples==1);
 SelectQuality("##msaa",2,"4x");CHECK(g_draft.msaa_samples==4);
 gpu::effective_samples=2;Frame();CHECK(active_msaa_text.find("Active: 2x")!=std::string::npos&&g_draft.msaa_samples==4);
 gpu::effective_samples=1;Frame();CHECK(active_msaa_text.find("Active: Off")!=std::string::npos&&g_draft.msaa_samples==4);
 for(int i=0;i<6;++i){SelectQuality("##aniso",i,i?i==1?"1x":i==2?"2x":i==3?"4x":i==4?"8x":"16x":"Original");CHECK(g_draft.aniso==(i?1u<<(i-1):0)&&actual.aniso==0);}
 CHECK(g_view_draft.hd_ui&&darkwatch::view::Snapshot().hd_ui);
 SelectQuality("##hd_ui",0,"Off");CHECK(!g_view_draft.hd_ui&&darkwatch::view::Snapshot().hd_ui);
 SelectQuality("##hd_ui",1,"On");CHECK(g_view_draft.hd_ui);
 SelectQuality("##hd_ui",0,"Off");CHECK(!g_view_draft.hd_ui&&darkwatch::view::Snapshot().hd_ui);
 SelectFps(false);CHECK(!g_view_draft.show_fps&&!darkwatch::view::Snapshot().show_fps);
 SelectFps(true);CHECK(g_view_draft.show_fps&&!darkwatch::view::Snapshot().show_fps);
 ClickNamed("RESET VIEW DEFAULTS",true);CHECK(g_view_draft.fov_percent==100&&g_view_draft.reticle_percent==100&&g_view_draft.viewmodel_fov_percent==100&&g_view_draft.cutscene_borders&&g_view_draft.show_fps&&!g_view_draft.hd_ui&&applies==0);
 ClickField("##fov",.8f);ClickField("##reticle",.8f);ClickField("##weapon_fov",.8f);SelectQuality("##cutscene_borders",0,"Off");
 CHECK(button_centers["APPLY"].y>graphics->DC.ChildWindows[0]->InnerRect.Max.y&&button_centers["APPLY"].y<720);
 // Original subtitles remain on this page and use a guest-thread request on Apply.
 SelectQuality("##subtitles",1,"On");CHECK(g_subtitles_draft&&!route.subtitles);
 ClickField("##brightness",.25f);CHECK(g_draft.brightness_percent<100&&actual.brightness_percent==100);
 CHECK(slider_ranges["##brightness"].first==50&&slider_ranges["##brightness"].second==150);
 SelectQuality("##hd_textures",0,"Off");CHECK(!g_view_draft.hd_textures&&darkwatch::view::Snapshot().hd_textures);
 SelectQuality("##hd_textures",1,"On");CHECK(g_view_draft.hd_textures);
 darkwatch::gameplay_available=false;Frame();
 CHECK(combo_disabled["##hd_textures"]&&combo_text["##hd_textures"].find("Off")!=std::string::npos);
 CHECK(std::find(rendered_text.begin(),rendered_text.end(),"Install the HD texture pack in the launcher.")!=rendered_text.end());
 ClickField("##hd_textures");Frame();
 CHECK(!ImGui::IsPopupOpen(nullptr,ImGuiPopupFlags_AnyPopupId|ImGuiPopupFlags_AnyPopupLevel));
 CHECK(g_view_draft.hd_textures&&darkwatch::view::Snapshot().hd_textures);
 darkwatch::gameplay_available=true;Frame();
 CHECK(!combo_disabled["##hd_textures"]&&combo_text["##hd_textures"].find("On")!=std::string::npos);
 CHECK(!darkwatch::view::Snapshot().forever_ragdolls);
 SelectQuality("##forever_ragdolls",1,"On");
 CHECK(g_view_draft.forever_ragdolls&&!darkwatch::view::Snapshot().forever_ragdolls);
 SelectQuality("##forever_ragdolls",0,"Off");CHECK(!g_view_draft.forever_ragdolls);
 SelectQuality("##forever_ragdolls",1,"On");
 CHECK(slider_ranges["##fov"].first==50 && slider_ranges["##fov"].second==124);
 ClickNamed("APPLY");CHECK(saves==1&&actual.render_percent>100&&!g_confirm);
 CHECK(!actual.vsync&&actual.fps_cap==144&&actual.msaa_samples==4&&actual.aniso==16);
 Poll();CHECK(subtitle_calls==1&&route.subtitles);
 CHECK(darkwatch::view::Snapshot().forever_ragdolls&&darkwatch::view::Snapshot(1).forever_ragdolls);
 CHECK(darkwatch::view::Snapshot().fov_percent==g_view_draft.fov_percent&&darkwatch::view::Snapshot().reticle_percent==g_view_draft.reticle_percent&&darkwatch::view::Snapshot().show_fps&&!darkwatch::view::Snapshot().hd_ui);
 CHECK(darkwatch::view::Snapshot().viewmodel_fov_percent==g_view_draft.viewmodel_fov_percent&&!darkwatch::view::Snapshot().cutscene_borders);
 // Display confirmation is driven by real ImGui buttons, not direct helpers.
 // The Apply down/up must open confirmation without also activating Keep at
 // the same footer position on that release frame.
 g_draft.display_mode=app::DisplayMode::Windowed;g_draft.width=1920;g_draft.height=1080;
 auto apply_point=button_centers["APPLY"];io.AddMousePosEvent(apply_point.x,apply_point.y);Frame();
 io.AddMouseButtonEvent(0,true);Frame();CHECK(!g_confirm&&saves==1);
 io.AddMouseButtonEvent(0,false);Frame();CHECK(g_confirm&&displays==1&&saves==1);
 Frame();CHECK(g_confirm&&saves==1);
 ClickNamed("KEEP");CHECK(!g_confirm&&saves==2&&actual.display_mode==app::DisplayMode::Windowed);
 // Both explicit Revert and timeout restore the complete prior settings/view.
 auto retained=actual;auto retained_view=darkwatch::view::Snapshot();
 for(bool timeout:{false,true}){
  g_view_draft={50,50,false,true,50,true};g_draft.display_mode=app::DisplayMode::Fullscreen;g_draft.width=2560;g_draft.height=1440;
  g_draft.vsync=true;g_draft.fps_cap=30;g_draft.msaa_samples=1;g_draft.aniso=0;
  auto display_before=displays;ClickNamed("APPLY");CHECK(g_confirm&&displays==display_before+1&&saves==2);
  if(timeout)Frame(16);else ClickNamed("REVERT");
  CHECK(!g_confirm&&actual.display_mode==retained.display_mode&&actual.width==retained.width&&actual.height==retained.height&&displays==display_before+2&&saves==2);
  CHECK(actual.vsync==retained.vsync&&actual.fps_cap==retained.fps_cap&&actual.msaa_samples==retained.msaa_samples&&actual.aniso==retained.aniso);
  CHECK(darkwatch::view::Snapshot().forever_ragdolls==retained_view.forever_ragdolls);
  CHECK(darkwatch::view::Snapshot().fov_percent==retained_view.fov_percent&&darkwatch::view::Snapshot().reticle_percent==retained_view.reticle_percent&&darkwatch::view::Snapshot().show_fps==retained_view.show_fps&&darkwatch::view::Snapshot().hd_ui==retained_view.hd_ui);
  CHECK(darkwatch::view::Snapshot().viewmodel_fov_percent==retained_view.viewmodel_fov_percent&&darkwatch::view::Snapshot().cutscene_borders==retained_view.cutscene_borders);
 }
 save_ok=false;g_view_draft={130,80,false,true,75,false};g_draft.render_percent=125;g_draft.msaa_samples=2;g_draft.aniso=8;g_draft.vsync=true;g_draft.fps_cap=90;g_subtitles_draft=false;ApplyChanges();CHECK(saves==3&&std::strstr(g_notice,"Could not save"));
 CHECK(actual.msaa_samples==2&&actual.aniso==8&&actual.vsync&&actual.fps_cap==90);
 Poll();CHECK(!route.subtitles&&subtitle_calls==2);CHECK(darkwatch::view::Snapshot().fov_percent==130&&darkwatch::view::Snapshot().reticle_percent==80&&!darkwatch::view::Snapshot().show_fps&&darkwatch::view::Snapshot().hd_ui);
 CHECK(darkwatch::view::Snapshot().viewmodel_fov_percent==75&&!darkwatch::view::Snapshot().cutscene_borders);
 ClickField("##weapon_fov",.9f);SelectQuality("##cutscene_borders",1,"On");
 input::Pad stick{};stick.connected=true;stick.ly=20000;DarkwatchGraphicsPad(0,stick);CHECK(g_pad==1&&!stick.ly);
 Poll();Frame();
 // Back returns through the original B action; held physical input cannot back out twice.
 ClickNamed("BACK");CHECK(g_leave&&!g_open);p=Poll(0,0,255);CHECK(p.analog[1]==255);
 route.route=darkwatch::GraphicsMenuRoute::OptionsMain;p=Poll(0,0,255);CHECK(!p.analog[1]&&g_block_release);
 p=Poll();CHECK(!g_block_release);Frame();CHECK(!io.MouseDrawCursor);
 // Opening a fresh page does not inherit a pending confirmation or old subtitle value.
 route.route=darkwatch::GraphicsMenuRoute::Visual;route.subtitles=false;Poll();Frame();CHECK(g_open&&!g_subtitles_draft);
 CHECK(g_view_draft.viewmodel_fov_percent==75&&!g_view_draft.cutscene_borders);
 g_draft.width=1280;g_draft.height=720;ApplyChanges();CHECK(g_confirm);route.route=darkwatch::GraphicsMenuRoute::Hidden;
 Poll();Frame();CHECK(!g_confirm&&!g_open);
 // Actual Controls widgets preserve 20 physical actions and one weapon-switch row.
 darkwatch::controls=darkwatch::ControlsDefaults();save_ok=true;
 route={};route.route=darkwatch::GraphicsMenuRoute::Controls;route.options=0x123400;route.page=0x123600;
 route.controls_available=true;route.vibration=true;route.sensitivity=5;route.sensitivity_min=1;route.sensitivity_max=10;route.controller_preset=0;
 Poll();Frame();CHECK(g_open&&g_controls&&!g_confirm&&g_controls_draft.bindings[16].keys[0]=='W');
 CHECK(!g_page_graphics&&!button_centers.count("GRAPHICS")&&!button_centers.count("CONTROLS"));
 CheckNavigationOutline("main Controls");
 CHECK(slider_ranges["##aim deadzone"]==std::make_pair(-1,50));
 CHECK(slider_formats["##aim deadzone"]=="DEFAULT");
 ClickField("##aim deadzone",.5f);Frame();
 CHECK(g_controls_draft.aim_deadzone[0]>=24&&g_controls_draft.aim_deadzone[0]<=25);
 CHECK(g_controls_draft.aim_deadzone[1]==-1&&slider_formats["##aim deadzone"]=="%d%%");
 ClickField("##aim deadzone",.001f);CHECK(g_controls_draft.aim_deadzone[0]==-1);
 const auto regular_sensitivity=g_controls_draft.mouse_millidegrees;
 ClickField("##zoom sensitivity",.25f);
 CHECK(g_controls_draft.zoom_sensitivity_percent<100&&darkwatch::controls.zoom_sensitivity_percent==100);
 CHECK(g_controls_draft.mouse_millidegrees==regular_sensitivity);
 CHECK(slider_ranges["##zoom sensitivity"].first==10&&slider_ranges["##zoom sensitivity"].second==200);
 ClickNamed("RESET DEFAULTS");CHECK(g_controls_draft.zoom_sensitivity_percent==100);

 // Labels follow the actual original preset; Lefty maps the left stick to looking.
 CHECK(!std::strcmp(ActionName(8),"INTERACT")&&!std::strcmp(ActionName(7),"SIGHT MODE"));
 CHECK(!std::strcmp(ActionName(0),"SWITCH GRENADES")&&!std::strcmp(ActionName(1),"SWITCH WEAPONS"));
 constexpr const char* face[][4]={{"INTERACT","RELOAD","MELEE","JUMP"},{"JUMP","MELEE","RELOAD","SWITCH WEAPONS"},
  {"INTERACT","MELEE","RELOAD","THROW"},{"INTERACT","MELEE","RELOAD","THROW"},{"INTERACT","JUMP","THROW","RELOAD"}};
 for(int preset=0;preset<5;++preset){g_original_draft.controller_preset=preset;
  for(unsigned action=8;action<12;++action)CHECK(!std::strcmp(ActionName(action),face[preset][action-8]));
  CHECK(!std::strcmp(ActionName(16),preset==2?"LOOK UP":"MOVE FORWARD"));
  CHECK(std::strlen(ActionDescription(16))>10);
  const auto grenades=preset==1?1u:0u;
  CHECK(!std::strcmp(ActionName(grenades),"SWITCH GRENADES"));
  CHECK(!std::strcmp(ActionDescription(grenades),"Switch between Dynamite and Splitter Grenades."));
  if(preset==1)CHECK(!std::strcmp(ActionName(0),"POWER SELECTION"));
  auto cycle=preset==1?11u:1u;
  CHECK(!std::strcmp(ActionName(cycle),"SWITCH WEAPONS"));
  CHECK(!std::strcmp(ActionDescription(cycle),"Swap between your carried weapons."));
  Frame();CHECK(std::count(rendered_text.begin(),rendered_text.end(),"SWITCH WEAPONS")==1);
  CHECK(std::count(rendered_text.begin(),rendered_text.end(),"SWITCH GRENADES")==1);
  CHECK(std::find(rendered_text.begin(),rendered_text.end(),ActionDescription(cycle))!=rendered_text.end());}
 g_original_draft.controller_preset=2;CHECK(!std::strcmp(ActionName(6),"SIGHT MODE")&&!std::strcmp(ActionName(7),"CROUCH"));
 g_original_draft.controller_preset=-1;CHECK(!std::strcmp(ActionName(16),"LEFT STICK UP")&&!std::strcmp(ActionName(8),"A BUTTON"));
 CHECK(!std::strcmp(ActionName(0),"D-PAD UP")&&!std::strcmp(ActionName(1),"D-PAD DOWN"));
 Frame();CHECK(std::find(rendered_text.begin(),rendered_text.end(),"SWITCH WEAPONS")==rendered_text.end());
 CHECK(button_centers["J"].y==button_centers["K"].y&&button_centers["J"].x<button_centers["K"].x);
 // Chieftain's cycle action is Y, so both binding widgets must address physical slot 11.
 g_original_draft.controller_preset=1;g_controls_draft.bindings[11].keys[0]='N';g_controls_draft.bindings[11].keys[1]='O';Frame();
 ClickNamed("N",true);CHECK(g_capture_action==11&&g_capture_slot==0);
 darkwatch::capture_result='P';darkwatch::capture_active=false;Frame();
 ClickNamed("O",true);CHECK(g_capture_action==11&&g_capture_slot==1);
 darkwatch::capture_result=input::kMouseWheel;darkwatch::capture_active=false;Frame();
 CHECK(g_controls_draft.bindings[11].keys[0]=='P'&&g_controls_draft.bindings[11].keys[1]==input::kMouseWheel);
 CHECK(button_centers.count("Mouse Wheel")&&button_centers["P"].y==button_centers["Mouse Wheel"].y);
 CHECK(g_controls_draft.bindings[1].keys[0]=='J'&&g_controls_draft.bindings[1].keys[1]=='K');
 g_controls_draft.bindings[11]={};
 g_original_draft.controller_preset=0;Frame();
 CHECK(button_centers["J"].y==button_centers["K"].y&&button_centers["J"].x<button_centers["K"].x);
 CHECK(button_centers.count("W")&&button_centers.count("S")&&ImGui::GetDrawData()->TotalVtxCount>100);
 // A keyboard primary and wheel alternate edit the same saved physical binding pair.
 ClickNamed("J",true);CHECK(darkwatch::capture_active&&g_capture_action==1&&g_capture_slot==0);
 CHECK(std::strstr(g_notice,"scroll the wheel"));
 darkwatch::capture_result='L';darkwatch::capture_active=false;Frame();
 CHECK(g_controls_draft.bindings[1].keys[0]=='L'&&g_controls_draft.bindings[1].keys[1]=='K');
 ClickNamed("K",true);CHECK(darkwatch::capture_active&&g_capture_action==1&&g_capture_slot==1);
 darkwatch::capture_result=input::kMouseWheel;darkwatch::capture_active=false;Frame();
 CHECK(g_controls_draft.bindings[1].keys[0]=='L'&&g_controls_draft.bindings[1].keys[1]==input::kMouseWheel);
 CHECK(darkwatch::controls.bindings[1].keys[0]=='J'&&darkwatch::controls.bindings[1].keys[1]=='K');
 // Wheel conflicts name the existing action; Cancel preserves it, Replace moves it.
 ClickNamed("W",true);darkwatch::capture_result=input::kMouseWheel;darkwatch::capture_active=false;Frame();Frame();
 CHECK(g_conflict_action==1);
 CHECK(std::find(rendered_text.begin(),rendered_text.end(),"Mouse Wheel is assigned to SWITCH WEAPONS. Replace that assignment?")!=rendered_text.end());
 ClickNamed("CANCEL");CHECK(g_controls_draft.bindings[16].keys[0]=='W'&&g_controls_draft.bindings[1].keys[1]==input::kMouseWheel);
 ClickNamed("W",true);darkwatch::capture_result=input::kMouseWheel;darkwatch::capture_active=false;Frame();Frame();
 ClickNamed("REPLACE");CHECK(g_controls_draft.bindings[16].keys[0]==input::kMouseWheel&&!g_controls_draft.bindings[1].keys[1]);
 ClickNamed("Mouse Wheel",true);darkwatch::capture_result='W';darkwatch::capture_active=false;Frame();
 // Primary/alternate remain aliases: reusing a key on the same action moves it without a conflict.
 ClickNamed("L",true);darkwatch::capture_result=input::kMouseWheel;darkwatch::capture_active=false;Frame();
 CHECK(g_conflict_action<0&&g_controls_draft.bindings[1].keys[0]==input::kMouseWheel&&!g_controls_draft.bindings[1].keys[1]);
 g_controls_draft.bindings[1].keys[1]='K';Frame();
 ClickNamed("K",true);darkwatch::capture_result=input::kMouseWheel;darkwatch::capture_active=false;Frame();
 CHECK(g_conflict_action<0&&!g_controls_draft.bindings[1].keys[0]&&g_controls_draft.bindings[1].keys[1]==input::kMouseWheel);
 ClickNamed("Mouse Wheel",true);darkwatch::capture_result=darkwatch::kCaptureClear;darkwatch::capture_active=false;Frame();
 CHECK(!g_controls_draft.bindings[1].keys[0]&&!g_controls_draft.bindings[1].keys[1]);
 ClickNamed("RESET DEFAULTS");CHECK(g_controls_draft.bindings[1].keys[0]=='J'&&g_controls_draft.bindings[1].keys[1]=='K');
 ClickNamed("J",true);darkwatch::capture_result='L';darkwatch::capture_active=false;Frame();
 ClickNamed("K",true);darkwatch::capture_result=input::kMouseWheel;darkwatch::capture_active=false;Frame();
 ClickNamed("APPLY");Poll();CHECK(darkwatch::controls.bindings[1].keys[0]=='L'&&darkwatch::controls.bindings[1].keys[1]==input::kMouseWheel);
 // Back discards an unapplied change; reopening reads the last applied keyboard/wheel pair.
 ClickNamed("L",true);darkwatch::capture_result='J';darkwatch::capture_active=false;Frame();ClickNamed("BACK");Poll();
 route.route=darkwatch::GraphicsMenuRoute::OptionsMain;Poll();Poll();Frame();
 route.route=darkwatch::GraphicsMenuRoute::Controls;Poll();Frame();
 CHECK(g_controls_draft.bindings[1].keys[0]=='L'&&g_controls_draft.bindings[1].keys[1]==input::kMouseWheel);
 CHECK(!g_page_graphics&&!button_centers.count("GRAPHICS")&&!button_centers.count("CONTROLS"));
 auto controls_before=darkwatch::controls_applies,original_before=darkwatch::original_applies;
 // Click an actual binding button; capture completion only edits the draft.
 ClickNamed("W",true);CHECK(darkwatch::capture_active&&g_capture_action==16&&g_capture_slot==0);
 ClickNamed("APPLY");CHECK(darkwatch::controls_applies==controls_before&&darkwatch::capture_active&&g_capture_action==16);
 darkwatch::capture_result='Z';darkwatch::capture_active=false;Frame();
 CHECK(g_controls_draft.bindings[16].keys[0]=='Z'&&darkwatch::controls.bindings[16].keys[0]=='W');
 // Conflict is explicit and Cancel leaves both actions untouched.
 ClickNamed("Z",true);darkwatch::capture_result='S';darkwatch::capture_active=false;Frame();Frame();
 CHECK(g_conflict_action==17&&g_controls_draft.bindings[16].keys[0]=='Z');
 ClickNamed("CANCEL");CHECK(g_conflict_action<0&&g_controls_draft.bindings[17].keys[0]=='S');
 ClickNamed("Z",true);darkwatch::capture_result='S';darkwatch::capture_active=false;Frame();Frame();
 ClickNamed("REPLACE");CHECK(g_controls_draft.bindings[16].keys[0]=='S'&&!g_controls_draft.bindings[17].keys[0]);
 // Reserved input keeps a visible capture active for retry; Escape cancels only capture.
 ClickNamed("S",true);darkwatch::capture_result=darkwatch::kCaptureReserved;Frame();
 CHECK(darkwatch::capture_active&&g_capture_action==16&&std::strstr(g_notice,"reserved"));
 darkwatch::capture_result=darkwatch::kCaptureCancelled;darkwatch::capture_active=false;
 io.AddKeyEvent(ImGuiKey_Escape,true);Frame();CHECK(g_open&&!g_leave&&g_capture_action<0);
 io.AddKeyEvent(ImGuiKey_Escape,false);Frame();
 ClickNamed("S",true);darkwatch::capture_result=darkwatch::kCaptureClear;darkwatch::capture_active=false;Frame();
 CHECK(!g_controls_draft.bindings[16].keys[0]);
 ClickNamed("RESET DEFAULTS");CHECK(g_controls_draft.bindings[16].keys[0]=='W'&&darkwatch::controls_applies==controls_before);
 g_original_draft.invert=true;g_original_draft.sensitivity=7;g_controls_draft.mouse_millidegrees=75;
 ClickNamed("APPLY");CHECK(darkwatch::controls_applies==controls_before+1&&darkwatch::controls.mouse_millidegrees==75);
 CHECK(darkwatch::original_applies==original_before);Poll();CHECK(darkwatch::original_applies==original_before+1&&route.invert&&route.sensitivity==7);
 // Host save failure still queues original profile changes and preserves live PC settings.
 save_ok=false;g_original_draft.vibration=false;ApplyControls();Poll();CHECK(!route.vibration&&std::strstr(g_notice,"Could not save"));save_ok=true;
 // Every controller family uses the host layout; returning retains unapplied PC draft.
 g_controls_draft.mouse_millidegrees=99;g_original_draft.invert=false;g_original_draft.vibration=true;g_original_draft.sensitivity=3;
 ClickNamed("CONTROLLER LAYOUT...",true);Frame();CHECK(g_controller_layout&&!g_configuring);
 Poll();CHECK(darkwatch::configure_calls==0&&g_open);
 g_original_draft.controller_preset=2;ClickNamed("BACK");Frame();CHECK(!g_controller_layout&&g_open&&g_controls_draft.mouse_millidegrees==99);
 CHECK(!g_page_graphics&&!button_centers.count("GRAPHICS")&&!button_centers.count("CONTROLS"));
 CHECK(!g_original_draft.invert&&g_original_draft.vibration&&g_original_draft.sensitivity==3);
 CHECK(g_original_draft.controller_preset==2&&!std::strcmp(ActionName(16),"LOOK UP"));
 ClickNamed("BACK");CHECK(g_leave&&!g_open);Poll();route.route=darkwatch::GraphicsMenuRoute::OptionsMain;Poll();Frame();
 route.route=darkwatch::GraphicsMenuRoute::Controls;Poll();Frame();CHECK(g_controls_draft.mouse_millidegrees==75);
 // Direct page/owner changes need no hidden render frame to cancel an outstanding capture.
 ClickNamed("W",true);CHECK(darkwatch::capture_active&&g_capture_action==16);
 route.route=darkwatch::GraphicsMenuRoute::Visual;Poll();Frame();
 CHECK(g_open&&!g_controls&&!darkwatch::capture_active&&g_capture_action<0&&g_conflict_action<0);
 CHECK(!button_centers.count("GRAPHICS")&&!button_centers.count("CONTROLS"));
 route.route=darkwatch::GraphicsMenuRoute::Controls;Poll();Frame();ClickNamed("W",true);
 CHECK(!g_page_graphics&&!button_centers.count("GRAPHICS")&&!button_centers.count("CONTROLS"));
 route.options+=0x100;Poll();Frame();CHECK(!darkwatch::capture_active&&g_capture_action<0);
 // Conflicts are page-owned, so asynchronous route/owner changes cannot leave a modal behind.
 ClickNamed("W",true);darkwatch::capture_result='S';darkwatch::capture_active=false;Frame();Frame();
 CHECK(g_conflict_action==17);route.options+=0x100;Poll();Frame();CHECK(g_conflict_action<0&&g_capture_action<0);
 auto untouched=g_controls_draft.bindings;ReplaceBinding();CHECK(!std::memcmp(&g_controls_draft.bindings,&untouched,sizeof(untouched)));
 CHECK(!ImGui::IsPopupOpen(nullptr,ImGuiPopupFlags_AnyPopupId|ImGuiPopupFlags_AnyPopupLevel));
 // Capturing Mouse1 over the footer cannot also accept the newly appearing conflict.
 g_controls_draft.bindings[15].keys[0]=1;
 ClickNamed("W",true);CHECK(g_capture_action==16);
 auto point=button_centers["APPLY"];io.AddMousePosEvent(point.x,point.y);
 darkwatch::capture_result=1;darkwatch::capture_active=false;
 io.AddMouseButtonEvent(0,true);Frame();CHECK(g_conflict_action==15);
 io.AddMouseButtonEvent(0,false);Frame();CHECK(g_conflict_action==15);
 CHECK(g_controls_draft.bindings[16].keys[0]=='W'&&g_controls_draft.bindings[15].keys[0]==1);
 ClickNamed("REPLACE");CHECK(g_conflict_action<0&&g_controls_draft.bindings[16].keys[0]==1&&!g_controls_draft.bindings[15].keys[0]);
 // A stale Escape event on the result frame also cannot choose the new confirmation.
 g_controls_draft.bindings[16].keys[0]='W';g_controls_draft.bindings[15].keys[0]=1;Frame();
 ClickNamed("W",true);darkwatch::capture_result=1;darkwatch::capture_active=false;
 io.AddKeyEvent(ImGuiKey_Escape,true);Frame();CHECK(g_conflict_action==15);
 io.AddKeyEvent(ImGuiKey_Escape,false);Frame();CHECK(g_conflict_action==15);
 ClickNamed("CANCEL");CHECK(g_conflict_action<0&&g_controls_draft.bindings[16].keys[0]=='W');
 // An untagged Pause Controls route is still a standalone page, never a combined fallback.
 route.paused=true;route.page+=4;Poll();Frame();g_controls_draft.mouse_millidegrees=88;
 CHECK(g_open&&g_controls&&!g_page_graphics&&g_open_pause_entry==0);
 CHECK(!button_centers.count("GRAPHICS")&&!button_centers.count("CONTROLS"));
 // Independent Graphics retains view settings when applying only the HD interface option.
 route.paused=false;route.route=darkwatch::GraphicsMenuRoute::Visual;route.page+=4;Poll();Frame();
 CHECK(g_open&&!g_controls&&DarkwatchGraphicsVisible()&&!g_leave);
 ClickField("##fov",.7f);ClickField("##reticle",.6f);ClickField("##weapon_fov",.9f);SelectQuality("##cutscene_borders",1,"On");SelectFps(true);CHECK(g_view_draft.fov_percent>100&&g_view_draft.show_fps);
 auto hd_displays=displays;auto hd_before=g_view_draft;
 SelectQuality("##hd_ui",0,"Off");ApplyChanges();CHECK(!g_confirm&&displays==hd_displays&&!darkwatch::view::Snapshot().hd_ui);
 SelectQuality("##hd_ui",1,"On");ApplyChanges();CHECK(!g_confirm&&displays==hd_displays&&darkwatch::view::Snapshot().hd_ui);
 CHECK(darkwatch::view::Snapshot().fov_percent==hd_before.fov_percent&&darkwatch::view::Snapshot().reticle_percent==hd_before.reticle_percent&&darkwatch::view::Snapshot().show_fps==hd_before.show_fps);
 CHECK(darkwatch::view::Snapshot().viewmodel_fov_percent==hd_before.viewmodel_fov_percent&&darkwatch::view::Snapshot().cutscene_borders==hd_before.cutscene_borders);
 auto original_subtitles=subtitle_calls;g_subtitles_draft=true;ApplyChanges();Poll();CHECK(subtitle_calls==original_subtitles);
 io.AddMouseButtonEvent(1,true);Frame();CHECK(g_leave&&!g_open);
 io.AddMouseButtonEvent(1,false);route.route=darkwatch::GraphicsMenuRoute::OptionsMain;Poll();Poll();Frame();Frame();
 route.paused=true;route.route=darkwatch::GraphicsMenuRoute::Controls;route.page+=4;Poll();Frame();Frame();
 CHECK(g_open&&g_controls&&!g_page_graphics&&g_open_pause_entry==0&&g_controls_draft.mouse_millidegrees==75);
 CHECK(!button_centers.count("GRAPHICS")&&!button_centers.count("CONTROLS"));
 // Right Mouse during capture binds instead of backing out; its result frame stays isolated.
 ClickNamed("W",true);darkwatch::capture_result=2;darkwatch::capture_active=false;
 io.AddMouseButtonEvent(1,true);Frame();CHECK(g_open&&!g_leave&&g_controls_draft.bindings[16].keys[0]==2);
 io.AddMouseButtonEvent(1,false);Frame();
 io.AddMouseButtonEvent(1,true);Frame();CHECK(g_leave&&!g_open);
 // Pause itself has no host side panel; the native menu opens its owned page.
 route={};route.route=darkwatch::GraphicsMenuRoute::OptionsMain;route.paused=true;
 route.pause_settings_available=true;route.options=0x225500;route.page=0x226600;
 Poll();Poll();Frame();Frame();CHECK(!g_open&&!DarkwatchGraphicsVisible());
 CHECK(!ImGui::FindWindowByName("Pause settings"));
 darkwatch::native_pause_owner=route.options;darkwatch::native_pause_entry=1;
 button_centers.clear();
 route.route=darkwatch::GraphicsMenuRoute::Controls;Poll();Frame();
 CHECK(g_open&&g_controls&&g_page_graphics&&g_open_pause_entry==1);
 CHECK(!button_centers.count("GRAPHICS")&&!button_centers.count("CONTROLS"));
 CheckNavigationOutline("pause Graphics");
 const auto pause_saved=darkwatch::view::Snapshot();
 SelectQuality("##movie_scaling",1,"Fill Screen");CHECK(!g_view_draft.movie_aspect_fit);
 ClickField("##weapon_fov",.25f);SelectQuality("##cutscene_borders",0,"Off");
 CHECK(g_view_draft.viewmodel_fov_percent<100&&!g_view_draft.cutscene_borders&&darkwatch::view::Snapshot().viewmodel_fov_percent==pause_saved.viewmodel_fov_percent&&darkwatch::view::Snapshot().cutscene_borders==pause_saved.cutscene_borders);
 auto pause_displays=displays;ClickNamed("APPLY");CHECK(!g_confirm&&displays==pause_displays);
 CHECK(darkwatch::view::Snapshot().viewmodel_fov_percent==g_view_draft.viewmodel_fov_percent&&!darkwatch::view::Snapshot().cutscene_borders);
 const auto pause_applied=darkwatch::view::Snapshot();
 ClickField("##weapon_fov",.9f);SelectQuality("##cutscene_borders",1,"On");
 // A direct Pause entry returns straight through the original B page pop.
 ClickNamed("BACK");CHECK(g_leave);p=Poll();CHECK(p.analog[1]==255);
 CHECK(darkwatch::view::Snapshot().viewmodel_fov_percent==pause_applied.viewmodel_fov_percent&&!darkwatch::view::Snapshot().cutscene_borders);
 route.route=darkwatch::GraphicsMenuRoute::OptionsMain;Poll();Poll();Frame();Frame();
 CHECK(!g_leave&&!g_open);
 button_centers.clear();darkwatch::native_pause_entry=2;route.route=darkwatch::GraphicsMenuRoute::Controls;Poll();Frame();
 CHECK(g_open&&g_controls&&!g_page_graphics&&g_open_pause_entry==2);
 CHECK(!button_centers.count("GRAPHICS")&&!button_centers.count("CONTROLS"));
 CheckNavigationOutline("pause Controls");
 // Native Pause uses the same single weapon row and wheel capture path.
 route.controller_preset=0;g_original_draft.controller_preset=0;Frame();
 CHECK(std::count(rendered_text.begin(),rendered_text.end(),"SWITCH WEAPONS")==1);
 ClickNamed("K",true);CHECK(g_capture_action==1&&g_capture_slot==1);
 darkwatch::capture_result=input::kMouseWheel;darkwatch::capture_active=false;Frame();ClickNamed("APPLY");
 CHECK(darkwatch::controls.bindings[1].keys[0]=='J'&&darkwatch::controls.bindings[1].keys[1]==input::kMouseWheel);
 ClickNamed("BACK");p=Poll(0,0,255);CHECK(p.analog[1]==255);
 route.route=darkwatch::GraphicsMenuRoute::OptionsMain;p=Poll(0,0,255);CHECK(!p.analog[1]&&g_block_release);
 Poll();Frame();Frame();CHECK(!g_block_release&&!g_leave);
 // A foreign owner's Graphics token cannot turn this Controls page into Graphics.
 darkwatch::native_pause_entry=1;route.options+=4;route.route=darkwatch::GraphicsMenuRoute::Controls;
 Poll();Frame();CHECK(g_open&&!g_page_graphics&&g_open_pause_entry==0);
 CHECK(!button_centers.count("GRAPHICS")&&!button_centers.count("CONTROLS"));
 ImGui::DestroyContext();std::puts("actual ImGui Graphics + Controls: standalone main/pause pages, right-click Back/capture isolation, slider/subtitles, real Apply/Keep/Revert clicks and timeout/save failure, single switch-weapons row, keyboard/wheel primary and alternate across five presets and both menu contexts, 20-action rebind/capture/conflict/cancel/clear/defaults, original settings/layout roundtrip passed");
}
'''

CONTROLLER_COVERAGE = r'''
 // Family layouts use the themed host page and the same unapplied Controls draft.
 io.AddMouseButtonEvent(1,false);Frame();
 for(bool paused:{false,true}) for(auto family:{input::ControllerFamily::Xbox,input::ControllerFamily::PlayStation,input::ControllerFamily::Switch}) {
  route.route=darkwatch::GraphicsMenuRoute::Hidden;Poll();Poll();Frame();Frame();
  route={};route.route=darkwatch::GraphicsMenuRoute::Controls;route.options=paused?0x411100:0x422200;
  route.page=route.options+0x100;route.paused=paused;route.controls_available=true;route.controller_preset=0;
  route.sensitivity_min=1;route.sensitivity_max=10;route.sensitivity=5;
  if(paused){darkwatch::native_pause_owner=route.options;darkwatch::native_pause_entry=2;}
  input::device={1,true,family};Poll();Poll();Frame();Frame();CHECK(g_open&&!g_page_graphics&&g_open_pause_entry==(paused?2u:0u));
  CHECK(!button_centers.count("GRAPHICS")&&!button_centers.count("CONTROLS"));
  g_controls_draft.mouse_millidegrees=143;g_original_draft.invert=true;g_original_draft.sensitivity=8;
  const auto kept_bindings=g_controls_draft.bindings;
  const auto configured=darkwatch::configure_calls,applied=darkwatch::controls_applies,saved=saves,presets=darkwatch::preset_applies;
  for(unsigned exit=0;exit<4;++exit){
   input::connected_family=family;input::device={1,exit%2==0,exit%2==0?family:input::ControllerFamily::Xbox};
   ClickNamed("CONTROLLER LAYOUT...",true);Poll();Frame();Frame();
   CHECK(g_controller_layout&&!g_configuring&&g_open&&!g_leave&&g_layout_family==family);
   CHECK(darkwatch::configure_calls==configured&&darkwatch::controls_applies==applied&&saves==saved);
   CHECK(button_centers.count("BACK")&&field_bounds.count("##controller preset"));
   CHECK(std::find(rendered_text.begin(),rendered_text.end(),family==input::ControllerFamily::Xbox?"XBOX CONTROLLER":family==input::ControllerFamily::PlayStation?"PLAYSTATION CONTROLLER":"SWITCH CONTROLLER")!=rendered_text.end());
   CHECK(std::count(rendered_text.begin(),rendered_text.end(),"LOOK / AIM")==1);
   CHECK(std::count(rendered_text.begin(),rendered_text.end(),"MOVE")==1);
   for(unsigned button=0;button<16;++button)CHECK(std::find(rendered_text.begin(),rendered_text.end(),ActionName(button))!=rendered_text.end());
   auto* layout=ImGui::FindWindowByName("Controls")->DC.ChildWindows[0];CHECK(layout->ScrollMax.y>0);
   // Use the actual preset selector; it must change only the draft before Apply.
   auto bounds=field_bounds["##controller preset"];Click(bounds.z-10,(bounds.y+bounds.w)/2);Frame();
   auto* popup=ImGui::FindWindowByName("##Combo_00");CHECK(popup&&popup->Active);
   const auto top=popup->WorkRect.Min;const float line=bounds.w-bounds.y-2*ImGui::GetStyle().FramePadding.y;
   Click(top.x+30,top.y+line/2+2*(line+ImGui::GetStyle().ItemSpacing.y));Frame();
   CHECK(g_original_draft.controller_preset==2&&route.controller_preset==0&&darkwatch::preset_applies==presets);
   // Switching to the mouse on this page keeps the chosen controller illustration.
   input::device={2,false,input::ControllerFamily::Xbox};Frame();CHECK(g_layout_family==family);
   if(exit==0)ClickNamed("BACK");
   if(exit==1){io.AddKeyEvent(ImGuiKey_Escape,true);Frame();io.AddKeyEvent(ImGuiKey_Escape,false);Frame();}
   if(exit==2){io.AddMouseButtonEvent(1,true);Frame();Frame();Frame();io.AddMouseButtonEvent(1,false);Frame();}
   if(exit==3){Poll(0,0,255);Frame();Frame();Frame();Poll();Frame();Frame();}
   CHECK(!g_controller_layout&&g_open&&!g_leave&&!g_configuring);
   CHECK(g_controls_draft.mouse_millidegrees==143&&g_original_draft.invert&&g_original_draft.sensitivity==8);
   CHECK(!std::memcmp(&g_controls_draft.bindings,&kept_bindings,sizeof(kept_bindings)));
   CHECK(g_original_draft.controller_preset==2&&darkwatch::configure_calls==configured&&darkwatch::controls_applies==applied&&saves==saved);
  }
  ClickNamed("APPLY");CHECK(darkwatch::controls_applies==applied+1&&route.controller_preset==0);
  Poll();CHECK(darkwatch::preset_applies==presets+1&&route.controller_preset==2);
  // PC Reset Defaults does not silently reset the separately chosen controller layout.
  ClickNamed("RESET DEFAULTS");CHECK(g_original_draft.controller_preset==2&&route.controller_preset==2);
  CHECK(darkwatch::controls_applies==applied+1&&darkwatch::preset_applies==presets+1);
  // Holding the activating face button must not activate the new page again.
  auto* host=ImGui::FindWindowByName("Controls");auto* scroll=host->DC.ChildWindows[0];
  auto p=button_centers["CONTROLLER LAYOUT..."];
  ImGui::SetScrollY(scroll,scroll->Scroll.y+p.y-(scroll->InnerRect.Min.y+scroll->InnerRect.Max.y)/2);Frame();Frame();
  io.AddMousePosEvent(-100,-100);Frame();
  ImGui::FocusWindow(scroll);ImGui::SetFocusID(button_ids["CONTROLLER LAYOUT..."],scroll);GImGui->NavDisableHighlight=false;
  input::device={3,true,family};Poll(0,255);Frame();Frame();
  CHECK(g_controller_layout&&!g_leave&&!g_configuring);
  for(unsigned held=0;held<4;++held){Poll(0,255);Frame();CHECK(g_controller_layout&&!g_leave);}
  Poll();Frame();Frame();CHECK(!ImGui::IsPopupOpen(nullptr,ImGuiPopupFlags_AnyPopupId|ImGuiPopupFlags_AnyPopupLevel));
  Poll(0,0,255);Frame();Frame();CHECK(!g_controller_layout&&g_open&&!g_leave);
  Poll();Frame();Frame();
  input::device={3,true,family};ClickNamed("CONTROLLER LAYOUT...",true);Frame();CHECK(g_controller_layout);
  route.options+=0x1000;Poll();Frame();CHECK(!g_controller_layout&&g_open);
 }
 input::device={};input::connected_family=input::ControllerFamily::Xbox;
'''


PLAYER_TWO_COVERAGE = r'''
 // P2's pause publishes the same themed page but edits only P2's native controls.
 auto PollTwo=[](unsigned buttons=0,unsigned a=0,unsigned b=0){
  input::Pad p{};p.connected=true;p.buttons=uint16_t(buttons);p.analog[0]=uint8_t(a);p.analog[1]=uint8_t(b);
  DarkwatchGraphicsPad(1,p);return p;
 };
 for(auto family:{input::ControllerFamily::Xbox,input::ControllerFamily::PlayStation,input::ControllerFamily::Switch}){
  route={};Poll();PollTwo();Frame();Frame();
  route.route=darkwatch::GraphicsMenuRoute::Controls;route.options=0x433300;route.page=0x433400;
  route.paused=true;route.input_port=1;route.controls_available=true;route.controller_preset=0;
  route.sensitivity_min=1;route.sensitivity_max=10;route.sensitivity=5;
  darkwatch::native_pause_owner=route.options;darkwatch::native_pause_entry=2;
  input::device={1,false,input::ControllerFamily::Xbox};input::player_two_family=family;
  field_bounds.clear();button_centers.clear();Poll();PollTwo();Frame();Frame();
  CHECK(g_open&&g_open_pause_entry==2&&!g_page_graphics&&PlayerTwoControls());
  CHECK(!button_centers.count("GRAPHICS")&&!button_centers.count("CONTROLS"));
  CHECK(g_navigation_port==1&&field_bounds.count("##controller sensitivity"));
  for(const char* hidden:{"MOUSE SENSITIVITY","ZOOM SENSITIVITY","AIMING ASSISTANCE","LOOK CENTERING","KEYBOARD AND MOUSE BINDINGS"})
   CHECK(std::find(rendered_text.begin(),rendered_text.end(),hidden)==rendered_text.end());
  CHECK(!button_centers.count("RESET DEFAULTS"));
  const auto pc_before=darkwatch::controls;
  const auto applies_before=darkwatch::controls_applies,saves_before=saves;
  const auto original_before=darkwatch::original_applies,presets_before=darkwatch::preset_applies,configured=darkwatch::configure_calls;
  Poll(2);CHECK(g_pad==0); // P1 cannot move P2's overlay selection.
  auto two=PollTwo(2);CHECK(g_pad==2&&two.buttons==0);PollTwo();Frame();
  ClickNamed("CONTROLLER LAYOUT...",true);Frame();
  CHECK(g_controller_layout&&g_layout_family==family&&!g_configuring&&darkwatch::configure_calls==configured);
  CHECK(std::find(rendered_text.begin(),rendered_text.end(),family==input::ControllerFamily::Xbox?"XBOX CONTROLLER":
        family==input::ControllerFamily::Xbox?"XBOX CONTROLLER":family==input::ControllerFamily::PlayStation?"PLAYSTATION CONTROLLER":"SWITCH CONTROLLER")!=rendered_text.end());
  auto bounds=field_bounds["##controller preset"];Click(bounds.z-10,(bounds.y+bounds.w)/2);Frame();
  auto* popup=ImGui::FindWindowByName("##Combo_00");CHECK(popup&&popup->Active);
  const auto top=popup->WorkRect.Min;const float line=bounds.w-bounds.y-2*ImGui::GetStyle().FramePadding.y;
  Click(top.x+30,top.y+line/2+2*(line+ImGui::GetStyle().ItemSpacing.y));Frame();
  CHECK(g_original_draft.controller_preset==2&&route.controller_preset==0);
  ClickNamed("BACK");Frame();g_original_draft.invert=true;g_original_draft.vibration=false;g_original_draft.sensitivity=8;
  ClickNamed("APPLY");Poll();PollTwo();Frame();
  CHECK(route.invert&&!route.vibration&&route.sensitivity==8&&route.controller_preset==2);
  CHECK(darkwatch::original_applies==original_before+1&&darkwatch::preset_applies==presets_before+1);
  CHECK(darkwatch::controls_applies==applies_before+1&&saves==saves_before+1);
  CHECK(!std::memcmp(&darkwatch::controls,&pc_before,sizeof(pc_before)));
  // Cancel a fresh edit: no native setter, no PC settings write, Back on P2 only.
  g_original_draft.sensitivity=2;g_original_draft.controller_preset=4;
  ClickNamed("BACK");auto one=Poll(0,0,255);CHECK(!one.analog[1]);
  two=PollTwo(0,0,255);CHECK(two.analog[1]==255);
  route.route=darkwatch::GraphicsMenuRoute::OptionsMain;Poll();PollTwo();Poll();PollTwo();Frame();Frame();
  CHECK(!g_open&&!g_leave&&!g_block_release&&route.sensitivity==8&&route.controller_preset==2);
  CHECK(darkwatch::original_applies==original_before+1&&darkwatch::controls_applies==applies_before+1);
 }
 // Main-menu Options returns to player-one navigation and PC binding controls.
 route={};route.route=darkwatch::GraphicsMenuRoute::Controls;route.options=0x422200;route.page=0x422300;
 route.controls_available=true;route.controller_preset=0;
 Poll();Poll();Frame();Frame();CHECK(g_navigation_port==0&&!PlayerTwoControls());
 CHECK(std::find(rendered_text.begin(),rendered_text.end(),"KEYBOARD AND MOUSE BINDINGS")!=rendered_text.end());
 input::device={};input::connected_family=input::player_two_family=input::ControllerFamily::Xbox;
 std::puts("PASS real ImGui P2 Controls: owner-port navigation/Back, Xbox/PS/Switch presets, Apply/Cancel, PC settings unchanged, main-menu P1 restoration");
'''


CONTROLLER_AUDIO_UI = r'''
int main(){
 ImGui::CreateContext();auto& io=ImGui::GetIO();io.IniFilename=nullptr;
 io.ConfigFlags|=ImGuiConfigFlags_NavEnableKeyboard|ImGuiConfigFlags_NavEnableGamepad;
 ImFontConfig font;font.SizePixels=22;g_body=io.Fonts->AddFontDefault(&font);g_title=g_body;
 unsigned char* pixels;int w,h;io.Fonts->GetTexDataAsRGBA32(&pixels,&w,&h);
 g_modes={{1280,720},{1920,1080},{2560,1440}};darkwatch::controls=darkwatch::ControlsDefaults();
 auto hidden=[](){route={};Poll();Poll();Frame();Frame();};
 auto controls=[&](unsigned port){
  hidden();route.route=darkwatch::GraphicsMenuRoute::Controls;route.options=0x433300+port*0x1000;route.page=route.options+0x100;
  route.controls_available=true;route.controller_preset=0;route.sensitivity=5;route.sensitivity_min=1;route.sensitivity_max=10;
  route.paused=port!=0;route.input_port=port;
  if(port){darkwatch::native_pause_owner=route.options;darkwatch::native_pause_entry=2;}
  Poll();Poll();Frame();Frame();CHECK(g_open&&ControlsPort()==int(port));
 };
 // Widget clicks drive the production row/capture state; only physical reports are stubbed here.
 // The companion pad-bindings suite exercises real SDL polling and remapping end to end.
 for(unsigned port:{0u,1u,2u,3u})for(auto family:{input::ControllerFamily::Xbox,input::ControllerFamily::PlayStation,input::ControllerFamily::Switch}){
  input::maps[port]=input::DefaultPadBindings();
  input::connected_family=input::player_two_family=family;input::device={1,true,family};controls(port);
  const auto other=input::maps[(port+1)%4];const auto pc=darkwatch::controls;
  const auto applied=input::pad_applies,saved=saves;
  ClickNamed("CONTROLLER LAYOUT...",true);Frame();CHECK(g_controller_layout&&g_layout_family==family);
  CHECK(layout_rows.size()==24);
  ClickLayoutRow(0);CHECK(g_pad_capture_action==8&&input::pad_capture&&input::pad_owner==int(port));
  // B is a valid gameplay binding and must not also close the layout.
  input::pad_capture_result=10;io.AddKeyEvent(ImGuiKey_GamepadFaceRight,true);Frame();
  CHECK(g_open&&g_controller_layout&&g_pad_capture_action<0&&g_pad_draft[8]==9&&g_pad_draft[9]==8);
  io.AddKeyEvent(ImGuiKey_GamepadFaceRight,false);Frame();Frame();
  CHECK(input::maps[port]==input::DefaultPadBindings()&&input::pad_applies==applied&&saves==saved);
  const auto draft=g_pad_draft;
  ClickLayoutRow(1);CHECK(g_pad_capture_action==9);ClickNamed("CANCEL");Frame();
  CHECK(!input::pad_capture&&g_pad_capture_action<0&&g_controller_layout&&g_pad_draft==draft);
  ClickLayoutRow(1);io.AddKeyEvent(ImGuiKey_Escape,true);Frame();io.AddKeyEvent(ImGuiKey_Escape,false);Frame();
  CHECK(!input::pad_capture&&g_pad_capture_action<0&&g_controller_layout&&g_pad_draft==draft);
  ClickLayoutRow(1);input::pad_capture_result=input::kPadCaptureCancelled;Frame();Frame();
  CHECK(!input::pad_capture&&g_pad_capture_action<0&&g_controller_layout&&g_pad_draft==draft);
  input::pad_present=false;ClickLayoutRow(0);CHECK(g_pad_capture_action<0&&std::strstr(g_notice,"Connect"));input::pad_present=true;
  ClickNamed("RESET BUTTONS");CHECK(g_pad_draft==input::DefaultPadBindings()&&input::maps[port]==input::DefaultPadBindings());
  ClickLayoutRow(0);input::pad_capture_result=10;Frame();Frame();
  ClickNamed("BACK");Frame();CHECK(!g_controller_layout&&g_pad_draft[8]==9);
  ClickNamed("APPLY");CHECK(input::maps[port][8]==9&&input::maps[port][9]==8&&input::maps[(port+1)%4]==other);
  CHECK(input::pad_applies==applied+1&&saves==saved+1);Poll();Frame();
  if(port)CHECK(!std::memcmp(&pc,&darkwatch::controls,sizeof(pc)));
  // Back from Controls discards a pending reset, preserving the last applied per-player map.
  ClickNamed("CONTROLLER LAYOUT...",true);Frame();ClickNamed("RESET BUTTONS");ClickNamed("BACK");Frame();ClickNamed("BACK");
  controls(port);CHECK(g_pad_draft[8]==9&&input::maps[port][8]==9);
  ClickNamed("CONTROLLER LAYOUT...",true);Frame();ClickLayoutRow(0);CHECK(input::pad_capture);
  route.options+=4;Poll();Frame();CHECK(g_open&&!g_controller_layout&&!input::pad_capture&&g_pad_capture_action<0);
  CHECK(input::maps[port][8]==9&&input::maps[(port+1)%4]==other);
 }
 std::puts("PASS real ImGui pad rebinding: both players and three families, row capture, swap, B binding, cancel, reset, Apply, discard, owner changes");
 auto open_audio=[&](){
  hidden();route.route=darkwatch::GraphicsMenuRoute::Audio;route.options=0x611100;route.page=0x611200;
  route.audio_available=true;route.audio={80,70,60};Poll();Poll();Frame();Frame();CHECK(g_open&&g_audio&&!g_controls);
 };
 audio::SetSoundOutput(audio::SoundOutput::Stereo);open_audio();
 CHECK(std::find(rendered_text.begin(),rendered_text.end(),"Active output: Stereo.")!=rendered_text.end());
 audio::output_channels=8;Frame();
 CHECK(std::find(rendered_text.begin(),rendered_text.end(),"Active output: Stereo.")!=rendered_text.end());
 audio::output_channels=6;Frame();
 for(const char* field:{"##music","##effects","##speech"})CHECK(slider_ranges[field]==std::make_pair(0,100)&&slider_formats[field]=="%d%%");
 CHECK(GImGui->NavId==field_ids["##music"]);
 const auto native=darkwatch::audio_applies,saved=saves;
 CHECK(!ImGui::TempInputIsActive(field_ids["##music"]));
 ClickField("##music",.25f);ClickField("##effects",.5f);ClickField("##speech",.75f);
 CHECK(g_audio_draft.music>15&&g_audio_draft.music<35&&g_audio_draft.effects>40&&g_audio_draft.effects<60&&g_audio_draft.speech>65&&g_audio_draft.speech<85);
 SelectQuality("##sound output",1,"5.1 Surround");CHECK(g_sound_output_draft==1&&!audio::surround&&darkwatch::audio_applies==native&&saves==saved);
 const auto pending=g_audio_draft;ClickNamed("APPLY");CHECK(audio::surround&&saves==saved+1&&darkwatch::audio_applies==native);
 Poll();Frame();CHECK(darkwatch::audio_applies==native+1&&route.audio.music==pending.music&&route.audio.effects==pending.effects&&route.audio.speech==pending.speech);
 CHECK(audio::GetSoundOutput()==audio::SoundOutput::Surround51);
 CHECK(std::find(rendered_text.begin(),rendered_text.end(),"Active output: 5.1 Surround.")!=rendered_text.end());
 ClickNamed("RESET DEFAULTS");CHECK(g_audio_draft.music==100&&g_audio_draft.effects==100&&g_audio_draft.speech==100&&g_sound_output_draft==0);
 CHECK(audio::surround&&route.audio.music==pending.music&&darkwatch::audio_applies==native+1);
 ClickNamed("BACK");CHECK(!g_open);route.route=darkwatch::GraphicsMenuRoute::OptionsMain;Poll();Poll();Frame();Frame();
 route.route=darkwatch::GraphicsMenuRoute::Audio;Poll();Frame();CHECK(g_audio_draft.music==pending.music&&g_sound_output_draft==1);
 // A 7.1 draft keeps the currently active 5.1 hint until Apply. Unsupported
 // devices retain the request; changing capacity changes only active playback.
 SelectQuality("##sound output",2,"7.1 Surround");CHECK(g_sound_output_draft==2&&audio::GetSoundOutput()==audio::SoundOutput::Surround51);
 CHECK(std::find(rendered_text.begin(),rendered_text.end(),"7.1 unavailable on this device; playback will use 5.1.")!=rendered_text.end());
 ClickNamed("APPLY");Poll();Frame();CHECK(audio::GetSoundOutput()==audio::SoundOutput::Surround71&&audio::ActiveSoundOutput()==audio::SoundOutput::Surround51);
 audio::output_channels=8;Frame();
 CHECK(std::find(rendered_text.begin(),rendered_text.end(),"Active output: 7.1 Surround.")!=rendered_text.end());
 ClickNamed("BACK");open_audio();CHECK(g_sound_output_draft==2);
 ClickNamed("RESET DEFAULTS");ClickNamed("APPLY");Poll();Frame();CHECK(!audio::surround&&route.audio.music==100&&route.audio.effects==100&&route.audio.speech==100);
 // Saving host output and applying profile volumes report failures separately.
 save_ok=false;ClickNamed("APPLY");CHECK(std::strstr(g_notice,"Could not save"));save_ok=true;Poll();Frame();
 darkwatch::audio_apply_ok=false;ClickNamed("APPLY");Poll();Frame();CHECK(std::strstr(g_notice,"Could not apply audio"));darkwatch::audio_apply_ok=true;
 ClickField("##music",.4f);ClickNamed("APPLY");route.options+=4;route.audio={20,30,40};Poll();Frame();
 CHECK(g_audio_draft.music==20&&route.audio.music==20&&std::strstr(g_notice,"Could not apply audio"));
 // The Audio page remains usable on stereo hardware, with an explicit capability hint.
 audio::surround_available=false;SelectQuality("##sound output",2,"7.1 Surround");Frame();
 CHECK(std::find(rendered_text.begin(),rendered_text.end(),"Surround unavailable. Set up 5.1 or 7.1 speakers, then restart.")!=rendered_text.end());
 ClickNamed("APPLY");Poll();Frame();CHECK(audio::GetSoundOutput()==audio::SoundOutput::Surround71&&audio::ActiveSoundOutput()==audio::SoundOutput::Stereo);
 ClickNamed("BACK");open_audio();CHECK(g_sound_output_draft==2);
 // Audio is a separate native pause entry, for either owner, with a normal page pop on Back.
 for(unsigned port:{0u,1u,2u,3u}){
  hidden();route.route=darkwatch::GraphicsMenuRoute::Controls;route.paused=true;route.options=0x622200+port*0x1000;route.page=route.options+0x100;
  route.input_port=port;route.controls_available=true;route.audio_available=true;route.audio={60,50,40};
  button_centers.clear();darkwatch::native_pause_owner=route.options;darkwatch::native_pause_entry=1;
  Poll();Frame();Frame();CHECK(g_page_graphics&&!g_audio&&!button_centers.count("AUDIO..."));
  hidden();route.route=darkwatch::GraphicsMenuRoute::Controls;route.paused=true;route.options=0x622200+port*0x1000;route.page=route.options+0x100;
  route.input_port=port;route.controls_available=true;route.audio_available=true;route.audio={60,50,40};
  darkwatch::native_pause_owner=route.options;darkwatch::native_pause_entry=3;Poll();Frame();Frame();
  CHECK(g_open&&g_audio&&!g_page_graphics&&g_open_pause_entry==3&&g_navigation_port==port);
  CHECK(std::find(rendered_text.begin(),rendered_text.end(),"AUDIO")!=rendered_text.end());
  CHECK(std::find(rendered_text.begin(),rendered_text.end(),"KEYBOARD AND MOUSE BINDINGS")==rendered_text.end());
  ClickField("##music",.3f);ClickNamed("APPLY");Poll();Frame();CHECK(route.audio.music>20&&route.audio.music<40);
  ClickNamed("BACK");CHECK(!g_open&&g_leave);
  input::Pad other{};other.connected=true;other.analog[1]=255;DarkwatchGraphicsPad(int(1-port),other);CHECK(!other.analog[1]);
  input::Pad owner{};owner.connected=true;DarkwatchGraphicsPad(int(port),owner);CHECK(owner.analog[1]==255);
 }
 hidden();route.route=darkwatch::GraphicsMenuRoute::Controls;route.paused=true;route.options=0x633300;route.page=0x633400;
 darkwatch::native_pause_owner=route.options+4;darkwatch::native_pause_entry=3;Poll();Frame();Frame();CHECK(!g_audio);
 std::puts("PASS real ImGui Audio: mouse sliders/output, deferred Apply, defaults/discard, save/native failures, stale owner, stereo fallback, separate Pause Audio and owner Back for both players");
 ImGui::DestroyContext();
}
'''


GAMEPAD_UI = r'''
static void PadFrames(unsigned port,unsigned keys=0,unsigned frames=3){
 for(unsigned n=0;n<frames;++n){
  if(port)Poll(); // Port zero publishes the native route before the owner supplies navigation.
  input::Pad pad{};pad.connected=true;pad.buttons=uint16_t(keys&15);
  pad.analog[0]=(keys&16)?255:0;pad.analog[1]=(keys&32)?255:0;
  DarkwatchGraphicsPad(int(port),pad);Frame();
 }
}
static void PadTap(unsigned port,unsigned keys){PadFrames(port,keys);PadFrames(port);}
static void Navigate(unsigned port,unsigned direction,ImGuiID target){
 CHECK(target!=0);
 for(unsigned n=0;n<80&&GImGui->NavId!=target;++n)PadTap(port,direction);
 if(GImGui->NavId!=target)std::fprintf(stderr,"navigation target=%u actual=%u window=%s pad_capture=%d capture_active=%d\n",target,GImGui->NavId,GImGui->NavWindow?GImGui->NavWindow->Name:"none",g_pad_capture_action,int(input::pad_capture));
 CHECK(GImGui->NavId==target);
}
static void HidePage(){route={};darkwatch::character_owner=0;PadFrames(0,0,5);}
static void OpenControls(unsigned port){
 HidePage();route.route=darkwatch::GraphicsMenuRoute::Controls;route.options=0x433300;route.page=0x433400;
 route.controls_available=true;route.controller_preset=0;route.sensitivity=5;route.sensitivity_min=1;route.sensitivity_max=10;
 route.paused=port!=0;route.input_port=port;
 if(port){darkwatch::native_pause_owner=route.options;darkwatch::native_pause_entry=2;}
 PadFrames(port,0,5);CHECK(g_open&&g_controls&&g_navigation_port==port);
}
int main(){
 ImGui::CreateContext();auto& io=ImGui::GetIO();io.IniFilename=nullptr;
 io.ConfigFlags|=ImGuiConfigFlags_NavEnableKeyboard|ImGuiConfigFlags_NavEnableGamepad;
 ImFontConfig font;font.SizePixels=22;g_body=io.Fonts->AddFontDefault(&font);g_title=g_body;
 unsigned char* pixels;int w,h;io.Fonts->GetTexDataAsRGBA32(&pixels,&w,&h);
 io.AddMousePosEvent(-100,-100);input::device={1,true,input::ControllerFamily::PlayStation};
 record_combo_text=false; // Logging may change off-screen clipping; navigation must use normal rendering.
 g_modes={{1280,720},{1920,1080},{2560,1440}};
 darkwatch::controls=darkwatch::ControlsDefaults();
 // All navigation below goes through the actual controller publication bridge.
 // No mouse clicks, navigation IDs, focus, or scroll positions are assigned.
 route={darkwatch::GraphicsMenuRoute::Visual,0x123400,0x123500,true,false};PadFrames(0,0,5);
 CHECK(GImGui->NavId==field_ids["##display"]);
 PadTap(0,16);CHECK(ImGui::IsPopupOpen(nullptr,ImGuiPopupFlags_AnyPopupId|ImGuiPopupFlags_AnyPopupLevel));
 PadTap(0,32);CHECK(g_open&&!g_leave&&!ImGui::IsPopupOpen(nullptr,ImGuiPopupFlags_AnyPopupId|ImGuiPopupFlags_AnyPopupLevel));
 Navigate(0,2,field_ids["##brightness"]);
 Navigate(0,2,field_ids["##internal"]);const auto internal=g_draft.render_percent;
 PadTap(0,16);PadTap(0,8);CHECK(g_draft.render_percent>internal);
 PadTap(0,32);CHECK(g_open&&!g_leave); // B finishes slider editing before leaving its page.
 for(const char* field:{"##vsync","##cap","##fps","##msaa","##aniso","##hd_ui","##hd_textures","##ui_aspect","##fov","##weapon_fov","##show_hud","##reticle","##subtitles","##movie_scaling","##cutscene_borders","##forever_ragdolls"})
  Navigate(0,2,field_ids[field]);
 CHECK(ImGui::FindWindowByName("Graphics")->DC.ChildWindows[0]->Scroll.y>0);
 CHECK(!g_view_draft.forever_ragdolls);
 PadTap(0,16);PadTap(0,2);PadTap(0,16);CHECK(g_view_draft.forever_ragdolls);
 Navigate(0,2,button_ids["APPLY"]);
 Navigate(0,1,field_ids["##display"]);
 CHECK(field_bounds["##display"].y>=ImGui::FindWindowByName("Graphics")->DC.ChildWindows[0]->InnerRect.Min.y);
 Navigate(0,2,button_ids["APPLY"]);const auto saved=saves;PadTap(0,16);CHECK(saves==saved+1);
 PadTap(0,32);CHECK(!g_open&&g_leave);
 std::puts("PASS gamepad Graphics: initial focus, combo/slider cancel, scrolling, Apply and Back");
 // Controls can scroll to a PC binding without requiring a mouse, and B cancels capture safely.
 OpenControls(0);Navigate(0,2,button_ids["W"]);
 CHECK(ImGui::FindWindowByName("Controls")->DC.ChildWindows[0]->Scroll.y>0);
 const auto bindings=g_controls_draft.bindings;PadTap(0,16);CHECK(darkwatch::capture_active&&g_capture_action==16);
 PadTap(0,32);CHECK(g_open&&!g_leave&&!darkwatch::capture_active&&g_capture_action<0);
 CHECK(!std::memcmp(&bindings,&g_controls_draft.bindings,sizeof(bindings)));
 Navigate(0,1,button_ids["W"]);PadTap(0,16);CHECK(darkwatch::capture_active);
 darkwatch::capture_result='S';darkwatch::capture_active=false;PadFrames(0);CHECK(g_conflict_action==17);
 PadTap(0,32);CHECK(g_open&&!g_leave&&g_conflict_action<0&&g_capture_action<0);
 CHECK(!std::memcmp(&bindings,&g_controls_draft.bindings,sizeof(bindings)));
 PadFrames(0,16,2);CHECK(darkwatch::capture_active);
 PadFrames(0,16|32);PadFrames(0);CHECK(g_open&&!g_leave&&!darkwatch::capture_active&&g_capture_action<0);
 PadTap(0,16);CHECK(darkwatch::capture_active);PadFrames(0,32,2);CHECK(g_binding_focus>=0);
 route.options+=4;PadFrames(0);CHECK(g_open&&g_binding_focus<0&&g_capture_action<0);
 PadTap(0,32);CHECK(!g_open&&g_leave);
 std::puts("PASS gamepad Controls: binding-table scrolling and capture/conflict Back isolation");
 // The other controller must not move or activate Player 2's settings.
 OpenControls(1);CHECK(GImGui->NavId==field_ids["##sight mode"]);
 const auto focused=GImGui->NavId;PadTap(0,2);PadTap(0,16);CHECK(GImGui->NavId==focused&&g_open);
 Navigate(1,2,button_ids["CONTROLLER LAYOUT..."]);PadTap(1,16);CHECK(g_controller_layout);
 CHECK(GImGui->NavId==field_ids["##controller preset"]);
 PadTap(1,16);PadTap(1,2);PadTap(1,16);CHECK(g_original_draft.controller_preset==1&&route.controller_preset==0);
 Navigate(1,2,layout_rows[0].first);PadTap(1,16);
 CHECK(g_pad_capture_action==8&&input::pad_capture&&input::pad_owner==1);
 input::pad_capture_result=10;PadFrames(1);CHECK(g_pad_draft[8]==9&&g_pad_draft[9]==8&&!input::pad_capture&&g_controller_layout);
 Navigate(1,2,layout_rows[14].first);
 CHECK(ImGui::FindWindowByName("Controls")->DC.ChildWindows[0]->Scroll.y>0);
 PadTap(1,32);CHECK(g_open&&g_controller_layout==false&&!g_leave);
 Navigate(1,2,button_ids["APPLY"]);const auto pc_applies=darkwatch::controls_applies;PadTap(1,16);
 CHECK(route.controller_preset==1&&darkwatch::controls_applies==pc_applies+1&&input::maps[1][8]==9&&input::maps[0][8]==8);
 PadTap(1,32);CHECK(!g_open&&g_leave);
 std::puts("PASS gamepad P2 layout: owner isolation, preset selection, scrolling, Apply and Back");
 HidePage();route.route=darkwatch::GraphicsMenuRoute::Audio;route.options=0x544400;route.page=0x544500;route.audio_available=true;
 PadFrames(0,0,5);CHECK(g_audio&&GImGui->NavId==field_ids["##music"]);
 PadTap(0,16);PadTap(0,4);CHECK(g_audio_draft.music<100);PadTap(0,32);CHECK(g_open&&!g_leave);
 Navigate(0,2,field_ids["##effects"]);Navigate(0,2,field_ids["##speech"]);Navigate(0,2,field_ids["##sound output"]);
 PadTap(0,16);PadTap(0,2);PadTap(0,2);PadTap(0,16);CHECK(g_sound_output_draft==2&&!audio::surround);
 Navigate(0,2,button_ids["APPLY"]);PadTap(0,16);CHECK(audio::GetSoundOutput()==audio::SoundOutput::Surround71&&route.audio.music<100&&darkwatch::audio_applies==1);
 Navigate(0,1,field_ids["##sound output"]);PadTap(0,16);PadTap(0,1);PadTap(0,16);CHECK(g_sound_output_draft==1&&audio::GetSoundOutput()==audio::SoundOutput::Surround71);
 Navigate(0,2,button_ids["APPLY"]);PadTap(0,16);CHECK(audio::GetSoundOutput()==audio::SoundOutput::Surround51);
 PadTap(0,32);CHECK(!g_open&&g_leave);
 std::puts("PASS gamepad Audio: slider editing/cancel, output choice, Apply and Back");
 // The held selection which opened a page cannot also choose/quit on that page.
 HidePage();darkwatch::character_owner=0x442200;
 DarkwatchCharactersOpen(darkwatch::character_owner);PadFrames(0,16,5);
 CHECK(g_open&&g_characters&&!g_character_ready&&g_character_choice<0);
 PadFrames(0,0,5);CHECK(g_character_ready);
 CHECK(GImGui->NavId==button_ids["PREVIOUS"]);
 const auto initial=g_character_draft;PadTap(0,8);CHECK(GImGui->NavId==button_ids["NEXT"]);
 PadTap(0,16);CHECK(unsigned(g_character_draft)==(unsigned(initial)+1)%darkwatch::settings::kCharacterCount);
 PadTap(0,2);Navigate(0,4,button_ids["CONTINUE"]);PadTap(0,16);CHECK(!g_open&&darkwatch::single_player_continues==1);
 HidePage();darkwatch::character_owner=0x442200;DarkwatchDesktopQuitOpen(darkwatch::character_owner);
 PadFrames(0,16,5);CHECK(g_open&&g_quit&&!g_quit_ready&&!quit_confirmations);
 PadFrames(0,0,5);CHECK(g_quit_ready&&GImGui->NavId==button_ids["CANCEL"]);
 PadTap(0,32);CHECK(!g_open&&!quit_confirmations);
 DarkwatchDesktopQuitOpen(darkwatch::character_owner);PadFrames(0,0,5);
 PadTap(0,8);CHECK(GImGui->NavId==button_ids["QUIT"]);PadTap(0,16);CHECK(quit_confirmations==1);
 std::puts("PASS gamepad characters/quit: release gating, carousel, native Continue, safe Cancel and Quit");
 ImGui::DestroyContext();
}
'''


WEAPON_CONTROLS_UI = r'''
int main(){
 ImGui::CreateContext();auto& io=ImGui::GetIO();io.IniFilename=nullptr;
 io.ConfigFlags|=ImGuiConfigFlags_NavEnableKeyboard|ImGuiConfigFlags_NavEnableGamepad;
 ImFontConfig font;font.SizePixels=22;g_body=io.Fonts->AddFontDefault(&font);g_title=g_body;
 unsigned char* pixels;int w,h;io.Fonts->GetTexDataAsRGBA32(&pixels,&w,&h);
 g_modes={{1280,720},{1920,1080},{2560,1440}};
 for(unsigned port:{0u,1u})for(auto family:{input::ControllerFamily::Xbox,input::ControllerFamily::PlayStation,input::ControllerFamily::Switch}){
  darkwatch::controls=darkwatch::ControlsDefaults();darkwatch::controls.mouse_millidegrees=123;
  input::maps[0]=input::maps[1]=input::DefaultPadBindings();
  input::connected_family=input::player_two_family=family;input::device={1,true,family};
  OpenControls(port);CHECK(!g_controls_draft.carry_all_weapons);
  g_controls_draft.weapon_buttons[port]={6,7};
  ClickNamed("CONTROLLER LAYOUT...",true);Frame();
  for(unsigned row:{18u,19u}){ClickLayoutRow(row);CHECK(g_pad_capture_action<0&&!input::pad_capture);}
  auto disabled_unbind=repeated_buttons["UNBIND"][1];Click(disabled_unbind.x,disabled_unbind.y);Frame();
  CHECK(g_controls_draft.weapon_buttons[port][0]==6&&g_controls_draft.weapon_buttons[port][1]==7);
  ClickNamed("BACK");Frame();g_controls_draft.weapon_buttons[port]={-1,-1};
  SelectQuality("##carry all weapons",1,"On");CHECK(g_controls_draft.carry_all_weapons&&!darkwatch::controls.carry_all_weapons);
  for(int preset:{-1,0,1,2,3,4}){
   g_original_draft.controller_preset=preset;
   CHECK(!std::strcmp(ActionName(20),"NEXT WEAPON")&&!std::strcmp(ActionName(21),"PREVIOUS WEAPON"));
   CHECK(!std::strcmp(ActionDescription(21),"Equip the previous carried weapon."));
  }
  g_original_draft.controller_preset=0;
  ClickNamed("CONTROLLER LAYOUT...",true);Frame();CHECK(layout_rows.size()==24);
  const auto normal=g_pad_draft;
  ClickLayoutRow(18);CHECK(g_pad_capture_action==20&&input::pad_owner==int(port));
  for(unsigned reserved:{5u,6u}){
   input::pad_capture_result=reserved;Frame();Frame();
   CHECK(input::pad_capture&&g_pad_capture_action==20&&g_controls_draft.weapon_buttons[port][0]==-1);
  }
  input::pad_capture_result=7;Frame();Frame();CHECK(g_controls_draft.weapon_buttons[port][0]==6&&g_pad_draft==normal);
  ClickLayoutRow(19);input::pad_capture_result=7;Frame();Frame();
  CHECK(g_controls_draft.weapon_buttons[port][0]==-1&&g_controls_draft.weapon_buttons[port][1]==6);
  ClickLayoutRow(18);input::pad_capture_result=9;Frame();Frame();
  CHECK(g_controls_draft.weapon_buttons[port][0]==8&&g_pad_draft==normal);
  ClickLayoutRow(19);ClickNamed("CANCEL");Frame();CHECK(g_controls_draft.weapon_buttons[port][1]==6&&!input::pad_capture);
  // Unbind is an actual separate, reachable button beside the selected action.
  Frame();auto r=layout_rows[18].second;auto* child=ImGui::FindWindowByName("Controls")->DC.ChildWindows[0];
  ImGui::SetScrollY(child,child->Scroll.y+(r.y+r.w)/2-(child->InnerRect.Min.y+child->InnerRect.Max.y)/2);Frame();Frame();
  CHECK(repeated_buttons["UNBIND"].size()==6);auto point=repeated_buttons["UNBIND"][0];Click(point.x,point.y);Frame();
  CHECK(g_controls_draft.weapon_buttons[port][0]==-1&&g_controls_draft.weapon_buttons[port][1]==6);
  ClickLayoutRow(18);input::pad_capture_result=9;Frame();Frame();
  ClickNamed("BACK");Frame();
  // A separate player's later edit survives this open page's stale snapshot.
  darkwatch::controls.weapon_buttons[1-port]={10,11};
  darkwatch::controls.zoom_sensitivity_percent=77;
  if(port)g_controls_draft.mouse_millidegrees=999; // P2 cannot publish stale PC fields.
  const auto keyboard=darkwatch::controls.bindings;ClickNamed("APPLY");Poll();Frame();
  CHECK(darkwatch::controls.carry_all_weapons&&darkwatch::controls.weapon_buttons[port][0]==8&&darkwatch::controls.weapon_buttons[port][1]==6);
  CHECK(darkwatch::controls.weapon_buttons[1-port][0]==10&&darkwatch::controls.weapon_buttons[1-port][1]==11);
  CHECK(input::maps[port]==normal&&darkwatch::controls.mouse_millidegrees==123);
  CHECK(!std::memcmp(&keyboard,&darkwatch::controls.bindings,sizeof(keyboard)));
  if(port)CHECK(darkwatch::controls.zoom_sensitivity_percent==77);
  ClickNamed("CONTROLLER LAYOUT...",true);Frame();ClickNamed("RESET BUTTONS");Frame();
  CHECK(g_controls_draft.weapon_buttons[port][0]==-1&&g_controls_draft.weapon_buttons[port][1]==-1);
  CHECK(g_controls_draft.weapon_buttons[1-port][0]==10&&g_controls_draft.weapon_buttons[1-port][1]==11);
  ClickNamed("BACK");Frame();SelectQuality("##carry all weapons",0,"Off");ClickNamed("APPLY");
  CHECK(!darkwatch::controls.carry_all_weapons&&darkwatch::controls.weapon_buttons[port][0]==-1);
  CHECK(darkwatch::controls.weapon_buttons[1-port][0]==10);
 }
 // Keyboard rows use the new semantic action IDs, including directional wheel conflicts.
 darkwatch::controls=darkwatch::ControlsDefaults();OpenControls(0);
 for(const char* key:{"R Bracket","L Bracket"}){ClickNamed(key,true);CHECK(g_capture_action<0&&!darkwatch::capture_active);}
 CHECK(g_controls_draft.bindings[20].keys[0]==']'&&g_controls_draft.bindings[21].keys[0]=='[');
 SelectQuality("##carry all weapons",1,"On");
 ClickNamed("R Bracket",true);CHECK(g_capture_action==20);darkwatch::capture_result=input::kMouseWheelUp;darkwatch::capture_active=false;Frame();Frame();
 CHECK(g_controls_draft.bindings[20].keys[0]==input::kMouseWheelUp);
 ClickNamed("L Bracket",true);CHECK(g_capture_action==21);darkwatch::capture_result=input::kMouseWheelDown;darkwatch::capture_active=false;Frame();Frame();
 CHECK(g_controls_draft.bindings[21].keys[0]==input::kMouseWheelDown&&g_conflict_action<0);
 ClickNamed("J",true);darkwatch::capture_result=input::kMouseWheel;darkwatch::capture_active=false;Frame();Frame();CHECK(g_conflict_action>=20);
 ClickNamed("REPLACE");Frame();CHECK(g_controls_draft.bindings[1].keys[0]==input::kMouseWheel);
 CHECK(!g_controls_draft.bindings[20].keys[0]&&!g_controls_draft.bindings[21].keys[0]);
 // Assign a directional wheel over an existing legacy all-directions wheel binding.
 g_controls_draft.bindings[20].keys[0]=']';Frame();ClickNamed("R Bracket",true);
 darkwatch::capture_result=input::kMouseWheelUp;darkwatch::capture_active=false;Frame();Frame();CHECK(g_conflict_action==1);
 ClickNamed("REPLACE");Frame();CHECK(!g_controls_draft.bindings[1].keys[0]&&g_controls_draft.bindings[20].keys[0]==input::kMouseWheelUp);
 g_controls_draft.weapon_buttons[1]={12,13};SelectQuality("##carry all weapons",1,"On");ClickNamed("RESET DEFAULTS");
 CHECK(!g_controls_draft.carry_all_weapons&&g_controls_draft.bindings[20].keys[0]==']'&&g_controls_draft.bindings[21].keys[0]=='[');
 CHECK(g_controls_draft.weapon_buttons[1][0]==12&&g_controls_draft.weapon_buttons[1][1]==13);
 const auto previous_capture=g_capture_action;
 ClickNamed("R Bracket",true);CHECK(g_capture_action==previous_capture&&!darkwatch::capture_active&&g_controls_draft.bindings[20].keys[0]==']');
 // Controller navigation reaches the optional actions and cancels capture normally.
 darkwatch::controls=darkwatch::ControlsDefaults();OpenControls(1);io.AddMousePosEvent(-100,-100);PadFrames(1);
 Navigate(1,2,field_ids["##carry all weapons"]);PadTap(1,16);PadTap(1,2);PadTap(1,16);CHECK(g_controls_draft.carry_all_weapons);
 Navigate(1,1,button_ids["CONTROLLER LAYOUT..."]);PadTap(1,16);PadFrames(1);
 Navigate(1,2,layout_rows[18].first);PadTap(1,16);CHECK(g_pad_capture_action==20&&input::pad_capture);
 input::pad_capture_result=13;PadFrames(1);CHECK(g_controls_draft.weapon_buttons[1][0]==12);
 Navigate(1,2,layout_rows[19].first);PadTap(1,16);CHECK(g_pad_capture_action==21);
 input::pad_capture_result=input::kPadCaptureCancelled;PadFrames(1);CHECK(g_controller_layout&&g_pad_capture_action<0);
 std::puts("PASS new weapon Controls: shared default-off cheat, weapon actions alongside Walk, wheel conflict replacement, per-player optional controller bindings/Unbind/reserved buttons/reset/merge and gamepad navigation");
 ImGui::DestroyContext();
}
'''


COOP_UI = r'''
static void PlayerButton(const char* label,unsigned player){
 Frame();const auto* window=ImGui::FindWindowByName("Co-op");CHECK(window);
 const bool vertical=darkwatch::view::Snapshot().vertical_split;
 const float middle=vertical?window->Pos.x+window->Size.x/2:window->Pos.y+310*MenuScale();
 for(auto point:repeated_buttons[label])if(((vertical?point.x:point.y)>=middle)==bool(player)){Click(point.x,point.y);return;}
 CHECK(false);
}
static bool PlayerHighlight(const char* label,unsigned player){
 const auto* window=ImGui::FindWindowByName("Co-op");CHECK(window);
 const bool vertical=darkwatch::view::Snapshot().vertical_split;
 const float middle=vertical?window->Pos.x+window->Size.x/2:window->Pos.y+310*MenuScale();
 for(auto point:repeated_buttons[label])if(((vertical?point.x:point.y)>=middle)==bool(player)){
  const float width=std::strcmp(label,"READY")==0||std::strcmp(label,"CANCEL READY")==0?280.f:190.f;
  unsigned corners=0;
  for(const auto& vertex:window->DrawList->VtxBuffer)
   if(vertex.col==IM_COL32(115,5,8,255)&&std::abs(std::abs(vertex.pos.x-point.x)-width/2)<.1f&&
      std::abs(std::abs(vertex.pos.y-point.y)-18.f)<.1f)++corners;
  return corners>=4;
 }
 return false;
}
int main(){
 ImGui::CreateContext();auto& io=ImGui::GetIO();io.IniFilename=nullptr;
 io.ConfigFlags|=ImGuiConfigFlags_NavEnableKeyboard|ImGuiConfigFlags_NavEnableGamepad;
 ImFontConfig font;font.SizePixels=22;g_body=io.Fonts->AddFontDefault(&font);g_title=g_body;
 unsigned char* pixels;int w,h;io.Fonts->GetTexDataAsRGBA32(&pixels,&w,&h);
 record_combo_text=false;io.AddMousePosEvent(-100,-100);
 using Character=darkwatch::settings::Character;
 auto open=[](){
  darkwatch::coop_setup={0x744400,{Character::Jericho,Character::Cassidy},{false,false},{true,true},true};
  // The first native draw publishes the host page before another input poll.
  DarkwatchCoopSetupRefresh(memory);Frame();CHECK(DarkwatchGraphicsVisible()&&g_open&&g_coop);
  PadFrames(0,16,4);PadFrames(1,16,4);CHECK(g_open&&g_coop&&!darkwatch::coop_setup.ready[0]&&!darkwatch::coop_setup.ready[1]);
  PadFrames(0,0,4);PadFrames(1,0,4);CHECK(g_coop_ui_ready);
 };
 open();
 CHECK(ImGui::FindWindowByName("Co-op")&&darkwatch::preview::frame_characters==std::vector<Character>({Character::Jericho,Character::Cassidy}));
 CHECK(repeated_buttons["PREVIOUS"].size()==2&&repeated_buttons["NEXT"].size()==2&&repeated_buttons["READY"].size()==2);
 CHECK(PlayerHighlight("PREVIOUS",0)&&PlayerHighlight("PREVIOUS",1)&&!PlayerHighlight("READY",1));
 CHECK(std::find(rendered_text.begin(),rendered_text.end(),"ARROWS: MOVE   ENTER: SELECT   ESC: BACK")!=rendered_text.end());
 CHECK(std::find(rendered_text.begin(),rendered_text.end(),"D-PAD: MOVE")!=rendered_text.end());
 for(const char* label:{"INVERT LOOK","LOOK SENSITIVITY","VIBRATION","CONTROL CONFIGURATION"})
  CHECK(std::find(rendered_text.begin(),rendered_text.end(),label)==rendered_text.end());
 const auto changed=darkwatch::coop_changes;
 PlayerButton("NEXT",0);CHECK(darkwatch::coop_setup.characters[0]==Character::Jericho&&g_coop_requests[0].character==1&&!g_coop_requests[1].owner);
 Poll();Frame();CHECK(darkwatch::coop_setup.characters[0]==Character::Cassidy&&darkwatch::coop_setup.characters[1]==Character::Cassidy);
 PlayerButton("NEXT",1);Poll();Frame();CHECK(darkwatch::coop_setup.characters[1]==Character::SpectralCassidy);
 CHECK(darkwatch::preview::frame_characters==std::vector<Character>({Character::Cassidy,Character::SpectralCassidy}));
 // Directional focus and A activation match the red highlight on each panel.
 io.AddMousePosEvent(-100,-100);Frame();
 PadFrames(1,8,10);PadFrames(1);CHECK(darkwatch::coop_setup.characters[1]==Character::SpectralCassidy);
 CHECK(PlayerHighlight("NEXT",0)&&PlayerHighlight("NEXT",1)&&!PlayerHighlight("PREVIOUS",1));
 PadFrames(1,16,10);PadFrames(1);CHECK(darkwatch::coop_setup.characters[1]==Character::CivilianJericho&&darkwatch::coop_setup.characters[0]==Character::Cassidy);
 CHECK(darkwatch::coop_changes==changed+3); // Holding Select produces one rising edge.
 for(unsigned id=4;id<darkwatch::settings::kCharacterCount;++id){
  PadTap(1,16);CHECK(darkwatch::coop_setup.characters[1]==Character(id)&&darkwatch::coop_setup.characters[0]==Character::Cassidy);
  CHECK(darkwatch::preview::frame_characters==std::vector<Character>({Character::Cassidy,Character(id)}));
 }
 PadTap(1,16);CHECK(darkwatch::coop_setup.characters[1]==Character::Jericho);
 PadTap(0,4);CHECK(PlayerHighlight("PREVIOUS",0)&&PlayerHighlight("NEXT",1));
 PadTap(0,16);CHECK(darkwatch::coop_setup.characters[0]==Character::Jericho&&darkwatch::coop_setup.characters[1]==Character::Jericho);
 PadTap(1,2);CHECK(PlayerHighlight("READY",1)&&PlayerHighlight("PREVIOUS",0));
 PadTap(1,16);CHECK(darkwatch::coop_setup.ready[1]&&!darkwatch::coop_setup.ready[0]&&g_open);
 CHECK(PlayerHighlight("CANCEL READY",1));
 PadTap(1,8);CHECK(darkwatch::coop_setup.characters[1]==Character::Jericho); // Ready locks the choice.
 PadTap(1,32);CHECK(!darkwatch::coop_setup.ready[1]&&g_open&&darkwatch::coop_backs==1);
 PadTap(1,16);CHECK(darkwatch::coop_setup.ready[1]);
 PadTap(1,16);CHECK(!darkwatch::coop_setup.ready[1]&&g_open); // A also activates Cancel Ready.
 // The vertical stick uses the same per-player highlight without moving P1.
 input::Pad stick{};stick.connected=true;stick.ly=24000;DarkwatchGraphicsPad(1,stick);Frame();PadFrames(1);
 CHECK(PlayerHighlight("PREVIOUS",1)&&PlayerHighlight("PREVIOUS",0));
 stick.ly=-24000;DarkwatchGraphicsPad(1,stick);Frame();PadFrames(1);CHECK(PlayerHighlight("READY",1));
 PlayerButton("READY",0);Poll();Frame();CHECK(darkwatch::coop_setup.ready[0]&&!darkwatch::coop_setup.ready[1]);
 PlayerButton("CANCEL READY",0);Poll();Frame();CHECK(!darkwatch::coop_setup.ready[0]&&g_open);
 // Disconnecting a slot disables its mouse and pad choices, without affecting the other slot.
 darkwatch::coop_setup.connected[1]=false;Poll();Frame();
 CHECK(std::find(rendered_text.begin(),rendered_text.end(),"CONNECT CONTROLLER")!=rendered_text.end());
 const auto before_disconnect=darkwatch::coop_changes;
 PlayerButton("NEXT",1);PadTap(1,8);PadTap(1,16);CHECK(darkwatch::coop_changes==before_disconnect&&!darkwatch::coop_setup.ready[1]);
 darkwatch::coop_setup.connected[1]=true;Poll();Frame();
 // A native action failure remains on this page with a useful notice.
 darkwatch::coop_apply_ok=false;PlayerButton("NEXT",0);Poll();Frame();CHECK(std::strstr(g_notice,"Could not change co-op"));darkwatch::coop_apply_ok=true;
 // An asynchronous new page must not receive the old page's queued choice.
 PlayerButton("NEXT",0);darkwatch::coop_setup.owner+=4;Poll();Frame();CHECK(darkwatch::coop_setup.characters[0]==Character::Jericho);
 PadFrames(0);PadFrames(1);PlayerButton("READY",0);Poll();Frame();PadTap(1,2);
 PadFrames(1,16,8); // Both-Ready transitions while P2 still holds A.
 CHECK(darkwatch::coop_commits==1&&!darkwatch::coop_setup.owner&&!g_open);
 input::Pad held{};held.connected=true;held.analog[0]=255;DarkwatchGraphicsPad(1,held);CHECK(held.analog[0]==0);
 PadFrames(1);held.analog[0]=255;DarkwatchGraphicsPad(1,held);CHECK(held.analog[0]==255);PadFrames(1);
 // Back can leave before Ready without committing a campaign or character change.
 open();PadTap(1,2);PadTap(1,16);CHECK(darkwatch::coop_setup.ready[1]);
 PadTap(1,32);CHECK(!darkwatch::coop_setup.ready[1]&&g_open);
 PadTap(1,32);CHECK(!darkwatch::coop_setup.owner&&!g_open&&darkwatch::coop_commits==1);
 open();ClickNamed("BACK");Poll();Frame();CHECK(!darkwatch::coop_setup.owner&&!g_open&&darkwatch::coop_commits==1);
 // Keyboard focus remains P1's even when P2 navigates its own controller panel.
 open();auto key=[&](ImGuiKey value){io.AddKeyEvent(value,true);Frame();io.AddKeyEvent(value,false);Frame();Poll();Frame();};
 key(ImGuiKey_RightArrow);CHECK(PlayerHighlight("NEXT",0)&&PlayerHighlight("PREVIOUS",1));
 key(ImGuiKey_Enter);CHECK(darkwatch::coop_setup.characters[0]==Character::Cassidy&&!darkwatch::coop_setup.ready[0]);
 PadTap(1,8);CHECK(PlayerHighlight("NEXT",0)&&PlayerHighlight("NEXT",1));
 key(ImGuiKey_DownArrow);CHECK(PlayerHighlight("READY",0)&&PlayerHighlight("NEXT",1));
 key(ImGuiKey_Enter);CHECK(darkwatch::coop_setup.ready[0]&&!darkwatch::coop_setup.ready[1]);
 key(ImGuiKey_Escape);CHECK(!darkwatch::coop_setup.ready[0]&&g_open);
 key(ImGuiKey_Escape);CHECK(!g_open&&darkwatch::coop_commits==1);
 // Chapter transitions require each player's own release, including controls not
 // used to navigate this page. Releasing P1 cannot release P2's held input.
 auto neutral=[](const input::Pad& pad){
  CHECK(pad.connected&&!pad.buttons&&!pad.lx&&!pad.ly&&!pad.rx&&!pad.ry);
  for(auto value:pad.analog)CHECK(value==0);
 };
 for(unsigned kind=0;kind<7;++kind){
  darkwatch::coop_setup={0x755500+kind*4,{Character::Jericho,Character::Cassidy},{false,false},{true,true},true};
  PadFrames(0);PadFrames(1);darkwatch::coop_setup.owner=0;
  input::Pad held{};held.connected=true;
  switch(kind){case 0:held.analog[0]=255;break;case 1:held.analog[1]=255;break;
   case 2:held.buttons=8;break;case 3:held.analog[7]=180;break;case 4:held.lx=24000;break;
   case 5:held.rx=-24000;break;case 6:held.ry=24000;break;}
  for(unsigned repeat=0;repeat<3;++repeat)for(unsigned port:{0u,1u}){auto report=held;DarkwatchGraphicsPad(port,report);neutral(report);}
  input::Pad released{};released.connected=true;DarkwatchGraphicsPad(0,released);
  auto fresh=held;DarkwatchGraphicsPad(0,fresh);CHECK(!std::memcmp(&fresh,&held,sizeof(held)));
  auto second=held;DarkwatchGraphicsPad(1,second);neutral(second);
  released={};released.connected=true;DarkwatchGraphicsPad(1,released);
  fresh=held;DarkwatchGraphicsPad(1,fresh);CHECK(!std::memcmp(&fresh,&held,sizeof(held)));Frame();
 }
 std::puts("PASS co-op exit release: independent players, A/B/d-pad/trigger/left and right sticks, fresh input after neutral");
 std::puts("PASS real ImGui co-op: two previews, mouse and independent pad panels, held-input gating, Ready/unready, disconnect, failure, stale owner, commit and Back");
 ImGui::DestroyContext();
}
'''


PLAYER_VIEW_UI = r'''
static bool SameView(view::Settings a, view::Settings b) {
 return a.fov_percent==b.fov_percent && a.viewmodel_fov_percent==b.viewmodel_fov_percent &&
        a.reticle_percent==b.reticle_percent && a.show_hud==b.show_hud &&
        a.reticle_normal_color==b.reticle_normal_color && a.reticle_enemy_color==b.reticle_enemy_color &&
        a.reticle_friendly_color==b.reticle_friendly_color && a.camera_mode==b.camera_mode;
}
static void HiddenViewPage() {
 route={};Poll();Poll();Frame();Frame();CHECK(!g_open&&!g_confirm);
}
static void OpenViewPage(unsigned player, bool paused=true) {
 HiddenViewPage();
 route.route=paused?GraphicsMenuRoute::Controls:GraphicsMenuRoute::Visual;
 route.options=0x453300;route.page=0x453400;route.paused=paused;route.input_port=player;
 if(paused){darkwatch::native_pause_owner=route.options;darkwatch::native_pause_entry=1;}
 Poll();Poll();Frame();Frame();
 CHECK(g_open&&g_view_player==(paused?player:0));
 CHECK(!paused||g_page_graphics);
}
static void SeedPlayerViews() {
 view::Apply({125,85,false,true,110,false,true},0);
 view::Apply({170,135,false,true,140,false,true},1);
}
int main(){
 ImGui::CreateContext();auto& io=ImGui::GetIO();io.IniFilename=nullptr;
 io.ConfigFlags|=ImGuiConfigFlags_NavEnableKeyboard|ImGuiConfigFlags_NavEnableGamepad;
 ImFontConfig font;font.SizePixels=22;g_body=io.Fonts->AddFontDefault(&font);g_title=g_body;
 unsigned char* pixels;int w,h;io.Fonts->GetTexDataAsRGBA32(&pixels,&w,&h);
 g_modes={{1280,720},{1920,1080},{2560,1440}};
 SeedPlayerViews();
 for(unsigned player:{0u,1u}) {
  const auto before=view::Snapshot(player),other=view::Snapshot(1-player);
  OpenViewPage(player);CHECK(SameView(g_view_draft,before));
  const auto old_saves=saves,old_displays=displays;
  CHECK(!field_ids.contains("##camera_mode"));
  ClickField("##fov",player?.2f:.9f);
  ClickField("##weapon_fov",player?.15f:.85f);
  CHECK(slider_ranges["##reticle"].first==0&&slider_ranges["##reticle"].second==200);
  ClickField("##reticle",.001f);CHECK(g_view_draft.reticle_percent==0);
  CHECK(!SameView(g_view_draft,before));
  CHECK(SameView(view::Snapshot(player),before)&&SameView(view::Snapshot(1-player),other));
  SelectFps(player==0);ClickField("##brightness",player?.8f:.2f);
  const auto edited=g_view_draft;const auto brightness=g_draft.brightness_percent;
  ClickNamed("APPLY");
  CHECK(!g_confirm&&saves==old_saves+1&&displays==old_displays);
  CHECK(SameView(view::Snapshot(player),edited)&&SameView(view::Snapshot(1-player),other));
  CHECK(view::Snapshot(0).show_fps==(player==0)&&view::Snapshot(1).show_fps==(player==0));
  CHECK(actual.brightness_percent==brightness);
  // Reset edits only this draft; Back discards it without resetting either player.
  ClickNamed("RESET VIEW DEFAULTS",true);
  CHECK(g_view_draft.camera_mode==view::CameraMode::FirstPerson);
  CHECK(g_view_draft.fov_percent==100&&g_view_draft.viewmodel_fov_percent==100&&g_view_draft.reticle_percent==100);
  CHECK(SameView(view::Snapshot(player),edited)&&SameView(view::Snapshot(1-player),other));
  ClickNamed("BACK");CHECK(!g_open&&g_leave&&saves==old_saves+1);
  OpenViewPage(player);CHECK(SameView(g_view_draft,edited));
  ClickNamed("RESET VIEW DEFAULTS",true);ClickNamed("APPLY");
  CHECK(view::Snapshot(player).fov_percent==100&&view::Snapshot(player).viewmodel_fov_percent==100&&view::Snapshot(player).reticle_percent==100);
  CHECK(view::Snapshot(player).camera_mode==view::CameraMode::FirstPerson);
  CHECK(SameView(view::Snapshot(1-player),other));
 }
 // A reused page pointer with a different pause owner must discard an unapplied draft.
 HiddenViewPage();SeedPlayerViews();OpenViewPage(1);
 ClickField("##fov",.1f);const auto p1=view::Snapshot(1),p0=view::Snapshot(0);
 route.input_port=0;Poll();Frame();Frame();
 CHECK(g_view_player==0&&SameView(g_view_draft,p0)&&SameView(view::Snapshot(1),p1));
 route.input_port=1;Poll();Frame();Frame();CHECK(g_view_player==1&&SameView(g_view_draft,p1));
 // Display confirmation restores the player that owned Apply, even if the next
 // frame belongs to the other player. Other-player view settings are not rolled back.
 for(unsigned exit=0;exit<4;++exit) {
  OpenViewPage(1);const auto retained=view::Snapshot(1);const auto display=actual;
  g_view_draft.camera_mode=view::CameraMode::Shoulder;
  ClickField("##fov",.15f);ClickField("##weapon_fov",.15f);ClickField("##reticle",.15f);
  g_view_draft.show_hud=!retained.show_hud;g_view_draft.reticle_normal_color=0x123456;
  g_view_draft.reticle_enemy_color=0x654321;g_view_draft.reticle_friendly_color=0xFF00FF;
  g_draft.display_mode=actual.display_mode==app::DisplayMode::Windowed?app::DisplayMode::Fullscreen:app::DisplayMode::Windowed;
  const auto old_saves=saves,old_displays=displays;ClickNamed("APPLY");
  CHECK(g_confirm&&!SameView(view::Snapshot(1),retained)&&saves==old_saves);
  Frame();
  auto independent=view::Snapshot(0);independent.fov_percent=155+exit;independent.reticle_friendly_color=exit;view::Apply(independent,0);
  if(exit==0)ClickNamed("REVERT");
  else if(exit==1)Frame(16);
  else if(exit==2)HiddenViewPage();
  else {route.input_port=0;Poll();Frame();Frame();}
  CHECK(!g_confirm&&saves==old_saves&&displays==old_displays+2);
  CHECK(actual.display_mode==display.display_mode&&SameView(view::Snapshot(1),retained));
  CHECK(SameView(view::Snapshot(0),independent));
  if(exit==3)CHECK(g_view_player==0&&SameView(g_view_draft,independent));
 }
 // Keep commits only P2's view triple alongside the genuinely shared display.
 OpenViewPage(1);const auto kept_other=view::Snapshot(0);const auto old_saves=saves;
 ClickField("##fov",.7f);ClickField("##weapon_fov",.6f);ClickField("##reticle",.4f);
 g_view_draft.show_hud=false;g_view_draft.reticle_normal_color=0;
 g_view_draft.camera_mode=view::CameraMode::Centered;
 const auto kept=g_view_draft;
 g_draft.display_mode=actual.display_mode==app::DisplayMode::Windowed?app::DisplayMode::Fullscreen:app::DisplayMode::Windowed;
 ClickNamed("APPLY");CHECK(g_confirm&&saves==old_saves);Frame();ClickNamed("KEEP");
 CHECK(!g_confirm&&saves==old_saves+1&&SameView(view::Snapshot(1),kept)&&SameView(view::Snapshot(0),kept_other));
 // A disk failure still leaves only the requested player's runtime view changed.
 save_ok=false;OpenViewPage(1);ClickField("##fov",.4f);const auto unsaved=g_view_draft;ClickNamed("APPLY");
 CHECK(std::strstr(g_notice,"Could not save")&&SameView(view::Snapshot(1),unsaved)&&SameView(view::Snapshot(0),kept_other));
 save_ok=true;ClickNamed("BACK");
 // Frontend/solo use P1 even if a stale input-port field says otherwise.
 OpenViewPage(1,false);CHECK(g_view_player==0&&SameView(g_view_draft,view::Snapshot(0)));
 const auto final_two=view::Snapshot(1);ClickField("##fov",.5f);ClickNamed("APPLY");
 CHECK(SameView(view::Snapshot(1),final_two));
 std::puts("PASS actual ImGui per-player view sliders: asymmetric P1/P2 draft/apply/reset/cancel, shared flags/display, reused owner, Keep/Revert/timeout/hidden rollback, save failure and frontend default");
 ImGui::DestroyContext();
}
'''


SIGHT_CONTROLS_UI = r'''
int main(){
 ImGui::CreateContext();auto& io=ImGui::GetIO();io.IniFilename=nullptr;
 io.ConfigFlags|=ImGuiConfigFlags_NavEnableKeyboard|ImGuiConfigFlags_NavEnableGamepad;
 ImFontConfig font;font.SizePixels=22;g_body=io.Fonts->AddFontDefault(&font);g_title=g_body;
 unsigned char* pixels;int w,h;io.Fonts->GetTexDataAsRGBA32(&pixels,&w,&h);
 for(unsigned port:{0u,1u}){
  darkwatch::controls=darkwatch::ControlsDefaults();darkwatch::controls.sight_toggle={false,false};
  OpenControls(port);const auto bindings=darkwatch::controls.bindings;
  SelectQuality("##sight mode",1,"Toggle");
  CHECK(g_controls_draft.sight_toggle[port]&&!darkwatch::controls.sight_toggle[port]);
  // A later edit by the other owner must survive this page's stale draft.
  darkwatch::controls.sight_toggle[1-port]=true;darkwatch::controls.mouse_millidegrees=123;
  if(port)g_controls_draft.mouse_millidegrees=999;
  const auto before=saves;ClickNamed("APPLY");Poll();Frame();
  CHECK(saves==before+1&&darkwatch::controls.sight_toggle[port]&&darkwatch::controls.sight_toggle[1-port]);
  CHECK(!std::memcmp(&bindings,&darkwatch::controls.bindings,sizeof(bindings)));
  if(port)CHECK(darkwatch::controls.mouse_millidegrees==123);
  SelectQuality("##sight mode",0,"Hold");ClickNamed("BACK");OpenControls(port);
  CHECK(g_controls_draft.sight_toggle[port]);
  SelectQuality("##sight mode",0,"Hold");ClickNamed("APPLY");Poll();Frame();
  CHECK(!darkwatch::controls.sight_toggle[port]&&darkwatch::controls.sight_toggle[1-port]);
  ClickNamed("BACK");OpenControls(port);CHECK(!g_controls_draft.sight_toggle[port]);
 }
 // PC defaults reset P1's mode but retain P2's independent choice.
 const bool native=darkwatch::ControlsDefaults().sight_toggle[0];
 darkwatch::controls.sight_toggle={!native,!native};OpenControls(0);
 ClickNamed("RESET DEFAULTS");CHECK(g_controls_draft.sight_toggle[0]==native&&g_controls_draft.sight_toggle[1]==!native);
 CHECK(darkwatch::controls.sight_toggle[0]==!native);ClickNamed("APPLY");Poll();Frame();
 CHECK(darkwatch::controls.sight_toggle[0]==native&&darkwatch::controls.sight_toggle[1]==!native);
 // Both players can select the mode using only their controller.
 record_combo_text=false;
 for(unsigned port:{0u,1u}){
  darkwatch::controls.sight_toggle={false,false};OpenControls(port);io.AddMousePosEvent(-100,-100);PadFrames(port);
  Navigate(port,2,field_ids["##sight mode"]);PadTap(port,16);PadTap(port,2);PadTap(port,16);
  CHECK(g_controls_draft.sight_toggle[port]&&!darkwatch::controls.sight_toggle[port]);
  Navigate(port,2,button_ids["APPLY"]);PadTap(port,16);PadFrames(port);
  CHECK(darkwatch::controls.sight_toggle[port]&&!darkwatch::controls.sight_toggle[1-port]);
 }
 std::puts("PASS Sight Mode UI: both owners Hold/Toggle, draft/Apply/Back/reopen, concurrent other-player preservation, default reset, unchanged bindings and controller navigation");
 ImGui::DestroyContext();
}
'''


WALK_CONTROLS_UI = r'''
int main(){
 ImGui::CreateContext();auto& io=ImGui::GetIO();io.IniFilename=nullptr;
 io.ConfigFlags|=ImGuiConfigFlags_NavEnableKeyboard|ImGuiConfigFlags_NavEnableGamepad;
 ImFontConfig font;font.SizePixels=22;g_body=io.Fonts->AddFontDefault(&font);g_title=g_body;
 unsigned char* pixels;int w,h;io.Fonts->GetTexDataAsRGBA32(&pixels,&w,&h);
 for(unsigned port:{0u,1u}){
  darkwatch::controls=darkwatch::ControlsDefaults();input::maps[0]=input::maps[1]=input::DefaultPadBindings();
  CHECK(!darkwatch::controls.walk_toggle[0]&&!darkwatch::controls.walk_toggle[1]);
  OpenControls(port);CHECK(!g_controls_draft.carry_all_weapons&&!g_controls_draft.keep_starting_revolver);
  SelectQuality("##keep starting revolver",1,"On");CHECK(g_controls_draft.keep_starting_revolver&&!darkwatch::controls.keep_starting_revolver);
  CHECK(!field_ids.contains("##ground pound anytime"));
  SelectQuality("##walk mode",1,"Toggle");CHECK(g_controls_draft.walk_toggle[port]&&!darkwatch::controls.walk_toggle[port]);
  if(!port){
   // Walking can be rebound independently while Carry All is off.
   ClickNamed("Caps Lock",true);CHECK(g_capture_action==22&&darkwatch::capture_active);
   darkwatch::capture_result='H';darkwatch::capture_active=false;Frame();Frame();
   CHECK(g_controls_draft.bindings[22].keys[0]=='H'&&!g_controls_draft.carry_all_weapons);
  }
  ClickNamed("CONTROLLER LAYOUT...",true);Frame();CHECK(layout_rows.size()==24);
  const auto normal=g_pad_draft;ClickLayoutRow(20);CHECK(g_pad_capture_action==22&&input::pad_owner==int(port));
  for(unsigned reserved:{5u,6u}){input::pad_capture_result=reserved;Frame();Frame();CHECK(input::pad_capture&&g_pad_capture_action==22&&g_controls_draft.walk_buttons[port]==-1);}
  // A physical button can have only one gameplay override, including dormant weapon overrides.
  g_controls_draft.weapon_buttons[port]={6,7};input::pad_capture_result=7;Frame();Frame();
  CHECK(g_controls_draft.walk_buttons[port]==6&&g_controls_draft.weapon_buttons[port][0]==-1&&g_controls_draft.weapon_buttons[port][1]==7&&g_pad_draft==normal);
  CHECK(darkwatch::controls.walk_buttons[port]==-1);
  Frame();CHECK(repeated_buttons["UNBIND"].size()==6);auto unbind=repeated_buttons["UNBIND"][2];Click(unbind.x,unbind.y);Frame();
  CHECK(g_controls_draft.walk_buttons[port]==-1&&g_controls_draft.weapon_buttons[port][1]==7);
  ClickLayoutRow(20);input::pad_capture_result=9;Frame();Frame();
  ClickNamed("BACK");Frame();SelectQuality("##carry all weapons",1,"On");
  ClickNamed("CONTROLLER LAYOUT...",true);Frame();ClickLayoutRow(18);input::pad_capture_result=9;Frame();Frame();
  CHECK(g_controls_draft.walk_buttons[port]==-1&&g_controls_draft.weapon_buttons[port][0]==8);
  ClickLayoutRow(20);input::pad_capture_result=13;Frame();Frame();
  ClickNamed("BACK");Frame();SelectQuality("##carry all weapons",0,"Off");
  // Applying P2 must publish its walking changes, while preserving P1's later edits and PC bindings.
  darkwatch::controls.walk_toggle[1-port]=true;darkwatch::controls.walk_buttons[1-port]=11;
  darkwatch::controls.mouse_millidegrees=123;const auto keyboard=darkwatch::controls.bindings;
  if(port)g_controls_draft.mouse_millidegrees=999;
  const auto saved=saves;ClickNamed("APPLY");Poll();Frame();
  CHECK(saves==saved+1&&darkwatch::controls.walk_toggle[port]&&darkwatch::controls.walk_buttons[port]==12&&darkwatch::controls.keep_starting_revolver);
  CHECK(darkwatch::controls.walk_toggle[1-port]&&darkwatch::controls.walk_buttons[1-port]==11&&!darkwatch::controls.carry_all_weapons);
  if(port)CHECK(darkwatch::controls.mouse_millidegrees==123&&!std::memcmp(&keyboard,&darkwatch::controls.bindings,sizeof(keyboard)));
  else CHECK(darkwatch::controls.bindings[22].keys[0]=='H');
  // Back discards mode edits; controller reset unbinds only this player's walk button.
  SelectQuality("##walk mode",0,"Hold to Walk");SelectQuality("##keep starting revolver",0,"Off");ClickNamed("BACK");OpenControls(port);
  CHECK(g_controls_draft.walk_toggle[port]&&g_controls_draft.walk_buttons[port]==12&&g_controls_draft.keep_starting_revolver);
  ClickNamed("CONTROLLER LAYOUT...",true);Frame();ClickNamed("RESET BUTTONS");
  CHECK(g_controls_draft.walk_buttons[port]==-1&&g_controls_draft.walk_buttons[1-port]==11);
  ClickNamed("BACK");Frame();ClickNamed("APPLY");CHECK(darkwatch::controls.walk_buttons[port]==-1&&darkwatch::controls.walk_buttons[1-port]==11);
 }
 // Full PC defaults keep Player Two's independent walking settings.
 OpenControls(0);ClickNamed("RESET DEFAULTS");CHECK(!g_controls_draft.walk_toggle[0]&&g_controls_draft.walk_buttons[0]==-1&&g_controls_draft.bindings[22].keys[0]==VK_CAPITAL&&!g_controls_draft.keep_starting_revolver);
 CHECK(g_controls_draft.walk_toggle[1]&&g_controls_draft.walk_buttons[1]==-1);
 // Controller-only navigation reaches Walk with Carry All off and cancels a capture without leaving.
 darkwatch::controls=darkwatch::ControlsDefaults();record_combo_text=false;OpenControls(1);io.AddMousePosEvent(-100,-100);PadFrames(1);
 Navigate(1,2,field_ids["##walk mode"]);PadTap(1,16);PadTap(1,2);PadTap(1,16);CHECK(g_controls_draft.walk_toggle[1]);
 Navigate(1,2,button_ids["CONTROLLER LAYOUT..."]);PadTap(1,16);PadFrames(1);
 Navigate(1,2,layout_rows[20].first);PadTap(1,16);CHECK(g_pad_capture_action==22&&input::pad_capture&&!g_controls_draft.carry_all_weapons);
 input::pad_capture_result=input::kPadCaptureCancelled;PadFrames(1);CHECK(g_controller_layout&&g_pad_capture_action<0&&g_controls_draft.walk_buttons[1]==-1);
 std::puts("PASS Walk UI: hold/toggle, Carry-All-independent keyboard/controller capture, reserved buttons, override conflicts, unbind/reset/cancel, both-player Apply isolation and actual gamepad navigation");
 ImGui::DestroyContext();
}
'''


SHOULDER_CONTROLS_UI = r'''
int main(){
 ImGui::CreateContext();auto& io=ImGui::GetIO();io.IniFilename=nullptr;
 io.ConfigFlags|=ImGuiConfigFlags_NavEnableKeyboard|ImGuiConfigFlags_NavEnableGamepad;
 ImFontConfig font;font.SizePixels=22;g_body=io.Fonts->AddFontDefault(&font);g_title=g_body;
 unsigned char* pixels;int w,h;io.Fonts->GetTexDataAsRGBA32(&pixels,&w,&h);
 for(unsigned port:{0u,1u}){
  darkwatch::controls=darkwatch::ControlsDefaults();input::maps[0]=input::maps[1]=input::DefaultPadBindings();
  OpenControls(port);CHECK(!g_controls_draft.carry_all_weapons&&g_controls_draft.shoulder_buttons[port]==-1);
  if(!port){
   ClickNamed("V",true);CHECK(g_capture_action==23&&darkwatch::capture_active);
   darkwatch::capture_result=VK_XBUTTON2;darkwatch::capture_active=false;Frame();Frame();
   CHECK(g_controls_draft.bindings[23].keys[0]==VK_XBUTTON2&&!g_controls_draft.carry_all_weapons);
  }
  ClickNamed("CONTROLLER LAYOUT...",true);Frame();CHECK(layout_rows.size()==24);
  const auto normal=g_pad_draft;ClickLayoutRow(21);CHECK(g_pad_capture_action==23&&input::pad_owner==int(port));
  for(unsigned reserved:{5u,6u}){input::pad_capture_result=reserved;Frame();Frame();CHECK(input::pad_capture&&g_controls_draft.shoulder_buttons[port]==-1);}
  // Shoulder, Walk and weapon overrides compete for one physical button even with Carry All off.
  g_controls_draft.walk_buttons[port]=6;input::pad_capture_result=7;Frame();Frame();
  CHECK(g_controls_draft.shoulder_buttons[port]==6&&g_controls_draft.walk_buttons[port]==-1&&g_pad_draft==normal);
  ClickLayoutRow(20);input::pad_capture_result=7;Frame();Frame();
  CHECK(g_controls_draft.walk_buttons[port]==6&&g_controls_draft.shoulder_buttons[port]==-1);
  g_controls_draft.weapon_buttons[port]={7,8};ClickLayoutRow(21);input::pad_capture_result=8;Frame();Frame();
  CHECK(g_controls_draft.shoulder_buttons[port]==7&&g_controls_draft.weapon_buttons[port][0]==-1&&g_controls_draft.weapon_buttons[port][1]==8);
  Frame();CHECK(repeated_buttons["UNBIND"].size()==6);auto unbind=repeated_buttons["UNBIND"][3];Click(unbind.x,unbind.y);Frame();
  CHECK(g_controls_draft.shoulder_buttons[port]==-1&&g_controls_draft.walk_buttons[port]==6);
  ClickLayoutRow(21);input::pad_capture_result=13;Frame();Frame();ClickNamed("BACK");Frame();
  darkwatch::controls.shoulder_buttons[1-port]=11;const auto keyboard=darkwatch::controls.bindings;
  const auto saved=saves;ClickNamed("APPLY");Poll();Frame();
  CHECK(saves==saved+1&&darkwatch::controls.shoulder_buttons[port]==12&&darkwatch::controls.shoulder_buttons[1-port]==11);
  CHECK(!darkwatch::controls.carry_all_weapons);
  if(port)CHECK(!std::memcmp(&keyboard,&darkwatch::controls.bindings,sizeof(keyboard)));
  else CHECK(darkwatch::controls.bindings[23].keys[0]==VK_XBUTTON2);
  // Cancel and reset retain the other player's setting.
  ClickNamed("CONTROLLER LAYOUT...",true);Frame();ClickNamed("RESET BUTTONS");
  CHECK(g_controls_draft.shoulder_buttons[port]==-1&&g_controls_draft.shoulder_buttons[1-port]==11);
  ClickNamed("BACK");Frame();ClickNamed("BACK");OpenControls(port);
  CHECK(g_controls_draft.shoulder_buttons[port]==12);
  ClickNamed("CONTROLLER LAYOUT...",true);Frame();ClickNamed("RESET BUTTONS");ClickNamed("BACK");Frame();ClickNamed("APPLY");
  CHECK(darkwatch::controls.shoulder_buttons[port]==-1&&darkwatch::controls.shoulder_buttons[1-port]==11);
 }
 darkwatch::controls.shoulder_buttons={6,7};OpenControls(0);ClickNamed("RESET DEFAULTS");
 CHECK(g_controls_draft.shoulder_buttons[0]==-1&&g_controls_draft.shoulder_buttons[1]==7&&g_controls_draft.bindings[23].keys[0]=='V');
 // Either controller can reach and capture its own shoulder action without mouse input.
 record_combo_text=false;
 for(unsigned port:{0u,1u}){
  darkwatch::controls=darkwatch::ControlsDefaults();OpenControls(port);io.AddMousePosEvent(-100,-100);PadFrames(port);
  Navigate(port,2,button_ids["CONTROLLER LAYOUT..."]);PadTap(port,16);PadFrames(port);
  Navigate(port,2,layout_rows[21].first);PadTap(port,16);CHECK(g_pad_capture_action==23&&input::pad_owner==int(port));
  input::pad_capture_result=input::kPadCaptureCancelled;PadFrames(port);CHECK(g_controller_layout&&g_pad_capture_action<0);
  PadTap(port,16);CHECK(g_pad_capture_action==23);input::pad_capture_result=12;PadFrames(port);
  CHECK(g_controls_draft.shoulder_buttons[port]==11&&g_controls_draft.shoulder_buttons[1-port]==-1);
 }
 std::puts("PASS Shoulder UI: keyboard/mouse and both controllers, Carry-All-independent capture, reserved buttons, conflicting overrides, unbind/reset/cancel and per-player Apply ownership");
 ImGui::DestroyContext();
}
'''


HUD_COLOR_UI = r'''
static bool SamePresentation(view::Settings a,view::Settings b){
 return a.show_hud==b.show_hud&&a.reticle_normal_color==b.reticle_normal_color&&a.reticle_enemy_color==b.reticle_enemy_color&&a.reticle_friendly_color==b.reticle_friendly_color;
}
static uint32_t TargetColor(view::Settings s,unsigned target){return target==0?s.reticle_normal_color:target==1?s.reticle_enemy_color:s.reticle_friendly_color;}
int main(){
 ImGui::CreateContext();auto& io=ImGui::GetIO();io.IniFilename=nullptr;
 io.ConfigFlags|=ImGuiConfigFlags_NavEnableKeyboard|ImGuiConfigFlags_NavEnableGamepad;
 ImFontConfig font;font.SizePixels=22;g_body=io.Fonts->AddFontDefault(&font);g_title=g_body;
 unsigned char* pixels;int w,h;io.Fonts->GetTexDataAsRGBA32(&pixels,&w,&h);
 g_modes={{1280,720},{1920,1080},{2560,1440}};view::Apply({},0);view::Apply({},1);
 const char* targets[]{"Normal","Enemy","Friendly"};const char* channels[]{"##reticle red","##reticle green","##reticle blue"};
 for(unsigned player:{0u,1u}){
  const auto before=view::Snapshot(player),other=view::Snapshot(1-player);OpenViewPage(player);
  CHECK(g_view_draft.show_hud&&TargetColor(g_view_draft,0)==0x1000000);
  SelectQuality("##show_hud",0,"Off");CHECK(!g_view_draft.show_hud&&view::Snapshot(player).show_hud);
  for(unsigned target=0;target<3;++target){
   SelectQuality("##reticle target",target,targets[target]);CHECK(TargetColor(g_view_draft,target)==0x1000000);
   for(auto channel:channels){CHECK(slider_disabled[channel]);CHECK(slider_ranges[channel]==std::make_pair(0,255));}
   ClickField(channels[0],.2f);CHECK(TargetColor(g_view_draft,target)==0x1000000);
   SelectQuality("##reticle color mode",1,"Custom");
   CHECK(TargetColor(g_view_draft,target)==(target==0?0xFFFFFFu:target==1?0xD0100Bu:0x00CE00u));
   for(unsigned channel=0;channel<3;++channel){CHECK(!slider_disabled[channels[channel]]);ClickField(channels[channel],.2f+.1f*target+.15f*channel);}
   const auto rgb=TargetColor(g_view_draft,target);CHECK(rgb<=0xFFFFFFu&&rgb!=0&&rgb!=0xFFFFFFu);
   for(unsigned previous=0;previous<target;++previous)CHECK(TargetColor(g_view_draft,previous)!=rgb);
  }
  CHECK(SamePresentation(view::Snapshot(player),before)&&SamePresentation(view::Snapshot(1-player),other));
  const auto edited=g_view_draft;const auto saved=saves;ClickNamed("APPLY");CHECK(saves==saved+1&&!g_confirm);
  CHECK(SamePresentation(view::Snapshot(player),edited)&&SamePresentation(view::Snapshot(1-player),other));
  SelectQuality("##reticle target",1,"Enemy");SelectQuality("##reticle color mode",0,"Original");
  CHECK(g_view_draft.reticle_enemy_color==0x1000000&&g_view_draft.reticle_normal_color==edited.reticle_normal_color&&g_view_draft.reticle_friendly_color==edited.reticle_friendly_color);
  ClickNamed("RESET RETICLE COLORS",true);CHECK(TargetColor(g_view_draft,0)==0x1000000&&TargetColor(g_view_draft,1)==0x1000000&&TargetColor(g_view_draft,2)==0x1000000&&!g_view_draft.show_hud);
  ClickNamed("BACK");OpenViewPage(player);CHECK(SamePresentation(g_view_draft,edited));
  // Reset View also restores the HUD, while keeping the other player's selection intact.
  ClickNamed("RESET VIEW DEFAULTS",true);CHECK(SamePresentation(g_view_draft,view::Settings{}));
  CHECK(SamePresentation(view::Snapshot(player),edited));ClickNamed("APPLY");CHECK(SamePresentation(view::Snapshot(player),view::Settings{}));
  CHECK(SamePresentation(view::Snapshot(1-player),other));
  // Keep an asymmetric committed value for the next player's isolation check.
  SelectQuality("##show_hud",0,"Off");SelectQuality("##reticle target",2,"Friendly");SelectQuality("##reticle color mode",1,"Custom");ClickField("##reticle blue",.6f);ClickNamed("APPLY");
 }
 // Gamepad editing uses normal combos/sliders and B only ends editing before closing the page.
 view::Apply({},1);record_combo_text=false;OpenViewPage(1);io.AddMousePosEvent(-100,-100);PadFrames(1);
 Navigate(1,2,field_ids["##show_hud"]);PadTap(1,16);PadTap(1,1);PadTap(1,16);CHECK(!g_view_draft.show_hud);
 Navigate(1,2,field_ids["##reticle target"]);PadTap(1,16);PadTap(1,1);PadTap(1,1);PadTap(1,16);CHECK(g_reticle_color_target==0);
 Navigate(1,2,field_ids["##reticle color mode"]);PadTap(1,16);PadTap(1,2);PadTap(1,16);CHECK(g_view_draft.reticle_normal_color==0xFFFFFF);
 Navigate(1,2,field_ids["##reticle red"]);PadTap(1,16);PadTap(1,4);CHECK((g_view_draft.reticle_normal_color>>16)<255);PadTap(1,32);CHECK(g_open&&!g_leave);
 Navigate(1,2,field_ids["##reticle green"]);Navigate(1,2,field_ids["##reticle blue"]);Navigate(1,2,button_ids["APPLY"]);
 const auto edited=g_view_draft,other=view::Snapshot(0);PadTap(1,16);CHECK(SamePresentation(view::Snapshot(1),edited)&&SamePresentation(view::Snapshot(0),other));
 std::puts("PASS HUD/reticle UI: independently editable normal/enemy/friendly RGB, Original restoration, bounded sliders, draft/Apply/cancel/reset, per-player isolation and actual controller navigation");
 ImGui::DestroyContext();
}
'''


class GraphicsUiTests(unittest.TestCase):
    def test_per_player_aim_deadzone(self):
        driver = GAMEPAD_UI[:GAMEPAD_UI.index('// All navigation below')] + r'''
 auto expected=darkwatch::controls.aim_deadzone;
 for(unsigned port=0;port<4;++port){
  OpenControls(port);
  CHECK(slider_formats["##aim deadzone"]=="DEFAULT");
  Navigate(port,2,field_ids.at("##aim deadzone"));
  PadTap(port,16);
  for(unsigned step=0;step<=port;++step)PadTap(port,8);
  PadTap(port,16);
  expected[port]=int(port);
  CHECK(g_controls_draft.aim_deadzone==expected);
  ApplyControls();PadFrames(port);
  CHECK(darkwatch::controls.aim_deadzone==expected);
  HidePage();
 }
}
'''
        ran = self.run_fixture(FIXTURE[:FIXTURE.index("int main(){")] + driver)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)

    def test_campaign_cheats(self):
        driver = GAMEPAD_UI[:GAMEPAD_UI.index('// All navigation below')] + r'''
 auto put=[](unsigned at,unsigned value){std::memcpy(memory+at,&value,4);};
 constexpr unsigned game=0x10000, records=0x11000;
 put(0x4AC9A0,game);put(game+0x54,records);
 auto check_footer=[]{
  auto* panel=ImGui::FindWindowByName("Cheats");CHECK(panel&&panel->DC.ChildWindows.Size);
  auto* list=panel->DC.ChildWindows[0];float scale=MenuScale(),bottom=panel->Pos.y+panel->Size.y;
  CHECK(list->InnerRect.Max.y<=bottom-170*scale);
  for(auto label:{"DISABLE ALL","BACK"}){
   auto center=button_centers.at(label);
   CHECK(center.y>list->InnerRect.Max.y+70*scale&&center.y<bottom-65*scale);
  }
  ImGui::SetScrollY(list,list->ScrollMax.y);Frame();Frame();
  CHECK(list->Scroll.y>0&&std::abs(list->Scroll.y-list->ScrollMax.y)<2);
  ImGui::SetScrollY(list,0);Frame();Frame();
 };
 fixture_display={2560,1440};
 for(unsigned mode:{0u,1u})for(unsigned players=1;players<=(mode?1u:2u);++players){
  put(game+0xEC,mode);
  put(game+0x44,players);put(game+0x4C,players);put(game+0x50,players);
  for(unsigned i=0;i<players;i++){
   auto r=records+i*0x130;put(r+0x10C,i);put(r+0x114,i);put(r+0x118,0x15000+i*0x1000);put(r+0x128,1);
  }
  auto port=players-1;
  OpenControls(port);
  CHECK(!button_centers.contains("CHEATS..."));HidePage();
  if(!port){
   darkwatch::character_owner=0x442200;DarkwatchCheatsOpen(darkwatch::character_owner);PadFrames(0,0,5);
   CHECK(g_cheats&&!g_controls);check_footer();PadTap(0,16);PadTap(0,2);PadTap(0,16);CHECK(cheats::Enabled(cheats::God));
   PadTap(0,32);CHECK(!g_open&&cheats::Enabled(cheats::God));HidePage();
  }
  auto open=[&]{
   route.route=GraphicsMenuRoute::Controls;route.options=0x433300;route.page=0x433400;route.paused=true;route.input_port=port;
   darkwatch::native_pause_owner=route.options;darkwatch::native_pause_entry=4;PadFrames(port,0,5);
   CHECK(g_cheats&&CampaignCheatsAvailable());
  };
  open();
  if(!port){CHECK(cheats::Enabled(cheats::God));ClickNamed("DISABLE ALL");HidePage();open();}
  CHECK(button_centers.contains("DISABLE ALL"));
  check_footer();
  CHECK(!cheats::options.load());
  io.AddMousePosEvent(-100,-100);PadFrames(port);
  for(unsigned i=0;i<cheats::Count;++i){
   if(i)PadTap(port,2);
   PadTap(port,16);
   CHECK(GImGui->OpenPopupStack.Size);
   auto* popup=GImGui->OpenPopupStack.back().Window;
   auto* panel=ImGui::FindWindowByName("Cheats");
   CHECK(popup && popup->Pos.y+popup->Size.y+4*MenuScale() <= panel->Pos.y+panel->Size.y-148*MenuScale());
   PadTap(port,2);PadTap(port,16);
   CHECK(cheats::options.load()==((1u<<(i+1))-1));
   if(i==cheats::ConceptArt)CHECK(cheats::Enabled(cheats::ConceptArt)&&!cheats::Enabled(cheats::Blood));
  }
  auto* list=ImGui::FindWindowByName("Cheats")->DC.ChildWindows[0];
  CHECK(list->Scroll.y>=list->ScrollMax.y-2);
  CHECK(ImGui::WindowRectRelToAbs(list,list->NavRectRel[0]).Max.y+6*MenuScale()<list->InnerRect.Max.y);
  ClickNamed("DISABLE ALL");CHECK(!cheats::options.load());
  PadTap(port,32);CHECK(!g_open);HidePage();open();
  put(game+12,1);PadFrames(port);CHECK(!g_cheats&&!CampaignCheatsAvailable());
  put(game+12,0);
  for(unsigned invalid:{2u,3u,~0u}){put(game+0xEC,invalid);CHECK(!CampaignCheatsAvailable());}
  if(players==2){put(game+0xEC,1);CHECK(!CampaignCheatsAvailable());}
  put(game+0xEC,0);
  HidePage();
 }
}
'''
        ran = self.run_fixture(FIXTURE[:FIXTURE.index("int main(){")] + driver)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)

    def run_fixture(self, fixture):
        compiler = shutil.which("clang++")
        self.assertIsNotNone(compiler, "clang++ required")
        with tempfile.TemporaryDirectory(prefix="graphics-ui-", dir=ROOT / "build") as temp:
            folder = Path(temp)
            source, exe = folder / "test.cpp", folder / "test.exe"
            source.write_text(fixture, encoding="utf-8")
            command = [compiler, "-std=c++20", "-O1", "-fuse-ld=lld", "-I", str(SDK),
                       "-I", str(ROOT / "xbexbe/src"), "-I", str(ROOT / "build/xbexbe/_deps/tomlplusplus-src/include"), "-I", str(IMGUI), str(source), str(SDK / "core/log.cpp")]
            command += [str(IMGUI / name) for name in ("imgui.cpp", "imgui_draw.cpp", "imgui_tables.cpp", "imgui_widgets.cpp")]
            built = subprocess.run(command + ["-o", str(exe), "-luser32"], capture_output=True, text=True, timeout=90)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            ran = subprocess.run([str(exe)], cwd=folder, capture_output=True, text=True, timeout=15)
            print(ran.stdout.strip())
            return ran



    def test_real_imgui_page_and_input_lifetime(self):
        ran = self.run_fixture(FIXTURE.replace('ImGui::DestroyContext();std::puts(',
                                              CONTROLLER_COVERAGE + PLAYER_TWO_COVERAGE + 'ImGui::DestroyContext();std::puts('))
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)

    def test_subtitle_toggle_main_and_pause_owners(self):
        driver = r'''
static void SubtitleChoice(unsigned port,bool controller,bool enabled){
 if(controller){
  Navigate(port,2,field_ids.at("##subtitles"));PadTap(port,16);
  PadTap(port,enabled?2:1);PadTap(port,16);
 }else SelectQuality("##subtitles",enabled?1:0,language::Text(enabled?"On":"Off"));
 CHECK(g_subtitles_draft==enabled);
}
int main(){
 ImGui::CreateContext();auto& io=ImGui::GetIO();io.IniFilename=nullptr;
 io.ConfigFlags|=ImGuiConfigFlags_NavEnableKeyboard|ImGuiConfigFlags_NavEnableGamepad;
 // REAL_GAME_FONTS
 unsigned char* pixels;int w,h;io.Fonts->GetTexDataAsRGBA32(&pixels,&w,&h);
 g_modes={{1280,720},{1920,1080},{2560,1440}};darkwatch::controls=darkwatch::ControlsDefaults();
 std::filesystem::create_directories("language/es");
 {std::ofstream file("language/es/language_text.bin",std::ios::binary);file.write("DWES0001",8);
  uint32_t fields[]{1,1,1,1};file.write((char*)fields,sizeof(fields));file.write("abc",3);}
 unsigned cases=0;
 for(bool spanish:{false,true}){
  toml::table lang{{"language",toml::table{{"text",spanish?"es":"en"}}}};
  language::Load(&lang);CHECK(language::Initialize(".")&&language::Spanish()==spanish);
  for(unsigned owner=0;owner<3;++owner)for(bool controller:{false,true}){
   const bool paused=owner!=0;const unsigned port=owner==2?1:0;
   auto open=[&](bool enabled){
    HidePage();route.route=paused?darkwatch::GraphicsMenuRoute::Controls:darkwatch::GraphicsMenuRoute::Visual;
    route.options=0x433300+owner*0x1000;route.page=route.options+0x100;
    route.paused=paused;route.input_port=port;route.controls_available=true;
    route.subtitles_available=true;route.subtitles=enabled;
    if(paused){darkwatch::native_pause_owner=route.options;darkwatch::native_pause_entry=1;}
    record_combo_text=!controller;input::device={1,controller,input::ControllerFamily::Xbox};
    io.AddMousePosEvent(-100,-100);PadFrames(port,0,5);
    CHECK(g_open&&(!paused||g_page_graphics)&&g_navigation_port==port);
    CHECK(g_subtitles_available&&g_subtitles_draft==enabled&&!combo_disabled.at("##subtitles"));
   };
   open(false);
   for(bool enabled:{true,false}){
    const auto before=subtitle_calls;
    SubtitleChoice(port,controller,enabled);CHECK(subtitle_calls==before&&route.subtitles!=enabled);
    if(controller){Navigate(port,2,button_ids.at("APPLY"));PadTap(port,16);}
    else ClickNamed("APPLY");
    Poll();Frame();CHECK(subtitle_calls==before+1&&route.subtitles==enabled);
    if(controller)PadTap(port,32);else ClickNamed("BACK");
    CHECK(!g_open);open(route.subtitles);
   }
   // Leaving an unapplied draft must not alter the native setting on reopen.
   const auto before=subtitle_calls;SubtitleChoice(port,controller,true);
   if(controller)PadTap(port,32);else ClickNamed("BACK");
   CHECK(!g_open&&!route.subtitles&&subtitle_calls==before);open(route.subtitles);
   CHECK(!g_subtitles_draft);++cases;
  }
 }
 CHECK(cases==12);std::puts("PASS 12 subtitle workflows: main Graphics and both Pause owners, English/Spanish, mouse/controller, On/Off Apply, Back discard and reopen");
 ImGui::DestroyContext();
}
'''
        driver = driver.replace("// REAL_GAME_FONTS", "g_body=g_title=io.Fonts->AddFontDefault();")
        ran = self.run_fixture(FIXTURE[:FIXTURE.index("int main(){")] +
                               GAMEPAD_UI[:GAMEPAD_UI.index("int main(){")] + driver)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)


    def test_per_player_view_settings_and_confirmation(self):
        ran = self.run_fixture(FIXTURE[:FIXTURE.index("int main(){")] + PLAYER_VIEW_UI)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)

    def test_menu_aspect_draft_apply_cancel_and_controller(self):
        helpers = GAMEPAD_UI[:GAMEPAD_UI.index("int main(){")] + PLAYER_VIEW_UI[:PLAYER_VIEW_UI.index("int main(){")]
        driver = r'''
int main(){
 ImGui::CreateContext();auto& io=ImGui::GetIO();io.IniFilename=nullptr;
 io.ConfigFlags|=ImGuiConfigFlags_NavEnableKeyboard|ImGuiConfigFlags_NavEnableGamepad;
 ImFontConfig font;font.SizePixels=22;g_body=io.Fonts->AddFontDefault(&font);g_title=g_body;
 unsigned char* pixels;int w,h;io.Fonts->GetTexDataAsRGBA32(&pixels,&w,&h);
 for(bool controller:{false,true})for(unsigned entry:{0u,1u,2u}){
  HiddenViewPage();SeedPlayerViews();const unsigned player=entry==2?1:0;
  const auto p0=view::Snapshot(),p1=view::Snapshot(1);const auto aspect=actual.aspect_ratio;
  const auto old_saves=saves,old_displays=displays;
  OpenViewPage(player,entry!=0);CHECK(!g_view_draft.original_ui_aspect);
  record_combo_text=!controller;
  if(controller){io.AddMousePosEvent(-100,-100);PadFrames(player);Navigate(player,2,field_ids["##ui_aspect"]);
   PadTap(player,16);PadTap(player,2);PadTap(player,16);
  }else SelectQuality("##ui_aspect",1,"Original 4:3");
  CHECK(g_view_draft.original_ui_aspect&&!view::Snapshot().original_ui_aspect);
  CHECK(g_view_draft.movie_aspect_fit==p0.movie_aspect_fit&&SameView(view::Snapshot(),p0)&&SameView(view::Snapshot(1),p1));
  if(controller){Navigate(player,2,button_ids["APPLY"]);PadTap(player,16);}else ClickNamed("APPLY");
  CHECK(saves==old_saves+1&&displays==old_displays&&!g_confirm);
  CHECK(view::Snapshot().original_ui_aspect&&view::Snapshot(1).original_ui_aspect&&actual.aspect_ratio==aspect);
  CHECK(view::Snapshot().movie_aspect_fit==p0.movie_aspect_fit&&SameView(view::Snapshot(),p0)&&SameView(view::Snapshot(1),p1));
  if(controller){Navigate(player,1,field_ids["##ui_aspect"]);PadTap(player,16);PadTap(player,1);PadTap(player,16);PadTap(player,32);}
  else {SelectQuality("##ui_aspect",0,"Widescreen");ClickNamed("BACK");}
  CHECK(!g_open&&view::Snapshot().original_ui_aspect&&saves==old_saves+1);
  OpenViewPage(player,entry!=0);CHECK(g_view_draft.original_ui_aspect);HiddenViewPage();
 }
 std::puts("PASS Menu Aspect Ratio: main and both pause owners, mouse/controller drafts, shared Apply, Back discard, no display/FMV/gameplay changes");
 ImGui::DestroyContext();
}
'''
        ran = self.run_fixture(FIXTURE[:FIXTURE.index("int main(){")] + helpers + driver)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)

    def test_original_coop_hides_character_selection_keeps_ready_and_layout(self):
        prefix = FIXTURE[:FIXTURE.index("int main(){")]
        helpers = GAMEPAD_UI[:GAMEPAD_UI.index("int main(){")]
        driver = COOP_UI[:COOP_UI.index(' open();')+len(' open();')]+r"""
 darkwatch::coop_setup.character_available=false;
 darkwatch::coop_setup.original_content=true;
 darkwatch::coop_setup.characters={Character::Jericho,Character::Trooper};
 DarkwatchCoopSetupRefresh(memory);Frame();Frame();
 CHECK(darkwatch::preview::frame_characters.empty());
 CHECK(repeated_buttons["PREVIOUS"].empty()&&repeated_buttons["NEXT"].empty());
 CHECK(repeated_buttons["READY"].size()==2);
 CHECK(std::find(rendered_text.begin(),rendered_text.end(),"Preview unavailable.")==rendered_text.end());
 CHECK(g_coop_focus[0]==2&&g_coop_focus[1]==2);
 const auto initial=saves;PadTap(0,2);CHECK(g_coop_focus[0]==3);
 PadTap(0,16);CHECK(saves==initial+1&&g_coop_focus[0]==3);
 PadTap(0,1);CHECK(g_coop_focus[0]==2);
 PadTap(1,16);CHECK(darkwatch::coop_setup.ready[1]&&!darkwatch::coop_setup.ready[0]);
 CHECK(darkwatch::coop_changes==0);
 PadTap(0,16);CHECK(darkwatch::coop_commits==1&&!g_open);
 ImGui::DestroyContext();
}
"""
        ran = self.run_fixture(prefix + helpers + driver)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)

    def test_split_layout_coop_selection_mouse_controller_and_save_failure(self):
        prefix = FIXTURE[:FIXTURE.index("int main(){")]
        helpers = GAMEPAD_UI[:GAMEPAD_UI.index("int main(){")]
        driver = COOP_UI[:COOP_UI.index(' open();')+len(' open();')]+r"""
 const auto original=view::Snapshot(),other=view::Snapshot(1);const auto initial=saves;
 ClickNamed("Top and Bottom");Frame();CHECK(view::Snapshot().vertical_split&&saves==initial+1);
 CHECK(!darkwatch::coop_setup.ready[0]&&!darkwatch::coop_setup.ready[1]);
 io.AddMousePosEvent(-100,-100);PadFrames(0);PadTap(0,2);PadTap(0,2);CHECK(g_coop_focus[0]==3);
 PadTap(0,16);CHECK(!view::Snapshot().vertical_split&&saves==initial+2);
 save_ok=false;PadTap(0,8);CHECK(!view::Snapshot().vertical_split&&std::strstr(g_notice,"Could not change"));save_ok=true;
 PadTap(0,8);CHECK(view::Snapshot().vertical_split);
 const auto current=saves;PadTap(1,2);PadTap(1,16);CHECK(darkwatch::coop_setup.ready[1]);
 ClickNamed("Side by Side");Frame();CHECK(view::Snapshot().vertical_split&&saves==current);
 PadTap(0,16);CHECK(view::Snapshot().vertical_split&&saves==current);
 CHECK(view::Snapshot().fov_percent==original.fov_percent&&view::Snapshot(1).camera_mode==other.camera_mode);
 PadTap(0,1);CHECK(g_coop_focus[0]==2);PadTap(0,16);CHECK(darkwatch::coop_commits==1&&!g_open);
 std::puts("PASS split selection: mouse/controller, ready lock, save rollback, independent views, native start");
 ImGui::DestroyContext();
}
"""
        ran = self.run_fixture(prefix + helpers + driver)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)



    def test_escape_cancels_only_dropdown(self):
        setup = FIXTURE[:FIXTURE.index('int main(){')]
        helpers = GAMEPAD_UI[:GAMEPAD_UI.index('int main(){')]
        driver = r'''
int main(){
 ImGui::CreateContext();auto& io=ImGui::GetIO();io.IniFilename=nullptr;
 io.ConfigFlags|=ImGuiConfigFlags_NavEnableKeyboard|ImGuiConfigFlags_NavEnableGamepad;
 ImFontConfig font;font.SizePixels=22;g_body=io.Fonts->AddFontDefault(&font);g_title=g_body;
 unsigned char* pixels;int w,h;io.Fonts->GetTexDataAsRGBA32(&pixels,&w,&h);
 record_combo_text=false;io.AddMousePosEvent(-100,-100);
 darkwatch::controls=darkwatch::ControlsDefaults();
 for(unsigned port:{0u,1u}){
  auto key=[&](ImGuiKey k,unsigned frames=1){
   io.AddKeyEvent(k,true);PadFrames(port,0,frames);io.AddKeyEvent(k,false);PadFrames(port);
  };
  OpenControls(port);Navigate(port,2,field_ids["##sight mode"]);
  const bool initial=g_controls_draft.sight_toggle[port];
  key(ImGuiKey_Enter);CHECK(GImGui->OpenPopupStack.Size==1);
  key(initial?ImGuiKey_UpArrow:ImGuiKey_DownArrow);
  key(ImGuiKey_Escape,45);
  CHECK(g_open&&!g_leave&&GImGui->OpenPopupStack.empty());
  CHECK(g_controls_draft.sight_toggle[port]==initial&&GImGui->NavId==field_ids["##sight mode"]);
  key(ImGuiKey_Enter);key(initial?ImGuiKey_UpArrow:ImGuiKey_DownArrow);key(ImGuiKey_Enter);
  CHECK(g_controls_draft.sight_toggle[port]!=initial);
  key(ImGuiKey_Enter);CHECK(GImGui->OpenPopupStack.Size==1);
  key(ImGuiKey_Escape);CHECK(g_open&&!g_leave&&g_controls_draft.sight_toggle[port]!=initial);
  key(ImGuiKey_Escape);CHECK(!g_open&&g_leave);
  HidePage();
 }
 route={darkwatch::GraphicsMenuRoute::Visual,0x123400,0x123500,true,false};PadFrames(0,0,5);
 PadTap(0,16);CHECK(GImGui->OpenPopupStack.Size==1);
 io.AddKeyEvent(ImGuiKey_Escape,true);Frame();
 CHECK(g_open&&!g_leave&&GImGui->OpenPopupStack.empty());
 io.AddKeyEvent(ImGuiKey_Escape,false);Frame();
 io.AddKeyEvent(ImGuiKey_Escape,true);Frame();CHECK(!g_open&&g_leave);
 ImGui::DestroyContext();
}
'''
        ran = self.run_fixture(setup + helpers + driver)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)

    def test_controller_dropdown_with_guide_notifications(self):
        # Production draws notifications after settings even with the Guide closed.
        # Include both input producers, since isolated PadTap tests miss duplicate edges.
        notifications = (ROOT / 'xbexbe/src/common/online_notifications.cpp').read_text(encoding='utf-8')
        start = notifications.index('static void GuidePadNavigation(')
        guide = notifications[start:notifications.index('void DarkwatchOnlineNotificationsDraw()', start)]
        setup = FIXTURE[:FIXTURE.index('int main(){')]
        setup = setup.replace('static void Frame(float', r'''
namespace input {Pad Poll(int,bool){CHECK(false);return {};}}
static int activations;
''' + guide + 'static void Frame(float').replace('DarkwatchGraphicsUi(fixture_fps);ImGui::Render();',
            '''DarkwatchGraphicsUi(fixture_fps);GuidePadNavigation(false);
               activations+=ImGui::IsKeyPressed(ImGuiKey_GamepadFaceDown,false);ImGui::Render();''')
        helpers = GAMEPAD_UI[:GAMEPAD_UI.index('int main(){')]
        driver = r'''
int main(){
 ImGui::CreateContext();auto& io=ImGui::GetIO();io.IniFilename=nullptr;
 io.ConfigFlags|=ImGuiConfigFlags_NavEnableKeyboard|ImGuiConfigFlags_NavEnableGamepad;
 ImFontConfig font;font.SizePixels=22;g_body=io.Fonts->AddFontDefault(&font);g_title=g_body;
 unsigned char* pixels;int w,h;io.Fonts->GetTexDataAsRGBA32(&pixels,&w,&h);
 record_combo_text=false;io.AddMousePosEvent(-100,-100);
 darkwatch::controls=darkwatch::ControlsDefaults();
 for(const char* field:{"##sight mode","##walk mode","##aim assistance","##vibration"}){
  OpenControls(0);Navigate(0,2,field_ids[field]);
  for(unsigned duration:{1u,2u,3u,4u,5u,6u,7u,8u,9u,10u,12u,15u}){
   activations=0;PadFrames(0,16,duration);PadFrames(0,0,duration+8);
   CHECK(activations==1&&GImGui->OpenPopupStack.Size==1);
   PadFrames(0,32,6);PadFrames(0);
   CHECK(g_open&&!g_leave&&GImGui->OpenPopupStack.empty()&&GImGui->NavId==field_ids[field]);
  }
  HidePage();
 }
 for(unsigned port:{0u,1u}){
  OpenControls(port);Navigate(port,2,field_ids["##sight mode"]);
  const bool initial=g_controls_draft.sight_toggle[port];
  PadFrames(port,16,6);PadFrames(port);PadTap(port,initial?1:2);
  PadFrames(port,16,6);PadFrames(port);
  CHECK(GImGui->OpenPopupStack.empty()&&g_controls_draft.sight_toggle[port]!=initial);
  PadTap(port,16);PadTap(port,initial?2:1);PadTap(port,32);
  CHECK(g_controls_draft.sight_toggle[port]!=initial&&g_open&&!g_leave);
  // Closing the Guide while A is still held cannot reactivate this row.
  DarkwatchGraphicsReleasePad();activations=0;PadFrames(port,16,6);PadFrames(port);
  CHECK(activations==0&&GImGui->OpenPopupStack.empty());
  PadTap(port,16);CHECK(activations==1&&GImGui->OpenPopupStack.Size==1);
  PadTap(port,32);HidePage();
 }
 std::puts("PASS 48 controller holds, P1/P2 commit, cancel, handoff and fresh reactivation");
 ImGui::DestroyContext();
}
'''
        ran = self.run_fixture(setup + helpers + driver)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)

    def test_controller_fov_and_held_navigation(self):
        helpers = GAMEPAD_UI[:GAMEPAD_UI.index("int main(){")] + PLAYER_VIEW_UI[:PLAYER_VIEW_UI.index("int main(){")]
        driver = r'''
int main(){
 ImGui::CreateContext();auto& io=ImGui::GetIO();io.IniFilename=nullptr;
 io.ConfigFlags|=ImGuiConfigFlags_NavEnableKeyboard|ImGuiConfigFlags_NavEnableGamepad;
 ImFontConfig font;font.SizePixels=22;g_body=io.Fonts->AddFontDefault(&font);g_title=g_body;
 unsigned char* pixels;int w,h;io.Fonts->GetTexDataAsRGBA32(&pixels,&w,&h);
 record_combo_text=false;io.AddMousePosEvent(-100,-100);
 for(int fps:{30,60,144})for(unsigned port:{0u,1u}){
  view::Apply({},port);OpenViewPage(port,port!=0);PadFrames(port,0,6);
  auto hold=[&](int x,int y,int frames){
   int changes=0;
   for(int f=0;f<frames;++f){
    if(port)Poll();
    input::Pad pad{};pad.connected=true;pad.lx=x;pad.ly=y;
    auto prev=GImGui->NavId;DarkwatchGraphicsPad(port,pad);Frame(1.f/fps);
    changes+=prev!=GImGui->NavId;
   }
   PadFrames(port);return changes;
  };
  int rows=hold(0,-30000,fps);
  std::printf("controller %u %d FPS: %d rows in one second\n",port,fps,rows);std::fflush(stdout);
  CHECK(rows>=5&&rows<=7);
  CHECK(hold(0,30000,fps/5)==1);
  Navigate(port,2,field_ids["##fov"]);
  PadTap(port,8);CHECK(g_view_draft.fov_percent>100&&g_view_draft.viewmodel_fov_percent==100);
  CHECK(GImGui->NavId==field_ids["##fov"]);
  auto first=g_view_draft.fov_percent;PadTap(port,4);CHECK(g_view_draft.fov_percent<first);
  PadTap(port,16);PadTap(port,8);CHECK(g_view_draft.fov_percent==first);
  PadTap(port,32);CHECK(g_open);
  Navigate(port,2,field_ids["##weapon_fov"]);
  hold(30000,0,fps);CHECK(g_view_draft.viewmodel_fov_percent>105&&g_view_draft.viewmodel_fov_percent<135);
  auto weapon=g_view_draft.viewmodel_fov_percent;
  PadTap(port,16);PadTap(port,4);CHECK(g_view_draft.viewmodel_fov_percent<weapon);
  PadTap(port,32);CHECK(g_open&&g_view_draft.fov_percent==first);
  CHECK(view::Snapshot(port).viewmodel_fov_percent==100);
  const auto draft=g_view_draft,other=view::Snapshot(1-port);
  Navigate(port,2,button_ids["APPLY"]);PadTap(port,16);
  CHECK(SameView(view::Snapshot(port),draft)&&SameView(view::Snapshot(1-port),other));
  OpenViewPage(port,port!=0);CHECK(SameView(g_view_draft,draft));HidePage();
 }
 ImGui::DestroyContext();
}
'''
        ran = self.run_fixture(FIXTURE[:FIXTURE.index("int main(){")] + helpers + driver)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)

    def test_camera_modes_using_each_players_controller(self):
        helpers = GAMEPAD_UI[:GAMEPAD_UI.index("int main(){")] + PLAYER_VIEW_UI[:PLAYER_VIEW_UI.index("int main(){")]
        driver = r'''
int main(){
 ImGui::CreateContext();auto& io=ImGui::GetIO();io.IniFilename=nullptr;
 io.ConfigFlags|=ImGuiConfigFlags_NavEnableKeyboard|ImGuiConfigFlags_NavEnableGamepad;
 ImFontConfig font;font.SizePixels=22;g_body=io.Fonts->AddFontDefault(&font);g_title=g_body;
 unsigned char* pixels;int w,h;io.Fonts->GetTexDataAsRGBA32(&pixels,&w,&h);
 record_combo_text=false;
 for(unsigned player:{0u,1u}){
  view::Apply({},player);const auto other=view::Snapshot(1-player);
  OpenViewPage(player);io.AddMousePosEvent(-100,-100);PadFrames(player);
  CHECK(!field_ids.contains("##camera_mode"));
  CHECK(g_view_draft.camera_mode==view::CameraMode::FirstPerson);
  PadTap(player,32);CHECK(!g_open);
  auto changed=view::Snapshot(player);changed.camera_mode=view::CameraMode::Shoulder;
  view::Apply(changed,player);OpenViewPage(player);
  CHECK(g_view_draft.camera_mode==view::CameraMode::Shoulder&&SameView(view::Snapshot(1-player),other));
  PadTap(player,32);CHECK(!g_open);
 }
 std::puts("PASS Camera View: read-only mode reflects each gameplay camera independently after reopening");
 ImGui::DestroyContext();
}
'''
        ran = self.run_fixture(FIXTURE[:FIXTURE.index("int main(){")] + helpers + driver)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)

    def test_per_player_view_negative_controls(self):
        source = (ROOT / "xbexbe/src/common/graphics.cpp").read_text(encoding="utf-8")
        old_snapshot = source.replace("view::Snapshot(g_view_player)", "view::Snapshot()")
        old_reopen = source.replace("g_view_player != view_player || ", "")
        for broken, assertion in ((old_snapshot, "SameView(g_view_draft,before)"),
                                  (old_reopen, "g_view_player==0&&SameView(g_view_draft,p0)")):
            self.assertNotEqual(broken, source)
            prefix = FIXTURE[:FIXTURE.index("int main(){")].replace('#include "common/graphics.cpp"', broken)
            ran = self.run_fixture(prefix + PLAYER_VIEW_UI)
            self.assertEqual(ran.returncode, 90, ran.stdout + ran.stderr)
            self.assertIn(assertion, ran.stderr)

    def test_actual_gamepad_navigation_without_mouse(self):
        ran = self.run_fixture(FIXTURE[:FIXTURE.index("int main(){")] + GAMEPAD_UI)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)

    def test_controller_rebinding_and_audio_mouse_workflow(self):
        ran = self.run_fixture(FIXTURE[:FIXTURE.index("int main(){")] + CONTROLLER_AUDIO_UI)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)

    def test_weapon_cycle_controls_and_carry_all(self):
        helpers = GAMEPAD_UI[:GAMEPAD_UI.index("int main(){")]
        ran = self.run_fixture(FIXTURE[:FIXTURE.index("int main(){")] + helpers + WEAPON_CONTROLS_UI)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)

    def test_walk_mode_bindings_and_player_isolation(self):
        helpers = GAMEPAD_UI[:GAMEPAD_UI.index("int main(){")]
        ran = self.run_fixture(FIXTURE[:FIXTURE.index("int main(){")] + helpers + WALK_CONTROLS_UI)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)

    def test_original_content_hides_camera_bindings(self):
        driver = SHOULDER_CONTROLS_UI[:SHOULDER_CONTROLS_UI.index(' for(unsigned port:')]+r"""
 view::SetFirstPersonOnly(true);
 for(unsigned port:{0u,1u}){
  darkwatch::controls=darkwatch::ControlsDefaults();
  OpenControls(port);Frame();
  CHECK(std::find(rendered_text.begin(),rendered_text.end(),"CYCLE CAMERA")==rendered_text.end());
  CHECK(std::find(rendered_text.begin(),rendered_text.end(),"SWAP SHOULDER")==rendered_text.end());
  ClickNamed("CONTROLLER LAYOUT...",true);Frame();CHECK(layout_rows.size()==22);
  ClickNamed("BACK");Frame();HidePage();
 }
 ImGui::DestroyContext();
}
"""
        helpers = GAMEPAD_UI[:GAMEPAD_UI.index("int main(){")]
        ran = self.run_fixture(FIXTURE[:FIXTURE.index("int main(){")] + helpers + driver)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)

    def test_pound_binding_shares_keyboard_and_pad(self):
        driver = r'''
int main(){
 ImGui::CreateContext();auto& io=ImGui::GetIO();io.IniFilename=nullptr;
 ImFontConfig font;font.SizePixels=22;g_body=io.Fonts->AddFontDefault(&font);g_title=g_body;
 unsigned char* pixels;int w,h;io.Fonts->GetTexDataAsRGBA32(&pixels,&w,&h);
 darkwatch::controls=darkwatch::ControlsDefaults();
 for(unsigned port:{0u,1u}){
  OpenControls(port);
  if(!port){
   g_capture_action=int(kPound);g_capture_slot=0;
   darkwatch::capture_result='V';CaptureBinding();
   CHECK(g_conflict_action<0&&g_controls_draft.pound_keys.keys[0]=='V'&&g_controls_draft.bindings[23].keys[0]=='V');
  }
  ClickNamed("CONTROLLER LAYOUT...",true);Frame();const auto original=g_pad_draft;
  ClickLayoutRow(23);CHECK(g_pad_capture_action==int(kPound));
  input::pad_capture_result=9+port;Frame();Frame();
  CHECK(g_pad_draft==original&&g_controls_draft.pound_buttons[port]==int(8+port));
  ClickNamed("BACK");Frame();ClickNamed("APPLY");Poll();Frame();
  CHECK(darkwatch::controls.pound_buttons[0]==8&&darkwatch::controls.pound_keys.keys[0]=='V');
  CHECK(darkwatch::controls.pound_buttons[port]==int(8+port));HidePage();
 }
 ImGui::DestroyContext();
}
'''
        ran = self.run_fixture(FIXTURE[:FIXTURE.index("int main(){")] + GAMEPAD_UI[:GAMEPAD_UI.index("int main(){")] + driver)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)

    def test_camera_cycle_bindings_and_player_isolation(self):
        driver = SHOULDER_CONTROLS_UI.replace('shoulder_buttons', 'camera_buttons').replace('SwapShoulder', 'CycleCamera').replace('[23]', '[24]').replace('capture_action==23', 'capture_action==24').replace("'V'", "'T'").replace('layout_rows[21]', 'layout_rows[22]').replace('binding_buttons[46]', 'binding_buttons[48]').replace('ClickLayoutRow(21)', 'ClickLayoutRow(22)').replace('UNBIND"][3]', 'UNBIND"][4]').replace('ClickNamed("V"', 'ClickNamed("T"')
        ran = self.run_fixture(FIXTURE[:FIXTURE.index("int main(){")] + PLAYER_VIEW_UI[:PLAYER_VIEW_UI.index("int main(){")] + GAMEPAD_UI[:GAMEPAD_UI.index("int main(){")] + driver)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)

    def test_shoulder_bindings_and_player_isolation(self):
        helpers = GAMEPAD_UI[:GAMEPAD_UI.index("int main(){")]
        ran = self.run_fixture(FIXTURE[:FIXTURE.index("int main(){")] + helpers + SHOULDER_CONTROLS_UI)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)


    def test_sight_mode_drafts_players_and_controller_navigation(self):
        helpers = GAMEPAD_UI[:GAMEPAD_UI.index("int main(){")]
        ran = self.run_fixture(FIXTURE[:FIXTURE.index("int main(){")] + helpers + SIGHT_CONTROLS_UI)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)


    def test_first_person_body_toggle_apply_and_discard(self):
        helpers = GAMEPAD_UI[:GAMEPAD_UI.index("int main(){")] + PLAYER_VIEW_UI[:PLAYER_VIEW_UI.index("int main(){")]
        driver = r'''
int main(){
 ImGui::CreateContext();auto& io=ImGui::GetIO();io.IniFilename=nullptr;
 io.ConfigFlags|=ImGuiConfigFlags_NavEnableKeyboard|ImGuiConfigFlags_NavEnableGamepad;
 ImFontConfig font;font.SizePixels=22;g_body=io.Fonts->AddFontDefault(&font);g_title=g_body;
 unsigned char* pixels;int w,h;io.Fonts->GetTexDataAsRGBA32(&pixels,&w,&h);
 for(unsigned player=0;player<2;++player){
  HiddenViewPage();SeedPlayerViews();OpenViewPage(player,true);
  CHECK(g_view_draft.first_person_body&&view::Snapshot(player).first_person_body);
  SelectQuality("##first_person_body",0,"Off");
  CHECK(!g_view_draft.first_person_body&&view::Snapshot(player).first_person_body);
  ClickNamed("APPLY");CHECK(!view::Snapshot(player).first_person_body&&view::Snapshot(1-player).first_person_body);
  SelectQuality("##first_person_body",1,"On");ClickNamed("BACK");
  CHECK(!view::Snapshot(player).first_person_body);
 }
 ImGui::DestroyContext();
}
'''
        ran = self.run_fixture(FIXTURE[:FIXTURE.index("int main(){")] + helpers + driver)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)

    def test_motion_blur_toggle_apply_and_discard(self):
        helpers = GAMEPAD_UI[:GAMEPAD_UI.index("int main(){")] + PLAYER_VIEW_UI[:PLAYER_VIEW_UI.index("int main(){")]
        driver = r'''
int main(){
 ImGui::CreateContext();auto& io=ImGui::GetIO();io.IniFilename=nullptr;
 io.ConfigFlags|=ImGuiConfigFlags_NavEnableKeyboard|ImGuiConfigFlags_NavEnableGamepad;
 ImFontConfig font;font.SizePixels=22;g_body=io.Fonts->AddFontDefault(&font);g_title=g_body;
 unsigned char* pixels;int w,h;io.Fonts->GetTexDataAsRGBA32(&pixels,&w,&h);
 for(unsigned player=0;player<2;++player){
  HiddenViewPage();SeedPlayerViews();OpenViewPage(player,true);
  CHECK(g_view_draft.motion_blur&&view::Snapshot(player).motion_blur);
  SelectQuality("##motion_blur",0,"Off");
  CHECK(!g_view_draft.motion_blur&&view::Snapshot(player).motion_blur);
  SelectQuality("##enhanced_blood",1,"On");
  CHECK(g_view_draft.enhanced_blood&&!view::Snapshot(player).enhanced_blood);
  ClickNamed("APPLY");CHECK(!view::Snapshot(player).motion_blur&&!view::Snapshot(1-player).motion_blur);
  CHECK(view::Snapshot(1-player).enhanced_blood);
  SelectQuality("##enhanced_blood",0,"Off");
  SelectQuality("##motion_blur",1,"On");ClickNamed("BACK");
  CHECK(view::Snapshot(player).enhanced_blood);
  CHECK(!view::Snapshot(player).motion_blur);
 }
 ImGui::DestroyContext();
}
'''
        ran = self.run_fixture(FIXTURE[:FIXTURE.index("int main(){")] + helpers + driver)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)

    def test_hud_visibility_and_reticle_color_editing(self):
        helpers = GAMEPAD_UI[:GAMEPAD_UI.index("int main(){")] + PLAYER_VIEW_UI[:PLAYER_VIEW_UI.index("int main(){")]
        ran = self.run_fixture(FIXTURE[:FIXTURE.index("int main(){")] + helpers + HUD_COLOR_UI)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)

    def test_coop_preview_and_independent_player_controls(self):
        helpers = GAMEPAD_UI[:GAMEPAD_UI.index("int main(){")]
        ran = self.run_fixture(FIXTURE[:FIXTURE.index("int main(){")] + helpers + COOP_UI)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)

    def test_coop_navigation_negative_control(self):
        source = (ROOT / "xbexbe/src/common/graphics.cpp").read_text(encoding="utf-8")
        # Restore the former direct actions: directions changed characters while
        # A always toggled Ready, regardless of the visible button highlight.
        old = "if ((pressed & 16) && focus < 2) step = focus == 0 ? -1 : 1;"
        self.assertIn(old, source)
        source = source.replace(old, "if (pressed & 4) step = -1; if (pressed & 8) step = 1;")
        source = source.replace("((pressed & 16) && focus == 2)", "(pressed & 16)")
        fixture = FIXTURE[:FIXTURE.index("int main(){")].replace('#include "common/graphics.cpp"', source)
        ran = self.run_fixture(fixture + GAMEPAD_UI[:GAMEPAD_UI.index("int main(){")] + COOP_UI)
        self.assertEqual(ran.returncode, 90, ran.stdout + ran.stderr)
        self.assertIn("characters[1]==Character::SpectralCassidy", ran.stderr)

    def test_coop_first_draw_publication_negative_control(self):
        source = (ROOT / "xbexbe/src/common/graphics.cpp").read_text(encoding="utf-8")
        old = "PublishCoopSetup(darkwatch::QueryCoopSetup(base));"
        self.assertIn(old, source)
        source = source.replace(old, "// Delayed until the former next pad poll.")
        fixture = FIXTURE[:FIXTURE.index("int main(){")].replace('#include "common/graphics.cpp"', source)
        ran = self.run_fixture(fixture + GAMEPAD_UI[:GAMEPAD_UI.index("int main(){")] + COOP_UI)
        self.assertEqual(ran.returncode, 90, ran.stdout + ran.stderr)
        self.assertIn("DarkwatchGraphicsVisible()&&g_open&&g_coop", ran.stderr)



    def test_previous_child_outline_is_detected(self):
        # Reintroduce only the old outline behavior, without a stale settings API.
        source = (ROOT / "xbexbe/src/common/graphics.cpp").read_text(encoding="utf-8")
        self.assertIn("const float alpha = color.w; color.w = 0;", source)
        source = source.replace("const float alpha = color.w; color.w = 0;", "const float alpha = color.w;")
        source = source.replace("ImGuiChildFlags_NavFlattened", "0")
        fixture = FIXTURE.replace('#include "common/graphics.cpp"', source)
        ran = self.run_fixture(fixture)
        self.assertEqual(ran.returncode, 90, ran.stdout + ran.stderr)
        self.assertIn("child_outline_vertices[child->Name]==0", ran.stderr)
        self.assertRegex(ran.stdout, r"child vertices=[1-9]\d* indices=[1-9]\d* widget ivory vertices=[1-9]\d*")


if __name__ == "__main__":
    unittest.main()
