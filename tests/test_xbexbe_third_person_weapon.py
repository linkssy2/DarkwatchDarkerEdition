"""Draw-local mechanical reload translation using the original skin producer."""
import hashlib
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

from local_disc import XBE_SHA256, xbe_bytes
from test_xbexbe_io_apc import function
from local_disc import ROOT, SDK
from local_disc import RANGES


@unittest.skipUnless((ROOT / "game_files/default.xbe").is_file(), "Local disc extraction required")
class ThirdPersonWeaponTests(unittest.TestCase):
    def test_native_palette_and_view_restoration(self):
        compiler = shutil.which('clang++')
        if not compiler:
            self.skipTest('clang++ required')
        image = (ROOT/'game_files/default.xbe').read_bytes()
        self.assertEqual(hashlib.sha256(image).hexdigest(), XBE_SHA256)
        native = []
        for start, end, digest in RANGES:
            self.assertEqual(hashlib.sha256(xbe_bytes(image,start,end-start)).hexdigest(),digest)
            for path in (ROOT/'xbexbe/generated/game').glob('x86_recomp.*.cpp'):
                text=path.read_text();marker=f'X86_FUNC(__imp__sub_{start:08X}) {{'
                if marker in text:
                    body=function(text,marker)
                    body=body.replace('__imp__sub_', 'native_' if start==0x260D40 else 'sub_')
                    native.append(body);break
            else:self.fail(f'Missing native {start:X}')
        source=r'''
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cmath>
#include "cpu/x86_ops.h"
#include "third_person_weapon.cpp"
bool DarkwatchEjectedClipSkinPalette(X86Context&,uint8_t*){return false;}
void DarkwatchRefreshSecondarySkin(uint8_t*,uint32_t){}
static uint32_t first_body=0;
uint32_t DarkwatchFirstPersonBodyHierarchy(const uint8_t*){return first_body;}
bool DarkwatchFirstPersonBodyFrame(const uint8_t*,uint32_t h,DarkwatchFirstPersonFrame& frame){
 frame={{.2f,0,.2f},{0,1,0},{0,0,1},((uint64_t(1)<<24)-1)&~((uint64_t(1)<<7)-1),(uint64_t(3)<<10)};
 return h && h==first_body;
}

static uint64_t death_head=0;
uint64_t DarkwatchDeathHeadMask(const uint8_t*,uint32_t){return death_head;}
#define CHECK(x) do{if(!(x)){std::fprintf(stderr,"line%d: %s\n",__LINE__,#x);std::exit(90);}}while(0)
alignas(64) static uint8_t memory[0x500000];
namespace kernel { uint8_t* g_base=memory; }
static uint32_t blocked=~0u;
bool mem::IsCommitted(uint32_t a){return a<sizeof(memory)&&a!=blocked;}
[[noreturn]] void x86_trap(X86Context&,uint32_t,const char*){CHECK(false);std::abort();}
uint32_t x86_mmio_read32(X86Context&,uint32_t){CHECK(false);return 0;}
static uint32_t R(uint32_t a){uint32_t v;std::memcpy(&v,memory+a,4);return v;}
static void W(uint32_t a,uint32_t v){std::memcpy(memory+a,&v,4);}
static void WF(uint32_t a,float v){std::memcpy(memory+a,&v,4);}
static void W16(uint32_t a,uint16_t v){std::memcpy(memory+a,&v,2);}
static void Token(uint32_t at,uint32_t storage,const char* text){W(at,storage);std::strcpy((char*)memory+storage+2,text);}
static void Identity(uint32_t at){std::memset(memory+at,0,64);WF(at,1);WF(at+20,1);WF(at+40,1);}
X86_EXTERN_FUNC(sub_00260CD0); X86_EXTERN_FUNC(sub_0010BB90); X86_EXTERN_FUNC(sub_002F77C0);
X86_EXTERN_FUNC(native_00260D40);
static bool rotated_receiver=false;
X86_FUNC(sub_0010D1E0){ctx.eax=R(ctx.esp+4)+16;ctx.esp+=4;}
X86_FUNC(sub_0010BF30){auto out=R(ctx.esp+4);Identity(out);
 // Controlled RenderWare atomic-world inverse, independent of pose output.
 if(rotated_receiver){WF(out,0);WF(out+8,-1);WF(out+32,1);WF(out+40,0);WF(out+48,-10);WF(out+52,-20);WF(out+56,-30);}
 ctx.eax=out;ctx.esp+=4;}
'''+'\n'.join(native)+r'''
static unsigned calls=0;
static bool guard_probe=false;
static std::array<uint8_t,512> guard_pose;
X86_FUNC(__imp__sub_00260D40){
 ++calls;
 if(guard_probe){CHECK(!std::memcmp(guard_pose.data(),memory+0x10C000,512));ctx.esp+=4;return;}
 native_00260D40(ctx,base);
}
static constexpr uint32_t stack=0x480000, output=0x470000,game=0x10000,records=0x11000;
static constexpr uint32_t atomic=0x30000,skin=0x32000,inverse=0x34000,frame=0x38000;
static constexpr uint32_t a=0x100000,inv=0x102000,weapon=0x104000,anim=0x106000,controller=0x108000;
static constexpr uint32_t hierarchy=0x10A000,matrices=0x10C000,pose=0x10E000,slot=0x110000;
static constexpr uint32_t blend=0x112000,group=0x114000,rows=0x116000,clip_clock=0x118000;
static void Setup(unsigned which,unsigned player,unsigned flags,bool rotated=false){
 std::memset(memory,0,sizeof(memory));calls=0;blocked=~0u;kernel::g_base=memory;guard_probe=false;
 rotated_receiver=rotated;
 const auto& part=parts[which];
 W(0x4AC9A0,game);W(game+0x44,2);W16(game+0x50,2);W(game+0x54,records);
 for(unsigned p=0;p<2;++p){W(records+p*0x130+0x10C,p);W(records+p*0x130+0x118,p==player?a:0x150000);}
 W16(a+0x60,1);W(a+0x64,0x120000);W(0x120004,inv);W(inv,0x41F29C);W(inv+12,a);
 W16(inv+0x78,1);W(inv+0x7C,0x121000);W(0x121000,0);W16(inv+0x88,1);W(inv+0x8C,0x122000);W(0x122000,slot);
 W(slot,0x41F570);Token(slot+4,0x123000,"loc_RightHand");W(slot+8,inv);W(slot+12,weapon);W(slot+0x1C,a);
 Token(weapon+0x50,0x124000,part.weapon);W16(weapon+0x60,1);W(weapon+0x64,0x125000);W(0x125004,anim);
 W(anim,0x41D258);W(anim+12,weapon);W(anim+0x34,pose);W(anim+0x60,controller);W(pose+0x10,hierarchy);
 W(controller+0x58,pose);W(controller+0x88,weapon);W(controller+0xE4,controller);W(controller+0xE0,blend);
 W16(controller+0x28,1);W(controller+0x2C,group);W(group+12,controller);W(group+0x14,0x126000);
 W16(0x126000,1);W(0x126004,rows);Token(rows+0x70,0x127000,"RELOAD");W(rows+0x6C,4000003);
 W(blend+0x10,4000003);W(blend+0x20,clip_clock);WF(blend,1);
 W(0x4BA834,0x80);W(atomic+0x80,hierarchy);W(atomic+4,frame);Identity(frame+16);
 W(hierarchy,flags);W(hierarchy+4,part.bones);W(hierarchy+8,matrices);W(skin+12,inverse);W(skin+0x81C,part.bones);
 for(unsigned b=0;b<part.bones;++b){Identity(matrices+b*64);Identity(inverse+b*64);W(skin+0x1C+b*4,b);}
 // Root rotates local +X into world +Z. RenderWare padding is deliberately nonzero.
 WF(matrices,0);WF(matrices+8,1);WF(matrices+32,-1);WF(matrices+40,0);
 WF(matrices+48,4);WF(matrices+52,5);WF(matrices+56,6);W(matrices+12,0x20000);
 for(unsigned axis=0;axis<3;++axis){float v=0;std::memcpy(&v,memory+matrices+48+axis*4,4);
  for(unsigned k=0;k<3;++k){float r;std::memcpy(&r,memory+matrices+(k*4+axis)*4,4);v+=part.seat[k]*r;}
  WF(matrices+part.bone*64+48+axis*4,v+float(axis+1)*.4f);
 }
 W(stack,0xCAFEBABE);W(stack+4,output);W(stack+8,atomic);W(stack+12,skin);
}
static std::array<float,96> Draw(){
 std::array<float,96> out{};std::memset(memory+output,0,384);
 X86Context c{};c.esp=stack;c.ebx=11;c.esi=12;c.edi=13;c.ebp=14;
 DarkwatchWeaponSkinPalette(c,memory);
 CHECK(c.esp==stack+4&&c.ebx==11&&c.esi==12&&c.edi==13&&c.ebp==14);
 std::memcpy(out.data(),memory+output,384);return out;
}
int main(){unsigned cases=0;
 {Setup(0,0,0);for(unsigned b=0;b<22;++b){Identity(matrices+b*64);Identity(inverse+b*64);}
  WF(matrices+48,2);WF(matrices+52,3);WF(matrices+56,4);
  WF(inverse+9*64,0);WF(inverse+9*64+4,1);WF(inverse+9*64+16,-1);WF(inverse+9*64+20,0);
  WF(inverse+9*64+48,.5f);WF(inverse+9*64+52,-.1f);WF(inverse+9*64+56,.02f);
  CHECK(SealFirstPersonNeck(memory,matrices,22,skin,uint64_t(3)<<10));
  for(unsigned b:{10u,11u})for(unsigned a=0;a<3;++a){
   float value;std::memcpy(&value,memory+matrices+b*64+48+a*4,4);
   CHECK(std::abs(value-std::array<float,3>{2.1f,3.5f,3.98f}[a])<.00001f);
   for(unsigned col=0;col<3;++col)CHECK(R(matrices+b*64+col*16+a*4)==0);
  }
  std::array<uint8_t,22*64> saved{};std::memcpy(saved.data(),memory+matrices,saved.size());
  std::memset(memory+inverse+9*64,0,64);
  CHECK(!SealFirstPersonNeck(memory,matrices,22,skin,uint64_t(3)<<10));
  CHECK(!std::memcmp(saved.data(),memory+matrices,saved.size()));
 }
 // Yaw alignment keeps animated foot heights and distances, independent of
 // head/aim lean. The root seats behind the unchanged eye in every heading.
 for(float yaw:{0.f,.7f,1.57f,3.14f}){
  Setup(0,0,0);
  const float sn=std::sin(yaw),cs=std::cos(yaw);
  for(unsigned b=0;b<22;++b){Identity(matrices+b*64);WF(matrices+b*64+48,.1f+b*.01f);WF(matrices+b*64+52,1.f-b*.03f);WF(matrices+b*64+56,.05f);}
  WF(matrices+32,sn);WF(matrices+40,cs);WF(matrices,cs);WF(matrices+8,-sn);
  std::array<float,22> heights{};for(unsigned b=0;b<22;++b)std::memcpy(&heights[b],memory+matrices+b*64+52,4);
  DarkwatchFirstPersonFrame frame{{0,1.8f,0},{0,1,0},{0,0,1},0};
  CHECK(AlignFirstPersonBody(memory,matrices,22,frame));
  float root_x,root_z;std::memcpy(&root_x,memory+matrices+48,4);std::memcpy(&root_z,memory+matrices+56,4);
  CHECK(std::abs(root_x)<.00001f&&std::abs(root_z+.3f)<.00001f);
  for(unsigned b=0;b<22;++b){float y;std::memcpy(&y,memory+matrices+b*64+52,4);CHECK(std::abs(y-heights[b])<.00001f);}
 }
 // Trooper F3 213724: pelvis pitch/roll moved the torso into the eye. Removing
 // only the neutral torso becomes upright. Bent legs keep their native height
 // and pitch/roll, otherwise crouch walking rotates them up into the eye.
 for(unsigned bones:{22u,51u})for(float pitch:{-.6f,0.f,.46f})for(float roll:{-.25f,0.f,.25f}){
  Setup(0,0,0);
  const float cp=std::cos(pitch),sp=std::sin(pitch),cr=std::cos(roll),sr=std::sin(roll);
  const float axes[3][3]{{cr,sr,0},{-sr*cp,cr*cp,sp},{sr*sp,-cr*sp,cp}};
  for(unsigned b=0;b<bones;++b){
   Identity(matrices+b*64);
   for(unsigned col=0;col<3;++col)for(unsigned a=0;a<3;++a)WF(matrices+b*64+col*16+a*4,axes[col][a]);
   for(unsigned a=0;a<3;++a)WF(matrices+b*64+48+a*4,(a==1?1.f:0.f)+axes[0][a]*b*.01f+axes[1][a]*b*-.03f);
  }
  DarkwatchFirstPersonFrame frame{{0,1.8f,0},{0,1,0},{0,0,1},0};
  std::array<float,51*16> native_pose{};std::memcpy(native_pose.data(),memory+matrices,bones*64);
  const float heading_length=std::sqrt(axes[2][0]*axes[2][0]+axes[2][2]*axes[2][2]);
  const float sx=axes[2][0]/heading_length,cz=axes[2][2]/heading_length;
  CHECK(AlignFirstPersonBody(memory,matrices,bones,frame));
  for(unsigned b=0;b<bones;++b)for(unsigned a=0;a<3;++a){
   for(unsigned col=0;col<4;++col){
    const float* old=native_pose.data()+b*16+col*4;
    float expected=col==3?(a==1?1.f:a==2?-.3f:0.f):(a==col?1.f:0.f);
    if(b)expected=a==0?old[0]*cz-old[2]*sx:a==1?old[1]:old[0]*sx+old[2]*cz-(col==3?.3f:0.f);
    float v;std::memcpy(&v,memory+matrices+b*64+col*16+a*4,4);CHECK(std::abs(v-expected)<.00001f);
   }
  }
 }
 for(unsigned invalid=0;invalid<4;++invalid){
  Setup(0,0,0);Identity(matrices);
  if(invalid==0)WF(matrices,2.f);
  if(invalid==1)WF(matrices+16,.5f);
  if(invalid==2)WF(matrices,-1.f);
  if(invalid==3)W(matrices+20,0x7FC00000);
  std::array<uint8_t,64> saved{};std::memcpy(saved.data(),memory+matrices,64);
  DarkwatchFirstPersonFrame frame{{0,1.8f,0},{0,1,0},{0,0,1},0};
  CHECK(!AlignFirstPersonBody(memory,matrices,22,frame));CHECK(!std::memcmp(saved.data(),memory+matrices,64));
 }
 for(unsigned bones:{22u,51u})for(unsigned view=0;view<4;++view){
  Setup(0,0,0);W(hierarchy+4,bones);W(skin+0x81C,bones);
  for(unsigned b=0;b<bones;++b){Identity(matrices+b*64);Identity(inverse+b*64);W(skin+0x1C+b*4,b);WF(matrices+b*64+48,float(b));}
  std::array<uint8_t,51*64> saved;std::memcpy(saved.data(),memory+matrices,bones*64);
  X86Context c{};c.esp=stack;native_00260D40(c,memory);
  std::array<uint8_t,51*48> body;std::memcpy(body.data(),memory+output,bones*48);
  first_body=hierarchy;c={};c.esp=stack;DarkwatchWeaponSkinPalette(c,memory);
  CHECK(c.esp==stack+4&&!std::memcmp(saved.data(),memory+matrices,bones*64));
  for(unsigned b=0;b<bones;++b){
   for(unsigned f=0;f<12;++f){
    float original,current;std::memcpy(&original,body.data()+((b>=7&&b<24)?0:b)*48+f*4,4);std::memcpy(&current,memory+output+b*48+f*4,4);
    if((b==10||b==11)&&f!=3&&f!=7&&f!=11)original=0.f;
    const float delta=f==3?.2f:f==11?-.1f:0.f;
    CHECK(std::abs(current-(original+delta))<.00001f);
   }
  }
  std::array<uint8_t,51*48> aligned{};std::memcpy(aligned.data(),memory+output,bones*48);
  WF(matrices+10*64+48,100.f);c={};c.esp=stack;DarkwatchWeaponSkinPalette(c,memory);
  CHECK(!std::memcmp(aligned.data(),memory+output,bones*48)); // head motion cannot drag the body
  std::memcpy(memory+matrices,saved.data(),bones*64);
  // Separate eye/head geometry has no pelvis entry in its draw palette.
  W(skin+0x81C,2);W(skin+0x1C,10);W(skin+0x20,11);
  c={};c.esp=stack;DarkwatchWeaponSkinPalette(c,memory);
  CHECK(!std::memcmp(saved.data(),memory+matrices,bones*64));
  for(unsigned slot=0;slot<2;++slot)for(unsigned f=0;f<12;++f){
   float v;std::memcpy(&v,memory+output+slot*48+f*4,4);
   CHECK(std::abs(v-(f==3?.2f:f==11?-.1f:0.f))<.00001f);
  }
  W(skin+0x81C,bones);W(skin+0x1C,0);W(skin+0x20,1);
  first_body=0;c={};c.esp=stack;DarkwatchWeaponSkinPalette(c,memory);
  CHECK(!std::memcmp(saved.data(),memory+matrices,bones*64));
  CHECK(R(output+7*48)!=0); // another viewport retains the full upper body
  std::array<uint8_t,51*48> full;std::memcpy(full.data(),memory+output,bones*48);
  death_head=(uint64_t(1)<<10)|(uint64_t(1)<<11)|(uint64_t(1)<<(bones-1));
  c={};c.esp=stack;DarkwatchWeaponSkinPalette(c,memory);
  CHECK(!std::memcmp(saved.data(),memory+matrices,bones*64));
  for(unsigned b=0;b<bones;++b){
   if(death_head&(uint64_t(1)<<b)){
    for(unsigned f=0;f<12;++f)CHECK(R(output+b*48+f*4)==(f==3?std::bit_cast<uint32_t>(9.f):0));
   }else CHECK(!std::memcmp(full.data()+b*48,memory+output+b*48,48));
  }
  death_head=0;c={};c.esp=stack;DarkwatchWeaponSkinPalette(c,memory);
  CHECK(!std::memcmp(full.data(),memory+output,bones*48));
 }

 for(unsigned which=0;which<3;++which)for(unsigned p=0;p<2;++p)for(unsigned flags:{0u,0x4000u})for(bool rotated:{false,true}){
  Setup(which,p,flags,rotated);auto& part=parts[which];std::array<uint8_t,512> saved;std::memcpy(saved.data(),memory+matrices,512);
  const auto compact=Draw();CHECK(!std::memcmp(saved.data(),memory+matrices,512));
  CHECK(compact==Draw());CHECK(!std::memcmp(saved.data(),memory+matrices,512));
  W(inv+0x64,1);const auto original=Draw();CHECK(!std::memcmp(saved.data(),memory+matrices,512));
  for(unsigned b=0;b<part.bones;++b)for(unsigned k=0;k<12;++k){
   const float delta=compact[b*12+k]-original[b*12+k];
   float expected=0;
   if(b==part.bone&&(k==3||k==7||k==11)){
    const unsigned axis=(k-3)/4;
    const float direction[3]{3,2,-1};
    expected=-(1-part.scale)*(rotated&&!flags?direction[axis]:float(axis+1))*.4f;
   }
   CHECK(std::abs(delta-expected)<.00001f);
  }
  W(inv+0x64,0);CHECK(compact==Draw());
  for(unsigned invalid=0;invalid<11;++invalid){
   Setup(which,p,flags,rotated);
   switch(invalid){case 0:W(inv+0x64,1);break;case 1:W(slot+0x1C,0x150000);break;
    case 2:W(anim+12,a);break;case 3:W(controller+0x88,a);break;case 4:W(controller+0x58,0);break;
    case 5:Token(rows+0x70,0x127000,"SHOOT");break;case 6:WF(blend,0);break;case 7:W(blend+0x10,1);break;
    case 8:W(records+0x130+0x10C,0);break;case 9:W(pose,1);break;case 10:W(atomic+0x80,hierarchy+0x400);W(hierarchy+0x400,flags);W(hierarchy+0x404,part.bones);W(hierarchy+0x408,matrices);break;}
   const auto unchanged=Draw();CHECK(unchanged==original);++cases;
  }
 }
 // Malformed native inputs still reach their original function once, but must
 // not be borrowed or rewritten by this hook. The native boundary is observed
 // here rather than executing it against deliberately invalid memory.
 for(unsigned invalid=0;invalid<6;++invalid){
  Setup(0,0,0);
  switch(invalid){case 0:W(matrices,0x7FC00000);break;
   case 1:W(matrices+64+48,0x7F800000);break;
   case 2:W(stack+4,matrices+64);break;
   case 3:W(hierarchy,2);break;
   case 4:blocked=matrices;break;
   case 5:kernel::g_base=nullptr;break;}
  std::memcpy(guard_pose.data(),memory+matrices,512);guard_probe=true;
  Draw();CHECK(calls==1);CHECK(!std::memcmp(guard_pose.data(),memory+matrices,512));
 }
 std::printf("%u negative ownership/action cases, 6 malformed passthrough guards and 24 native two-view palette cases passed\n",cases);
}
'''
        with tempfile.TemporaryDirectory(prefix='third-person-weapon-',dir=ROOT/'build') as tmp:
            cpp=Path(tmp)/'test.cpp';exe=Path(tmp)/'test.exe';cpp.write_text(source)
            run=subprocess.run([compiler,'-std=c++20','-O2','-msse4.1','-fuse-ld=lld','-I'+str(SDK),
                                '-I'+str(ROOT/'xbexbe/src/common'),str(cpp),'-o',str(exe)],capture_output=True,text=True)
            self.assertEqual(run.returncode,0,run.stdout+run.stderr)
            run=subprocess.run([str(exe)],capture_output=True,text=True)
            self.assertEqual(run.returncode,0,run.stdout+run.stderr)
            print(run.stdout.strip())
