"""Actual shared raw input and title hooks; original tails have a separate oracle."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest
from test_xbexbe_native_input import SDL

ROOT = Path(__file__).resolve().parents[1]
SDK = ROOT / "third_party/XboxXBERecomp/runtime"

FIXTURE = r'''
#include <cstdio>
#include <cstdlib>
#include <cstdarg>
#include <set>
#include <vector>
#include <string>
#include "core/input.cpp"
#include "game_info.cpp"
void DarkwatchHitMarkerDraw(){}
void DarkwatchCorpseGrabInput(int,input::Pad&,uint32_t,int){}
static darkwatch::ControlsSettings controls;
darkwatch::ControlsSettings darkwatch::ControlsSnapshot(){return controls;}
void darkwatch::ControlsWalkInput(int,input::Pad&,bool,bool,uint32_t){}
uint8_t* kernel::g_base=nullptr;
static const void* controls_load_table=nullptr;
static void* controls_save_table=nullptr;
static const void* audio_load_table=nullptr;
static void* audio_save_table=nullptr;
static const void* view_load_table=nullptr;
static void* view_save_table=nullptr;
void darkwatch::ControlsLoad(const void* t){controls_load_table=t;}
void darkwatch::ControlsSave(void* t){controls_save_table=t;}
void darkwatch::AudioLoad(const void* t){audio_load_table=t;}
void darkwatch::AudioSave(void* t){audio_save_table=t;}
void darkwatch::SyncAudioDevice(uint8_t*){}
void darkwatch::view::Load(const void* t){view_load_table=t;}
void darkwatch::view::Save(void* t){view_save_table=t;}
void darkwatch::settings::LoadCharacters(const void*){}
void darkwatch::settings::SaveCharacters(void*){}
// Localization has an actual parser/lookup/file-overlay fixture; aiming owns no language state.
void darkwatch::language::Load(const void*){}
void darkwatch::language::Save(void*){}
bool darkwatch::language::Initialize(const std::filesystem::path&){return true;}
std::filesystem::path darkwatch::language::MediaDirectory(const std::filesystem::path& root){return root;}
bool darkwatch::language::Spanish(){return false;}
std::filesystem::path app::ExeDir(){return {};}
void kernel::SetGameFileOverlay(const std::string&){}
bool darkwatch::ControlsMessage(void*,uint32_t,uintptr_t,intptr_t,intptr_t*){return false;}
// The graphics page has its own actual ImGui/input fixture; isolate direct aiming here.
void DarkwatchGraphicsInit() {}
void DarkwatchGraphicsWindow(void*) {}
void DarkwatchGraphicsUi(double) {}
void DarkwatchMenuUi(double) {}
bool darkwatch::InitializeMenuCursor() { return true; }
void darkwatch::InitializeHdUi() {}
int darkwatch::PrepareShaders() { return 0; }
void DarkwatchGraphicsPad(int, input::Pad&) {}
// Weapon cycling has its own real input fixture; this fixture isolates aiming.
void DarkwatchWeaponInput(int, input::Pad&) {}
void DarkwatchVersusDraw() {}
bool DarkwatchVersusPad(int,input::Pad&) {return false;}
void DarkwatchWeaponWheelDraw() {}
bool DarkwatchWeaponWheelBlocksLook(uint64_t) {return false;}
bool DarkwatchWeaponWheelOpen() {return false;}
std::array<float,4> DarkwatchWeaponWheelViewport() {return {0,0,1,1};}
// Shoulder switching has a separate production-input fixture.
void DarkwatchShoulderInput(int, input::Pad&, bool, uint32_t) {}
void DarkwatchCycleCameraInput(int, input::Pad&, bool, uint32_t) {}
// Native sight-event dispatch is exercised by the dedicated sight fixture.
extern "C" void sub_00216560(X86Context&,uint8_t*){}
#define CHECK(x) do {if(!(x)){std::fprintf(stderr,"line %d: %s\n",__LINE__,#x);std::exit(90);}} while(0)
static uint8_t memory[0x500000],before[0x500000];
static std::set<uint32_t> blocked;
static std::vector<std::string> messages;
static X86Context c;
static uint64_t now=1000000;
static uint32_t state=0x1000,owner=0x2000,route=0x421FE0;
static unsigned cases=0;
static float dt_seconds=.02f;
bool mem::IsCommitted(uint32_t page){CHECK(!(page&0xFFF));return page<sizeof(memory)&&!blocked.contains(page);}
void* app::Window(){return nullptr;}
void logx::Write(Level,const char* fmt,...){char text[2048];va_list args;va_start(args,fmt);std::vsnprintf(text,sizeof(text),fmt,args);va_end(args);messages.emplace_back(text);}
static void W(uint32_t p,uint32_t v){std::memcpy(memory+p,&v,4);}
// Original InventoryComponent category zero resolves the currently held primary
// weapon through a GeometryInventorySlot; WeaponComponent belongs to that actor.
static constexpr uint32_t zoom_inventory=0x120000,zoom_categories=0x121000,zoom_slots=0x122000;
static constexpr uint32_t zoom_parts=0x123000,zoom_slot=0x124000,zoom_weapon=0x125000;
static constexpr uint32_t zoom_weapon_parts=0x126000,zoom_component=0x127000;
static void ZoomInventory(uint32_t actor,uint32_t weapon_type=0x418390,unsigned primary_slot=7){
 uint16_t count=0;uint32_t parts=0;
 std::memcpy(&count,memory+actor+0x60,2);std::memcpy(&parts,memory+actor+0x64,4);
 if(!parts){parts=zoom_parts;W(actor+0x64,parts);}
 W(parts+count*8+4,zoom_inventory);W(actor+0x60,count+1);
 W(zoom_inventory,0x41F29C);W(zoom_inventory+0xC,actor);
 W(zoom_inventory+0x78,4);W(zoom_inventory+0x7C,zoom_categories);W(zoom_categories,primary_slot);
 W(zoom_inventory+0x88,primary_slot+11);W(zoom_inventory+0x8C,zoom_slots);
 W(zoom_slots+primary_slot*4,zoom_slot);W(zoom_slot,0x41F570);W(zoom_slot+0xC,zoom_weapon);
 W(zoom_weapon+0x60,1);W(zoom_weapon+0x64,zoom_weapon_parts);W(zoom_weapon_parts+4,zoom_component);
 W(zoom_component,weapon_type);W(zoom_component+0xC,zoom_weapon);
}
static void F(uint32_t p,float v){std::memcpy(memory+p,&v,4);}
static float RF(uint32_t p){float v;std::memcpy(&v,memory+p,4);return v;}
static bool Near(double a,double b){return std::abs(a-b)<0.0002*std::max(1.0,std::abs(b));}
static constexpr uint32_t zoom_camera_component=0x130000,zoom_personal=0x131000;
static constexpr uint32_t zoom_stack=0x132000,zoom_camera_list=0x133000,zoom_output=0x134000;
static void ZoomCamera(uint32_t actor,float normal=70,float current=35,uint32_t offset=0){
 const auto component=zoom_camera_component+offset,personal=zoom_personal+offset;
 const auto stack=zoom_stack+offset,list=zoom_camera_list+offset,output=zoom_output+offset;
 uint16_t count=0;uint32_t parts=0;
 std::memcpy(&count,memory+actor+0x60,2);std::memcpy(&parts,memory+actor+0x64,4);
 if(!parts){parts=zoom_parts+offset;W(actor+0x64,parts);}
 W(parts+count*8+4,component);W(actor+0x60,count+1);
 W(component,0x416444);W(component+0xC,actor);W(component+0x70,personal);W(component+0x80,stack);
 W(personal,0x423990);W(personal+0x18C,actor);F(personal+0x16C,normal);F(personal+0x170,current);
 W(stack+4,1);W(stack+8,list);W(list,personal);W(stack+0xC,output);
 W(output,0x43F97C);F(output+0x44,current);
}
static void Frame(int32_t dx=0,int32_t dy=0,uint64_t elapsed=20000){input::Mouse(dx,dy);now+=elapsed;input::AdvanceFrame(now);}
static void Prepare(unsigned axis,unsigned top=0,double angle=10,double rate=3){
 std::memset(&c,0xA5,sizeof(c));c.ebp=axis?0x5100:0x5000;c.ebx=c.esi=state;c.top=top;
 for(unsigned i=0;i<8;i++)c.st[i]=100+i;
 c.st[top]=angle;c.st[(top+1)&7]=rate;
 W(c.ebp,0x6000);W(c.ebp+4,route==0x421FE0?(axis?0xA84B0:0xA84A1):(axis?0xA1B37:0xA1B28));
 F(c.ebp+8,axis?80:dt_seconds);F(c.ebp+0xC,float(rate));F(0x6008,dt_seconds);
}
static void Target(){
 W(state,route);W(state+0x40,owner);W(state+0x7C,owner);memory[state+0x74]=1;
 W(owner+0x30,0x700C);W(owner+0xF4,0x4000);W(owner+0x20,0x4100);
 F(owner+0x5C,-80);F(owner+0x60,80);memory[owner+0x139]=0;
 W(0x4000,0x4200);W(0x42A4,1);memory[0x410C]=0;W(0x4AC174,0x3000);W(0x30D4,0x7000);
 memory[0x3120]=1;memory[0x3121]=0;W(0x7008,0x7000);W(0x7010,0x700C);
}
static void Reset(uint32_t r=0x421FE0){
 std::memset(memory,0,sizeof(memory));blocked.clear();messages.clear();g_mouse_pair={};g_mouse_logs=0;g_mouse_log_us=0;
 state=0x1000;owner=0x2000;route=r;dt_seconds=.02f;Target();controls={};
 input::SetActive(false);input::SetMouseToStick(true);app::kGame.init();input::SetActive(true);Frame();
 Prepare(0);ApplyMouseAim(c,memory,0);CHECK(c.st[c.top]==10); // First local identity discards the old snapshot.
}
static void NoChange(unsigned axis){
 auto saved=c;std::memcpy(before,memory,sizeof(memory));
 if(axis)DarkwatchObservePitch(c,memory);else DarkwatchObserveYaw(c,memory);
 CHECK(!std::memcmp(&saved,&c,sizeof(c))&&!std::memcmp(before,memory,sizeof(memory)));++cases;
}
static bool Center(){auto saved=c;std::memcpy(before,memory,sizeof(memory));bool r=DarkwatchMousePitchActive(c,memory);
 CHECK(!std::memcmp(&saved,&c,sizeof(c))&&!std::memcmp(before,memory,sizeof(memory)));return r;}
static void Yaw(double degrees,unsigned top=0,double angle=10,double rate=3){
 Prepare(0,top,angle,rate);auto saved=c;std::memcpy(before,memory,sizeof(memory));DarkwatchObserveYaw(c,memory);
 double result=std::fmod(angle+degrees,360.0);if(result>180)result-=360;if(result<-180)result+=360;
 CHECK(Near(c.st[top],result)&&Near(c.st[(top+1)&7],rate+degrees/double(dt_seconds)));
 saved.st[top]=c.st[top];saved.st[(top+1)&7]=c.st[(top+1)&7];CHECK(!std::memcmp(&saved,&c,sizeof(c)));
 CHECK(!std::memcmp(before,memory,sizeof(memory)));++cases;
}
static void Pitch(double degrees,unsigned top=0,double angle=10,double rate=3){
 Prepare(1,top,angle,rate);CHECK(Center()==(degrees!=0));auto saved=c;std::memcpy(before,memory,sizeof(memory));
 DarkwatchObservePitch(c,memory);CHECK(Near(c.st[top],angle+degrees));CHECK(Near(RF(c.ebp+0xC),rate+degrees/double(dt_seconds)));
 saved.st[top]=c.st[top];CHECK(!std::memcmp(&saved,&c,sizeof(c)));std::memcpy(before+c.ebp+0xC,memory+c.ebp+0xC,4);
 CHECK(!std::memcmp(before,memory,sizeof(memory)));++cases;
}
int main(){
 {
  Reset();kernel::g_base=memory;
  W(0x4AC9A0,0x140000);W(0x140044,1);W(state,0x4207A0);W(owner,0x41F878);
  c.ecx=state;c.esp=0x8000;F(c.esp+4,.02f);g_mouse_pair={};
  DarkwatchAbortJumpLook(c,memory);Frame(20,40);DarkwatchAbortJumpLook(c,memory);
  CHECK(Near(RF(owner+0x148),-1)&&Near(RF(owner+0x144),2));
  W(0x140044,2);Frame(20,40);DarkwatchAbortJumpLook(c,memory);CHECK(Near(RF(owner+0x148),-1));
  W(0x140044,1);memory[0x14000C]=1;Frame(20,40);DarkwatchAbortJumpLook(c,memory);CHECK(Near(RF(owner+0x148),-1));
  memory[0x14000C]=0;controls.jump_cancel_look=false;Frame(20,40);DarkwatchAbortJumpLook(c,memory);
  CHECK(Near(RF(owner+0x148),-1));kernel::g_base=nullptr;
 }
 {
  Reset();constexpr uint32_t rider=0x140000, vehicle=0x150000,wagon=0x160000,pedals=0x170000;
  ZoomCamera(rider);W(zoom_personal,0x423B30);W(zoom_personal+0x74,rider);
  W(zoom_personal+0x64,vehicle);W(zoom_personal+0xF0,0x700C);
  W(vehicle+0x60,1);W(vehicle+0x64,vehicle+0x1000);W(vehicle+0x1004,wagon);
  W(wagon,0x41DBE8);W(wagon+0xC,vehicle);W(wagon+0x3C,rider);W(wagon+0x3B0,zoom_personal);
  W(wagon+0xC8,0x180000);W(0x18002C,0x181000);W(0x181014,pedals);
  W(0x181030,0x182000);W(0x18203C,0x183000);W(pedals,0x44C640);memory[pedals+0x3C]=1;
  c.esi=wagon;memory[wagon+0x1AC]=1;F(vehicle+0x38,1);F(wagon+0xA0,1);F(0x183048,-3);Frame(10,0);
  CHECK(LocalCoyoteRider(memory,wagon));DarkwatchCoyoteHeading(c,memory);CHECK(Near(RF(wagon+0x3A4),1));
  DarkwatchCoyotePedals(c,memory);CHECK(Near(RF(pedals+0x20),-1)&&!memory[pedals+0x25]&&!memory[pedals+0x3C]);
  F(wagon+0xA0,-1);F(0x183048,4);DarkwatchCoyotePedals(c,memory);CHECK(Near(RF(pedals+0x20),1)&&!memory[pedals+0x25]);
  F(0x183048,.5f);DarkwatchCoyotePedals(c,memory);CHECK(Near(RF(pedals+0x20),-1)&&memory[pedals+0x25]);
  constexpr unsigned turret=0x190000;
  W(turret,0x41DDC8);W(turret+12,vehicle);c.ebx=turret;c.esi=turret+0x180;
  F(c.esi+0x20,30);DarkwatchCoyoteGunYaw(c,memory);
  g_coyote_gun[0].us=SteadyUs()-50000;DarkwatchCoyoteGunYaw(c,memory);
  CHECK(RF(c.esi+0x24)>0&&RF(c.esi+0x24)<30);
  c.esi=wagon;input::g_device.controller=true;DarkwatchCoyotePedals(c,memory);
  CHECK(memory[pedals+0x3C]==1);input::g_device.controller=false;
  memory[0x3121]=1;F(pedals+0x20,0);DarkwatchCoyotePedals(c,memory);CHECK(RF(pedals+0x20)==0);
 }
 // Native walking gate resolves each local player's own camera, controller and layout.
 {
  Reset();constexpr uint32_t game=0x140000,records=0x141000,actor=0x142000,actor2=0x143000;
  constexpr uint32_t player=0x144000,parts=0x145000,name=0x146000;
  W(0x4AC9A0,game);W(game+0x44,1);W(game+0x50,1);W(game+0x54,records);
  W(records+0x10C,0);W(records+0x114,0);W(records+0x128,1);W(records+0x118,actor);W(records+0xA8,name);
  std::memcpy(memory+name+2,"Default",8);W(actor+0x60,1);W(actor+0x64,parts);W(parts+4,player);
  W(player,0x4227A4);W(player+0xC,actor);
  // Captured actual PlayerComponent values: these fields are not input-gate pointers.
  W(player+0xF4,1066017100);W(player+0x20,0);ZoomCamera(actor);
  uint32_t found=0;bool right=true;CHECK(WalkTarget(memory,0,found,right)&&found==actor&&!right);
  CHECK(!WalkTarget(memory,1,found,right));
  {
   X86Context drop{};drop.ecx=state;drop.esp=0x8000;F(drop.esp+4,.02f);
   W(state,0x4207A0);W(owner,0x41F878);W(owner+12,actor);
   kernel::g_base=memory;g_mouse_pair={};input::g_device.controller=true;
   DarkwatchAbortJumpLook(drop,memory);F(0x3030,.8f);Frame();input::g_device.controller=true;
   DarkwatchAbortJumpLook(drop,memory);CHECK(RF(owner+0x148)<0);
   input::g_device.controller=false;kernel::g_base=nullptr;W(state,route);F(0x3030,0);
  }
  X86Context pad{};pad.esi=0x3000;pad.edi=0x302C;
  CHECK(!DarkwatchRawRightAim(pad,memory));
  controls.aim_deadzone[0]=0;
  CHECK(DarkwatchRawRightAim(pad,memory)&&!DarkwatchRawLeftAim(pad,memory));
  X86Context binding{};binding.esi=0x9000;binding.edi=0x7040;binding.ebp=0x9100;binding.eax=0x100;
  W(0x9004,1);W(0x9008,0);F(0x9108,-.005f);CHECK(DarkwatchRawAimBinding(binding,memory));
  F(0x9108,0);CHECK(!DarkwatchRawAimBinding(binding,memory));
  F(0x9108,.005f);W(0x9004,0);CHECK(!DarkwatchRawAimBinding(binding,memory));
  std::memcpy(memory+name+2,"Lefty",6);CHECK(WalkTarget(memory,0,found,right)&&right);
  CHECK(DarkwatchRawLeftAim(pad,memory)&&!DarkwatchRawRightAim(pad,memory));
  CHECK(DarkwatchRawAimBinding(binding,memory));
  memory[0x3121]=1;CHECK(!DarkwatchRawLeftAim(pad,memory));memory[0x3121]=0;
  controls.aim_deadzone[0]=25;
  F(0x3028,.25f);F(0x302C,-.625f);F(0x3030,.3f);
  CHECK(DarkwatchRawLeftAim(pad,memory)&&RF(0x3028)==0&&Near(RF(0x302C),-.5)&&RF(0x3030)==.3f);
  input::Key('W',true);Frame();CHECK(input::PcActionDown(input::PcAction::MoveForward));
  CHECK(!DarkwatchRawLeftAim(pad,memory)&&!DarkwatchRawAimBinding(binding,memory));
  input::Key('W',false);Frame();
  controls.aim_deadzone[0]=-1;
  for(const char* preset:{"Default","Chieftain","Lefty","Hopalong","Hoss"}){
    std::memset(memory+name+2,0,12);std::memcpy(memory+name+2,preset,std::strlen(preset));
    int interact=-1;CHECK(WalkTarget(memory,0,found,right,&interact));
    CHECK(interact==(!std::strcmp(preset,"Chieftain")?12:8));
  }
  std::memcpy(memory+name+2,"unknown",8);CHECK(!WalkTarget(memory,0,found,right));
  std::memcpy(memory+name+2,"Default",8);
  W(zoom_camera_list,0x180000);CHECK(!WalkTarget(memory,0,found,right));W(zoom_camera_list,zoom_personal);
  memory[0x3121]=1;CHECK(!WalkTarget(memory,0,found,right));memory[0x3121]=0;
  memory[0x3120]=0;CHECK(!WalkTarget(memory,0,found,right));memory[0x3120]=1;
  W(player+0xC,actor2);CHECK(!WalkTarget(memory,0,found,right));W(player+0xC,actor);
  W(game+0x44,2);W(game+0x50,2);W(records+0x130+0x10C,1);
  W(records+0x130+0x114,1);W(records+0x130+0x128,1);W(records+0x130+0x118,actor2);
  W(records+0x130+0xA8,name);W(actor2+0x60,1);W(actor2+0x64,parts+0x100);W(parts+0x104,player+0x200);
  W(player+0x200,0x4227A4);W(player+0x20C,actor2);W(player+0x2F4,1066017100);ZoomCamera(actor2,70,70,0x20000);
  CHECK(WalkTarget(memory,1,found,right)&&found==actor2);CHECK(WalkTarget(memory,0,found,right)&&found==actor);
  controls.aim_deadzone={0,50,25,-1};
  for(unsigned port=0;port<4;++port){
   const unsigned delta=port*0x34;pad.edi=0x302C+delta;
   W(records+0x130+0x114,port?port:1);
   F(0x3030+delta,.75f);F(0x3034+delta,-1.f);F(0x3028+delta,.4f);
   CHECK(DarkwatchRawRightAim(pad,memory)==(port!=3));
   CHECK(Near(RF(0x3030+delta),port==1?.5:port==2?2./3:.75));
   CHECK(RF(0x3034+delta)==-1.f&&RF(0x3028+delta)==.4f);
  }
  W(records+0x130+0x114,0);CHECK(!WalkTarget(memory,0,found,right));W(records+0x130+0x114,1);
  W(records+0x130+0x128,0);W(records+0x130+0x114,~0u);
  CHECK(WalkTarget(memory,0,found,right)&&found==actor);CHECK(!WalkTarget(memory,1,found,right));
  blocked.insert(parts&~0xFFFu);CHECK(!WalkTarget(memory,0,found,right));blocked.clear();
 }
 // Walk, jump and derived vampire jump share verified original look callers.
 for(uint32_t r:{0x421FE0u,0x420E50u,0x4223A8u})for(unsigned top=0;top<8;top++){
  Reset(r);controls.aim_deadzone[0]=top%2?0:50;Frame(20,-30);Yaw(-1,top);Pitch(-1.5,top);
  Prepare(0,top);NoChange(0);Prepare(1,top);CHECK(!Center());NoChange(1);
 }
 Reset();Frame(-100,100);Yaw(5,7,179,4);Pitch(5,6,79,4); // Original tail, separately tested, clamps this pitch to80.
 Frame(INT32_MAX,INT32_MIN);Yaw(-double(INT32_MAX)*.05,3);Pitch(double(INT32_MIN)*.05,2);
 Reset();memory[owner+0x139]=1;Frame(4,20);Yaw(-.2);Pitch(-1);
 // Y must come from the yaw-latched generation even if Swap publishes between the pair.
 Reset();Frame(20,40);Yaw(-1);auto generation=input::GetMouseSnapshot().generation;Frame(60,80);
 Pitch(2);CHECK(g_mouse_pair.sample.generation==generation);Yaw(-3);Pitch(4);
 // Nonlocal calls do not consume or invalidate pending local input.
 Reset();Frame(20,40);uint32_t local=owner;owner=0x2200;Target();W(owner+0x30,0x800C);
 Prepare(0);NoChange(0);owner=local;Target();Yaw(-1);Pitch(2);
 // A second local identity cannot reuse the old counts, even in the same generation.
 Reset();Frame(20,40);Yaw(-1);owner=0x2200;Target();Prepare(0);NoChange(0);Prepare(1);CHECK(!Center());NoChange(1);
 Frame(20,40);Yaw(-1);Pitch(2);
 // State/route transitions discard their current generation, then support the next observed route.
 route=0x420E50;state=0x1200;Target();Prepare(0);NoChange(0);Frame(20,40);Yaw(-1);Pitch(2);
 // Focus between axes drops Y; reacquisition cannot replay queued counts.
 Reset();Frame(20,40);Yaw(-1);input::SetActive(false);Prepare(1);CHECK(!Center());NoChange(1);
 input::Mouse(100,100);input::SetActive(true);Frame(100,100);Prepare(0);NoChange(0);Frame(20,40);Yaw(-1);Pitch(2);
 // A long idle gap drops current counts. A two-generation simulation interval is allowed.
 Reset();Frame(20,40,300000);Prepare(0);NoChange(0);Frame(1,2);Frame(20,40);Yaw(-1.05);Pitch(2.1);
 Frame(3,4);Frame(5,6);Frame(7,8);Yaw(-.75);Pitch(.9);
 Frame(500,-600);Frame(-500,600);Yaw(0);Pitch(0);
 Frame(INT32_MAX,INT32_MIN);Frame(INT32_MAX,INT32_MIN);Frame(INT32_MAX,INT32_MIN);
 Yaw(-3*double(INT32_MAX)*.05);Pitch(3*double(INT32_MIN)*.05);
 for(float dt:{.008f,.016f,.033f,.1f}){Reset();dt_seconds=dt;Frame(20,40);Yaw(-1);Pitch(2);}
 // Rejected local updates advance both cumulative baselines; re-enabling has no burst.
 Reset();memory[0x3121]=1;
 for(unsigned i=0;i<5;i++){Frame(1000,2000);Prepare(0);NoChange(0);}
 memory[0x3121]=0;Frame(20,40);Yaw(-1);Pitch(2);
 // Controller-disabled, unobserved route, original gate, and dt errors have no context/guest writes.
 for(unsigned bad=0;bad<10;bad++){
  Reset(bad==8||bad==9?0x420E50:0x421FE0);Frame(20,40);Prepare(0);
  if(bad==0)memory[0x3120]=0;if(bad==1)memory[0x3121]=1;if(bad==2)W(state,0x420BE8);
  if(bad==3)W(0x42A4,0);if(bad==4)F(c.ebp+8,0);if(bad==5)F(c.ebp+8,-1);
  if(bad==6)F(c.ebp+8,std::numeric_limits<float>::quiet_NaN());if(bad==7)F(c.ebp+8,1);
  if(bad==8)W(state+0x7C,0x2200);if(bad==9)memory[0x410C]=1;NoChange(0);
 }
 // Invalid/uncommitted/wrapping addresses and invalid arithmetic never cause unchecked writes.
 Reset();Frame(20,40);Prepare(0);c.ebx=0xFFFFFFC4;NoChange(0);
 Reset();Frame(20,40);Prepare(0);blocked.insert(0x2000);NoChange(0);
 Reset();Frame(20,40);Prepare(0);c.top=8;NoChange(0);
 Reset();Frame(20,40);Prepare(0);c.st[c.top]=std::numeric_limits<double>::quiet_NaN();NoChange(0);
 Reset();Frame(20,40);Yaw(-1);Prepare(1);CHECK(Center());c.ebp=0xFFFFFFF8;NoChange(1);
 Reset();Frame(20,40);Yaw(-1);Prepare(1);CHECK(Center());blocked.insert(0x5000);NoChange(1);
 Reset();dt_seconds=1e-40f;Frame(20,40);Prepare(0);NoChange(0);Prepare(1);CHECK(!Center());NoChange(1);
 // A missing pre-centering call must not inject Y after the original center path already ran.
 Reset();Frame(20,40);Yaw(-1);Prepare(1);NoChange(1);
 // Missing or reversed pair cannot consume Y; unsupported hooks do not change context.
 Reset();Frame(20,40);Prepare(1);CHECK(!Center());NoChange(1);Yaw(-1);Pitch(2);
 Reset();Frame(20,40);Yaw(-1);Prepare(1);W(c.ebp,0x6100);F(0x6108,.02f);CHECK(!Center());NoChange(1);
 // Zoom follows the equipped weapon's event flag, never a held key or a
 // similarly shaped component on the player. Solo/co-op category indices differ.
 for(uint32_t r:{0x421FE0u,0x420E50u,0x4223A8u})for(unsigned slot:{7u,9u})
 for(uint32_t type:{0x418390u,0x417E90u,0x417F78u,0x418098u,0x418150u,0x418208u}){
  Reset(r);controls.zoom_sensitivity_percent=25;W(owner+0xC,0x9000);ZoomInventory(0x9000,type,slot);
  Frame(20,40);Yaw(-1);Pitch(2);
  memory[zoom_component+0x23C]=1;Frame(20,40);Yaw(-.25);
  memory[zoom_component+0x23C]=0;controls.zoom_sensitivity_percent=200;Pitch(.5); // Pair latches both.
  Frame(20,40);Yaw(-1);Pitch(2);
  memory[zoom_component+0x23C]=1;Frame(20,40);Yaw(-2);Pitch(4);
 }
 for(unsigned bad=0;bad<13;bad++){
  Reset();controls.zoom_sensitivity_percent=25;W(owner+0xC,0x9000);ZoomInventory(0x9000);
  memory[zoom_component+0x23C]=1;
  if(bad==0)W(zoom_inventory+0xC,0x9100);if(bad==1)W(zoom_component+0xC,0x9100);
  if(bad==2)blocked.insert(zoom_component);if(bad==3)memory[zoom_component+0x23C]=2;
  if(bad==4)W(zoom_inventory+0x78,0);if(bad==5)W(zoom_categories,0xFFFFFFFF);
  if(bad==6)W(zoom_categories,18);if(bad==7)W(zoom_slot+0xC,0);
  if(bad==8)W(zoom_component,0xDEADBEEF);if(bad==9)W(zoom_inventory+0x8C,0xFFFFFFFE);
  if(bad==10){W(zoom_weapon+0x60,2);W(zoom_weapon_parts+12,zoom_component);}
  if(bad==11)W(zoom_slot,0xDEADBEEF);
  if(bad==12){ // The old fictional player-owned WeaponComponent must not enable zoom.
   W(zoom_parts+12,zoom_component);W(0x9060,2);W(zoom_component+0xC,0x9000);W(zoom_slot+0xC,0);
  }
  Frame(20,40);Yaw(-1);Pitch(2);
 }
 // Equal zoom100 preserves small target motion near the crosshair, not cm/360.
 // The actual rendered angle includes intermediate zoom frames; aspect and the
 // user's view-window FOV scale cancel from the zoom/unzoom projection ratio.
 for(uint32_t r:{0x421FE0u,0x420E50u,0x4223A8u})for(float normal:{50.f,70.f,100.f})
 for(float fraction:{1.f,.75f,.5f,.25f})for(unsigned percent:{25u,100u,200u}){
  Reset(r);W(owner+0xC,0x9000);ZoomInventory(0x9000);ZoomCamera(0x9000,normal,normal*fraction);
  memory[zoom_component+0x23C]=1;controls.zoom_sensitivity_percent=percent;
  double ratio=std::tan(normal*fraction*.008726646259971648)/std::tan(normal*.008726646259971648);
  for(float scale:{.5f,1.f,2.f})for(float aspect:{4.f/3,16.f/9,32.f/9}){
   F(zoom_output+0x40,aspect);F(zoom_output+0x48,scale);
   Frame(20,40);Yaw(-ratio*percent/100.0);Pitch(2*ratio*percent/100.0);
   double base_view=std::tan(normal*.008726646259971648)*scale/aspect;
   double zoom_view=std::tan(normal*fraction*.008726646259971648)*scale/aspect;
   CHECK(Near(ratio/zoom_view,1/base_view));
  }
 }
 // Geometry compensation follows the camera back out after the weapon's zoom
 // flag clears, and a camera/setting change cannot split one yaw/pitch pair.
 Reset();W(owner+0xC,0x9000);ZoomInventory(0x9000);ZoomCamera(0x9000);
 const double ratio=std::tan(35*.008726646259971648)/std::tan(70*.008726646259971648);
 Frame(20,40);Yaw(-ratio);F(zoom_output+0x44,70);controls.zoom_sensitivity_percent=25;Pitch(2*ratio);
 Frame(20,40);Yaw(-1);Pitch(2);
 Reset();ZoomCamera(0x9000,70,35);ZoomCamera(0x9500,70,17.5f,0x20000);
 const double stronger=std::tan(17.5*.008726646259971648)/std::tan(70*.008726646259971648);
 CHECK(Near(ZoomSensitivity(memory,0x9000,100),100*ratio));
 CHECK(Near(ZoomSensitivity(memory,0x9500,100),100*stronger));
 F(zoom_output+0x44,70);CHECK(ZoomSensitivity(memory,0x9000,100)==100);
 CHECK(Near(ZoomSensitivity(memory,0x9500,100),100*stronger));
 for(unsigned bad=0;bad<16;bad++){
  Reset();W(owner+0xC,0x9000);ZoomInventory(0x9000);ZoomCamera(0x9000);
  if(bad==0)W(zoom_camera_component+0xC,0x9100);if(bad==1)W(zoom_personal,0xDEADBEEF);
  if(bad==2)W(zoom_personal+0x18C,0x9100);if(bad==3)W(zoom_stack+4,0);
  if(bad==4)W(zoom_stack+4,65);if(bad==5)W(zoom_stack+8,0xFFFFFFFE);
  if(bad==6)W(zoom_camera_list,zoom_personal+4);if(bad==7)W(zoom_output,0xDEADBEEF);
  if(bad==8)F(zoom_personal+0x16C,0);if(bad==9)F(zoom_personal+0x16C,180);
  if(bad==10)F(zoom_output+0x44,std::numeric_limits<float>::quiet_NaN());
  if(bad==11)F(zoom_output+0x44,0);if(bad==12)F(zoom_output+0x44,100);
  if(bad==13)blocked.insert(zoom_output);if(bad==14)W(zoom_camera_component+0x80,0);
  if(bad==15){W(0x9060,3);W(zoom_parts+20,zoom_camera_component);}
  Frame(20,40);Yaw(-1);Pitch(2);
 }
 // Settings use synchronized snapshots and callbacks, not mutable GameInfo pointers.
 Reset();app::kGame.init();Frame();Frame(8,-4);CHECK(!input::Poll(0).rx&&!input::Poll(0).ry);
 Yaw(-.4);Pitch(-.2);
 CHECK(app::kGame.options.empty()&&app::kGame.load&&app::kGame.save);
 app::kGame.load(memory);app::kGame.save(memory);
 CHECK(controls_load_table==memory&&audio_load_table==memory&&view_load_table==memory&&controls_save_table==memory&&audio_save_table==memory&&view_save_table==memory);
 CHECK(app::kGame.message==DarkwatchOnlineMessage);
 // Each latched pair retains one sensitivity even if the UI changes settings between axes.
 Reset();Frame(20,40);Yaw(-1);controls.mouse_millidegrees=100;Pitch(2);
 Frame(20,40);Yaw(-2);Pitch(4);
 // Aim options are independent from direct mouse, target contents, and pending raw motion.
 for(uint32_t r:{0x421FE0u,0x420E50u,0x4223A8u})for(unsigned top=0;top<8;top++){
  Reset(r);controls.aim_assistance=false;controls.aim_centering=false;
  for(unsigned axis=0;axis<2;axis++){
   Prepare(axis,top);auto saved=c;std::memcpy(before,memory,sizeof(memory));
   CHECK(axis?DarkwatchSkipPitchAssistance(c,memory):DarkwatchSkipYawAssistance(c,memory));
   CHECK(!std::memcmp(&saved,&c,sizeof(c))&&!std::memcmp(before,memory,sizeof(memory)));
   ++cases;
  }
  Prepare(1,top);CHECK(Center());
  controls.aim_assistance=true;CHECK(!DarkwatchSkipPitchAssistance(c,memory));CHECK(Center());
  controls.aim_assistance=false;controls.aim_centering=true;CHECK(!Center());CHECK(DarkwatchSkipPitchAssistance(c,memory));
 }
 // F1/native input inactivity does not silently re-enable assistance for a physical controller.
 Reset();controls.aim_assistance=controls.aim_centering=false;input::SetActive(false);
 Prepare(0);CHECK(DarkwatchSkipYawAssistance(c,memory));NoChange(0);
 Prepare(1);CHECK(DarkwatchSkipPitchAssistance(c,memory));CHECK(Center());NoChange(1);
 // No assistance or centering override for unknown/nonlocal/unreadable original updates.
 for(unsigned bad=0;bad<11;bad++){
  Reset(bad==8||bad==9?0x420E50:0x421FE0);
  controls.aim_assistance=controls.aim_centering=false;
  Prepare(1);
  if(bad==0)memory[0x3120]=0;if(bad==1)memory[0x3121]=1;if(bad==2)W(state,0x420BE8);
  if(bad==3)W(0x42A4,0);if(bad==4)F(0x6008,0);if(bad==5)W(owner+0x30,0x800C);
  if(bad==6)F(0x6008,std::numeric_limits<float>::quiet_NaN());if(bad==7)blocked.insert(0x2000);
  if(bad==8)W(state+0x7C,0x2200);if(bad==9)memory[0x410C]=1;
  if(bad==10)c.esi=0xFFFFFFC4;
  auto saved=c;std::memcpy(before,memory,sizeof(memory));CHECK(!DarkwatchSkipPitchAssistance(c,memory));CHECK(!Center());
  CHECK(!std::memcmp(&saved,&c,sizeof(c))&&!std::memcmp(before,memory,sizeof(memory)));++cases;
 }
 // The original gate belongs to the referenced object, not nearby wrapper data.
 for(uint32_t r:{0x421FE0u,0x420E50u,0x4223A8u})for(float unrelated:{0.f,.05f,.1f}){
  Reset(r);F(0x40A4,unrelated);Frame(20,40);Yaw(-1);Pitch(2);
  controls.aim_assistance=controls.aim_centering=false;
  Prepare(0);CHECK(DarkwatchSkipYawAssistance(c,memory));
  Prepare(1);CHECK(DarkwatchSkipPitchAssistance(c,memory));CHECK(Center());
 }
 // The derived vampire jump retains the same owner/mode/caller gates as base jump.
 for(unsigned bad=0;bad<4;bad++){
  Reset(0x4223A8);Frame(20,40);Prepare(0);
  if(bad==0)W(state+0x7C,0x2200);if(bad==1)memory[0x410C]=1;
  if(bad==2)W(c.ebp+4,0xA84A1);if(bad==3)W(0x42A4,0);NoChange(0);
  Prepare(1);if(bad==2)W(c.ebp+4,0xA84B0);CHECK(!Center());NoChange(1);
  controls.aim_assistance=controls.aim_centering=false;
  CHECK(!DarkwatchSkipPitchAssistance(c,memory));CHECK(!Center());
 }
 // Nonzero wrapper data cannot enable a closed or unreadable original gate.
 for(unsigned bad=0;bad<5;bad++){
  Reset();F(0x40A4,.1f);
  if(bad==0)W(0x42A4,0);if(bad==1)W(owner+0xF4,0);if(bad==2)W(0x4000,0);
  if(bad==3)W(0x4000,0xFFFFFF80);if(bad==4){W(0x4000,0x9000);blocked.insert(0x9000);}
  Frame(20,40);Prepare(0);NoChange(0);Prepare(1);CHECK(!Center());NoChange(1);
  controls.aim_assistance=controls.aim_centering=false;
  CHECK(!DarkwatchSkipPitchAssistance(c,memory));CHECK(!Center());
 }
 // Bounded real generation/cause logs remain available after startup.
 Reset();for(unsigned i=0;i<400;i++){Frame(1,1,20000);Yaw(-.05);Pitch(.05);}
 CHECK(g_mouse_logs<=256);if(diag::Perf()){
  bool witnessed=false;for(const auto& s:messages)if(s.find("direct mouse:")!=std::string::npos&&s.find("reason=applied")!=std::string::npos&&s.find("generation=")!=std::string::npos)witnessed=true;
  CHECK(witnessed&&g_mouse_logs>32);
 }
 std::printf("actual raw input and direct mouse hooks: %u cases passed\n",cases);
}
'''


def frontend_fixture(folder):
    # Aiming does not initialize the settings artwork; test that UI separately.
    (folder / "common").mkdir(exist_ok=True)
    (folder / "common/online_notifications.h").write_text(r"""#pragma once
#include <cstdint>
namespace input { struct Pad; }
inline bool DarkwatchOnlineGuideOpen(){return false;}
inline void DarkwatchOnlineWindow(void*){}
inline void DarkwatchOnlineFinalize(){}
inline bool DarkwatchOnlineMessage(void*,uint32_t,uintptr_t,intptr_t,intptr_t*){return false;}
inline bool DarkwatchOnlinePad(int,input::Pad&){return false;}
inline void DarkwatchOnlineNotificationsDraw(){}
inline void DarkwatchOnlineMenuDraw(){}
""")
    (folder / "common/settings_skin.h").write_text(
        "#pragma once\nnamespace darkwatch::skin { inline void Finalize() {} }\n")
    (folder / "common/character_preview.h").write_text(
        "#pragma once\nnamespace darkwatch::preview { inline bool Finalize() { return true; } }\n")


class DirectMouseTests(unittest.TestCase):

    def test_actual_input_and_hooks(self):
        compiler = shutil.which("clang++")
        if not compiler:
            self.skipTest("clang++ required")
        with tempfile.TemporaryDirectory(prefix="xbexbe-direct-mouse-", dir=ROOT / "build") as temp:
            folder = Path(temp)
            frontend_fixture(folder)
            (folder / "SDL3").mkdir()
            (folder / "SDL3/SDL.h").write_text(SDL)
            source, exe = folder / "test.cpp", folder / "test.exe"
            source.write_text(FIXTURE)
            built = subprocess.run([compiler, "-std=c++20", "-march=x86-64-v2", "-O1", "-fuse-ld=lld",
                                    "-I", str(folder), "-I", str(ROOT / "xbexbe/src/common"), "-I", str(ROOT / "xbexbe/src"), "-I", str(SDK),
                                    str(source), str(SDK / "gpu/shaders.cpp"), str(ROOT / "xbexbe/src/common/render_shaders.cpp"),
                                    "-o", str(exe), "-luser32"], capture_output=True, text=True, timeout=60)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            for perf in (False, True):
                env = os.environ.copy()
                env.pop("XBE_PERF", None)
                if perf:
                    env["XBE_PERF"] = "1"
                ran = subprocess.run([str(exe)], env=env, capture_output=True, text=True, timeout=30)
                self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
                self.assertIn("actual raw input and direct mouse hooks:", ran.stdout)


if __name__ == "__main__":
    unittest.main()
