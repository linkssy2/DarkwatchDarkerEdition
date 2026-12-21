"""Bullet impacts use the native actor-hit path and borrowed transient handles."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class BloodImpacts(unittest.TestCase):

    def test_emission(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'build') as td:
            src=Path(td)/'test.cpp'
            src.write_text(FIXTURE)
            exe=src.with_suffix('.exe')
            subprocess.run([shutil.which('clang++'),'-std=c++20','-O1','-fuse-ld=lld',
                '-I',str(ROOT/'third_party/XboxXBERecomp/runtime'),'-I',str(ROOT/'xbexbe/src/common'),
                str(src),'-o',str(exe)],check=True)
            subprocess.run([str(exe)],timeout=15,check=True)

FIXTURE=r"""
#include "blood_impacts.cpp"
#include <cassert>
#include <thread>
static uint8_t data[0x20000];
constexpr unsigned sp=0x10000,frame=0x10058,actor=0x100c0,ray=0x10200;
static bool enabled=false,success=true;
static unsigned hits,extras,unlinks,names;
static float lastX;
namespace mem { bool IsCommitted(uint32_t p){return p>=0x1000 && p<sizeof(data);} }
namespace darkwatch::view { bool EnhancedBlood(){return enabled;} }
void W(unsigned p,unsigned v){std::memcpy(data+p,&v,4);}
void F(unsigned p,float v){std::memcpy(data+p,&v,4);}
X86_FUNC(sub_000138FA){
 assert(!std::strcmp((char*)base+Word(base,ctx.esp+4),"squib_actor_bloody"));
 ++names; W(ctx.ecx,0x7000);
}
X86_FUNC(sub_00011C1A){assert(Word(base,ctx.ecx)==0x7000);--names;}
X86_FUNC(sub_0001CA04){assert(ctx.ecx==0x4000);++unlinks;}
X86_FUNC(__imp__sub_001DB13A){
 ctx.eax=Word(base,ctx.esp+4);
 if(ctx.esp==sp)++hits;
 else{
  assert(names==1 && ctx.ecx==0x3500 && Word(base,ctx.esp+8)==42);
  assert(Word(base,ctx.esp+16)==0x3100);
  Vector dir;std::memcpy(dir.data(),base+Word(base,ctx.esp+20),12);
  assert((extras ? dir[2]>.8f : dir[2]<-.8f) && dir[0]!=lastX);lastX=dir[0];
  ++extras;
 }
 W(ctx.eax+4,success?0x4000:0);ctx.esp+=36;ctx.cf=1;
}
void check(unsigned n){
 X86Context c{};c.esp=sp;c.ebp=frame;c.ecx=0x3500;
 unsigned before=hits;extras=unlinks=0;
 sub_001DB13A(c,data);
 assert(c.esp==sp+36 && c.eax==0x3000 && c.cf && c.ecx==0x3500);
 assert(hits==before+1 && extras==n && unlinks==n && !names);
 for(unsigned i=sp-16384;i<sp;++i)assert(data[i]==0x3b);
}
int main(){
 std::memset(data+sp-16384,0x3b,16384);
 W(sp,0x1db8a5);W(sp+4,0x3000);W(sp+8,42);W(sp+16,0x3100);
 W(frame,actor);W(frame+4,0x65a7f);W(frame+28,23);
 W(actor+0x50,0x65c4c);W(actor+0x4c,ray);W(ray+4,0x65d24);
 W(ray+12,0x3200);W(ray+16,0x3300);F(0x3208,1);F(0x3314,45);W(0x3320,1);
 check(0);enabled=true;success=false;check(0);success=true;
 W(frame+4,0x65c7c);check(0);W(frame+4,0x65a7f);
 W(frame+28,22);check(0);W(frame+28,23);
 F(0x3208,NAN);check(0);F(0x3208,1);
 W(ray+0x14,1);check(1);check(0);
 W(ray+0x14,2);check(1);check(0);
 W(ray+0x14,1);check(0);
 std::this_thread::sleep_for(std::chrono::milliseconds(55));
 F(0x3314,135);check(2);
 std::this_thread::sleep_for(std::chrono::milliseconds(55));
 F(0x3314,16);W(0x3320,15);check(2);for(int i=1;i<15;++i)check(0);
}
"""
