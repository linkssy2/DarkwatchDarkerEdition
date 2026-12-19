"""Exercise the actual reticle and solo HP hooks against controlled guest callbacks."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
DRIVER = r'''
#include "hit_marker.cpp"
#include "kernel/kernel.h"
#include "honest_crosshair.h"
#include <cassert>
static unsigned char data[0x500000];
uint8_t* kernel::g_base = data;
bool mem::IsCommitted(uint32_t p){return p<sizeof(data);}
static bool controller=false;
input::MouseSnapshot input::GetMouseSnapshot(){MouseSnapshot m{};m.active=true;return m;}
input::DeviceSnapshot input::GetLastDevice(){DeviceSnapshot d{};d.controller=controller;return d;}
static darkwatch::ControlsSettings controls;
darkwatch::ControlsSettings darkwatch::ControlsSnapshot(){return controls;}
static unsigned gun=0x30000, hit=0x22000;
uint32_t DarkwatchMouseWeapon(const uint8_t*,uint32_t actor){return actor==0x21000?gun:0;}
static void F(uint32_t a,float v){std::memcpy(data+a,&v,4);}
static float value(uint32_t a){float v;std::memcpy(&v,data+a,4);return v;}
uint32_t kernel::CallGuest(X86Context& c,uint32_t fn,const uint32_t* a,size_t){
 using namespace kernel;
 if(fn==0x1C2EE){W32(c.ecx+4,0x1B0);return 0;}
 if(fn==0x216560){
  switch(R32(a[0]+4)){
   case 0x1B0:F(a[0]+0x14,1);break;
   case 0xBC:break;
   case 0x168:assert(c.ecx==gun);W32(a[0]+8,gun+0x1000);break;
   default:assert(false);
  }return 0;
 }
 if(fn==0x228EF){assert(a[0]==0x21000);return 17;}
 assert(fn==0x1DF12B&&a[11]==17&&value(a[1])==value(gun+0x1190));
 W32(0x4B4A24,99);W32(a[8],hit);return hit!=0;
}
int main(){
 using kernel::W32;
 X86Context c{};c.esp=0x400000;c.ebp=0x410000;c.esi=0x11000;
 W32(c.esi,0x427740);W32(c.esi+0x74,0x12000);W32(c.esi+0x54,0x21000);
 W32(c.esi+0x114,2);W32(c.esi+0x118,1);W32(0x12074,1);W32(0x4B4A24,7);
 W32(0x22090,0x40);W32(0x22050,0x23000);std::strcpy((char*)data+0x23002,"Reaper");
 F(gun+0x1190,125);DarkwatchHonestCrosshair(c,data);assert(Read(data,0x12074)==2&&Read(data,0x4B4A24)==7);
 gun+=0x4000;F(gun+0x1190,55);hit=0;controller=true;
 DarkwatchHonestCrosshair(c,data);assert(Read(data,0x12074)==2);
 controller=false;DarkwatchHonestCrosshair(c,data);assert(Read(data,0x12074)==1);
 W32(0x4AC9A0,0x50000);W32(0x50044,1);W32(0x5004C,1);W32(0x50050,1);W32(0x50054,0x51000);
 W32(0x51118,0x21000);W32(0x51128,1);
 c.esi=0x60000;c.edi=0x61000;W32(c.esi,0x422674);W32(c.esi+12,0x22000);
 W32(c.edi+8,0x21000);F(c.esi+0x9C,80);F(c.ebp+8,3);
 DarkwatchDamageEvent(c,data);assert(!g_last_hit_us.load());
 controls.hit_marker=true;DarkwatchDamageEvent(c,data);assert(g_last_hit_us.load());
 g_last_hit_us=0;F(c.ebp+8,0);DarkwatchDamageEvent(c,data);assert(!g_last_hit_us.load());
 F(c.ebp+8,3);W32(0x5000C,1);DarkwatchDamageEvent(c,data);assert(!g_last_hit_us.load());
 W32(0x5000C,0);W32(0x22090,0x42);DarkwatchDamageEvent(c,data);assert(!g_last_hit_us.load());
 W32(0x22090,0x40);std::strcpy((char*)data+0x23002,"Civilian");
 DarkwatchDamageEvent(c,data);assert(!g_last_hit_us.load());
}
'''

class Feedback(unittest.TestCase):
    def test_mouse_ray_and_solo_damage(self):
        compiler = shutil.which("clang++")
        if not compiler:
            self.skipTest("clang++ required")
        with tempfile.TemporaryDirectory(dir=ROOT/"build") as folder:
            src, exe = Path(folder)/"test.cpp", Path(folder)/"test.exe"
            src.write_text(DRIVER)
            common = ROOT/"xbexbe/src/common"
            ui = ROOT/"build/xbexbe/_deps/imgui-src"
            command = [compiler, "-std=c++20", "-O1", "-fuse-ld=lld", "-I", ROOT/"third_party/XboxXBERecomp/runtime",
                       "-I", common, "-I", ui, src, common/"honest_crosshair.cpp", "-o", exe]
            command.extend(ui/name for name in ("imgui.cpp","imgui_draw.cpp","imgui_tables.cpp","imgui_widgets.cpp"))
            subprocess.run(command, check=True, timeout=120)
            subprocess.run([exe], check=True, timeout=15)

