"""Compare render-only aiming against original firearm/ray code while moving.

World geometry is a controlled plane. Original camera getters, collision-mask
selection, ray-result math and shooting query construction execute unchanged.
No real actor damage, game messages or GPU rendering execute in this fixture.
"""
import hashlib
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

def function(source, start):
    begin = source.index(start)
    return source[begin:source.index("\n}\n", begin) + 3]






ROOT = Path(__file__).resolve().parents[1]
SDK = ROOT / "third_party/XboxXBERecomp/runtime"
WITNESSES = (
    (1, 0x1DCF5, 0x1E23D, "ec5a8decdedc0c3a1467eb89e60d7a1129b604635a107d55142f9a924a91a05b"),
    (1, 0x1C2EE, 0x1C32A, "4c18ec5dce757cffc48b0d76b838015fcea15a9050d4a8206958627dac806284"),
    (1, 0x1C9E9, 0x1CA04, "1439f101e64817ae1d1014c97d20292ae82329e88e1cd5fdde3bed39a23e8cda"),
    (2, 0x22492, 0x224B5, "d4b36bf64e11504f26e7b34b9e49a4e45b2fe0aa60bdeb9e7a7983208214ea05"),
    (0, 0x16B97, 0x16BB0, "7679a17707ea9771dafdd6965d151fd18496dc7a7cc088c74077d8d543ea3c4f"),
    (0, 0x12D43, 0x12D68, "c766834100a87c60aa3b307d15d1364e2e17ff93097fa385491a5010575c17c7"),
    (17, 0x9B9F1, 0x9BA4A, "1d42e0665f6f917330515ecbb68106329a3a80e10b20a81ba6dafca57e5db433"),
    (2, 0x22945, 0x229A2, "353f9e876592fd04c9b61e58ad9b0957172b88326f539b9491a77dd6c92f9dae"),
    (2, 0x228EF, 0x22945, "74ece3424fe24e828b74a9772bf9440ce016325a2310c3e03216605aef843237"),
    (0, 0x137D3, 0x137F4, "f27f62e8f0a29fc8e321d81bec6bc9a6492028c9fb69631453dbca7688968649"),
    (59, 0x1DF12B, 0x1DF3A6, "4069580a7f10fab8d484b4d4ffa71b7290d4d67ce15f7cfcde3683cae8329556"),
)
CONSTRUCTORS = (
    (17, 0x999F7, 0x99A4F, "f53504d9814bcf064a4a76064e15934c715d3871cb354cccdeae376fdcfd97fd", 0x41F4C0, 0x24977D),
    (2, 0x1FC8B, 0x1FE34, "fd002086c64b1825431fc01596583dae84a3959344ea2430581b251fcb7e9626", 0x418390, 0x999F7),
    (1, 0x1ABEB, 0x1AC2D, "ab81fbc47b86e0499f10207edca03ca00ba0f4baf1b7ec20fb8dcf3817cdc4b0", 0x417E90, 0x1FC8B),
    (1, 0x1B314, 0x1B32C, "4a5b3d796f6c1037c249828a2da68e9bb2a0c47f382385a15d1b0853b6005356", 0x417F78, 0x1FC8B),
    (1, 0x1B7B5, 0x1B7CD, "dffd4c5c689c72be416b497cc7fd3fdd502b2dbeb0f928be74e71d72b038609b", 0x418098, 0x1FC8B),
    (1, 0x1B92F, 0x1B952, "451e5b442111bdec2125be154fbc757db625d021a67a05af6e2dcef9386f4419", 0x418150, 0x1FC8B),
    (1, 0x1BC4B, 0x1BC81, "2189398c869f9fdbe9c7141a422c489aae9ec4fe2d7053edf44be80aaa7fbc4f", 0x418208, 0x1B314),
)


def original(part, start):
    return function((ROOT / f"xbexbe/generated/game/x86_recomp.{part}.cpp").read_text(),
                    f"X86_FUNC(__imp__sub_{start:08X}) {{")


def fixture(camera_source=None):
    camera_source = camera_source or ROOT / "xbexbe/src/common/graphics_camera.cpp"
    originals = "\n".join(original(part, start) + (
        f"\nX86_WEAK_FUNC(sub_{start:08X}, __imp__sub_{start:08X})\n" if start != 0x1DF12B else "")
        for part, start, _, _ in WITNESSES)
    callees = set(re.findall(r"\b(sub_[0-9A-F]{8})\(ctx, base\)", originals))
    implemented = {f"sub_{start:08X}" for _, start, _, _ in WITNESSES}
    controlled = {"sub_00216560", "sub_00022A2F", "sub_00021B28", "sub_001DEA1F", "sub_001DEEBA",
                  "sub_002682B0", "sub_0032DA40", "sub_0006CFF3"}
    declarations = "\n".join(f"X86_EXTERN_FUNC({name});" for name in sorted(callees))
    unused = "\n".join(f"X86_FUNC({name}){{CHECK(false);}}" for name in sorted(callees - implemented - controlled))
    return r'''
#include <cstdio>
#include <cstdlib>
#include <set>
#include <limits>
#include "cpu/x86_ops.h"
#include "third_person_aim.h"
#include "core/input.h"
static bool stick=false;
input::MouseSnapshot input::GetMouseSnapshot(){MouseSnapshot s{};s.active=true;return s;}
input::DeviceSnapshot input::GetLastDevice(){DeviceSnapshot d{};d.controller=stick;return d;}
''' + '#include "' + camera_source.as_posix() + '"\n' + r'''
#define CHECK(x) do{if(!(x)){std::fprintf(stderr,"case%u line%d %s\n",cases,__LINE__,#x);std::exit(90);}}while(0)
static uint8_t memory[0x500000];
static unsigned cases,queries;
static bool reference, hit_world=true;
static std::set<uint32_t> blocked;
static constexpr uint32_t stack=0x380000, manager=0x450000,world=0x451000,havok=0x452000,body=0x453000;
static uint32_t actor,component,weapon,wcomp,rw,frame,owner,camera,inventory,targeter,control;
static Vector native_target;
static std::array<uint32_t,6> native_filter,actual_filter;
static float plane=40;
static uint32_t R(uint32_t a){uint32_t v;std::memcpy(&v,memory+a,4);return v;}
static float F(uint32_t a){float v;std::memcpy(&v,memory+a,4);return v;}
static void W(uint32_t a,uint32_t v){std::memcpy(memory+a,&v,4);}
static void WF(uint32_t a,float v){std::memcpy(memory+a,&v,4);}
static void V(uint32_t a,Vector v){std::memcpy(memory+a,v.data(),12);}
static Vector Vec(uint32_t a){Vector v;std::memcpy(v.data(),memory+a,12);return v;}
static bool Near(float a,float b){return std::abs(a-b)<.0001f;}
darkwatch::view::Settings darkwatch::view::Snapshot(uint32_t){return {};}
float app::RenderAspect(){return 16.f/9.f;}
bool mem::IsCommitted(uint32_t p){return p<sizeof(memory)&&!blocked.contains(p);}
void logx::Write(Level,const char*,...){}
[[noreturn]] void x86_trap(X86Context&,uint32_t,const char*){CHECK(false);std::abort();}
uint32_t x86_mmio_read32(X86Context&,uint32_t){CHECK(false);return 0;}
X86_FUNC(sub_00216B7C){CHECK(false);}
X86_EXTERN_FUNC(sub_0009B9F1);
void DarkwatchCorpseGrabTick(const X86Context&,uint8_t*){}
void DarkwatchThirdPersonBodyAim(const X86Context&,uint8_t*,uint32_t){}
void DarkwatchPrepareThirdPersonHands(const X86Context&,uint8_t*,uint32_t){}
X86_FUNC(sub_00216560){CHECK(ctx.ecx==actor&&R(R(ctx.esp+4)+4)==0x1B0);ctx.ecx=control;sub_0009B9F1(ctx,base);}
X86_FUNC(sub_00022A2F){ctx.esp+=4;} // omit target notification messages; the original query still executes
X86_FUNC(sub_00021B28){ctx.eax=manager;ctx.esp+=4;}
X86_FUNC(sub_001DEA1F){std::memset(base+ctx.ecx,0,0x7C);ctx.esp+=20;}
X86_FUNC(sub_001DEEBA){ctx.esp+=24;}
X86_FUNC(sub_0032DA40){ctx.esp+=4;}
X86_FUNC(sub_0006CFF3){const auto output=R(ctx.esp+4);W(output,0x123456);ctx.eax=output;ctx.esp+=12;}
X86_FUNC(sub_002682B0){
 CHECK(R(ctx.esp+4)==havok);const auto ray=R(ctx.esp+8),collector=R(ctx.esp+16);
 const Vector origin=Vec(ray),delta=Vec(ray+16);const float t=(plane-origin[2])/delta[2];
 if(hit_world&&std::isfinite(t)&&t>=0&&t<=1){W(collector+0x30,body);WF(collector+0x24,t);
  V(collector+0x50,{0,0,-1});W(collector+0x60,7);}
 ctx.esp+=20;
}
''' + declarations + "\n" + unused + "\n" + originals + r'''
static void CheckQuery(X86Context& ctx){
 ++queries;const auto ignored=R(ctx.esp+40);
 CHECK(R(ignored)==weapon&&R(ignored+4)==actor&&!R(ignored+8));
 CHECK(!R(ctx.esp+32)&&!R(ctx.esp+44)&&!R(ctx.esp+52)&&!R(ctx.esp+56)&&R(ctx.esp+60)==1);
 const auto origin=Vec(R(ctx.esp+4)),end=Vec(R(ctx.esp+8));
 const auto direction=Vec(control+0x170),position=Vec(control+0x1A8);
 const float range=memory[wcomp+0xF5]?1000000.f:std::max(1.f,F(wcomp+0x194));
 for(unsigned i=0;i<3;++i){CHECK(Near(origin[i],position[i]));CHECK(Near(end[i],origin[i]+direction[i]*range));}
 const std::array<uint32_t,6> filter{R(ignored),R(ignored+4),R(ignored+8),R(ctx.esp+48),R(ctx.esp+32),R(ctx.esp+44)};
 if(reference)native_filter=filter;else actual_filter=filter;
}
X86_FUNC(sub_001DF12B){
 CheckQuery(ctx);const auto output=R(ctx.esp+12);const auto origin=Vec(R(ctx.esp+4)),end=Vec(R(ctx.esp+8));
 __imp__sub_001DF12B(ctx,base);
 if((ctx.eax&255)==1)native_target=Vec(output);
 else native_target=end;
 throw 1; // stop the original firearm before damage or muzzle callbacks
}
void x86_icall(X86Context& ctx,uint8_t* base,uint32_t address){
 if(address==0x228EF)__imp__sub_000228EF(ctx,base);
 else if(address==0x1DF12B){CheckQuery(ctx);__imp__sub_001DF12B(ctx,base);}
 else CHECK(false);
}
static void Setup(unsigned p){std::memset(memory,0,sizeof(memory));blocked.clear();queries=0;hit_world=true;
 const uint32_t a=0x10000+p*0x40000;actor=a;component=a+0x1000;inventory=a+0xD000;weapon=a+0xE000;
 wcomp=a+0xF000;owner=a+0x5000;camera=a+0x7000;rw=a+0x6000;frame=a+0x8000;targeter=a+0xC000;control=a+0x2000;
 W(actor+0x60,4);W(actor+0x64,a+0x9000);W(a+0x9004,component);W(a+0x900C,inventory);W(a+0x9014,a+0xB000);W(a+0x901C,control);W(control,0x41F878);W(control+0xC,actor);
 W(component,0x416444);W(component+0xC,actor);W(component+0x80,owner);W(owner+0xC,camera);
 W(camera+0x34,rw);W(rw+4,frame);V(frame+0x40,{10,2,30});V(frame+0x30,{0,0,1});
 W(inventory,0x41F29C);W(inventory+0xC,actor);W(inventory+0x78,1);W(inventory+0x7C,inventory+0x200);
 W(inventory+0x88,1);W(inventory+0x8C,inventory+0x100);W(inventory+0x100,inventory+0x300);
 W(inventory+0x300,0x41F570);W(inventory+0x308,inventory);W(inventory+0x30C,weapon);
 W(weapon+0x60,1);W(weapon+0x64,weapon+0x100);W(weapon+0x104,wcomp);
 W(wcomp,0x418390);W(wcomp+0xC,weapon);W(wcomp+0x58,actor);WF(wcomp+0x194,300);W(wcomp+0x120,0x7260A4);W(wcomp+0x178,0x3F19999A);
 WF(wcomp+0x230,1);WF(wcomp+0x2B4,999);W(wcomp+0x34,2);
 W(a+0xB000,0x422D2C);W(a+0xB00C,actor);W(a+0xB0B4,targeter);W(targeter,0x422D60);W(targeter+0x74,a+0xB000);
 V(targeter+4,{10,2,30});V(targeter+0x4C,{10,2,40});memory[targeter+0x64]=1;WF(targeter+0x70,10);
 W(0x4ACA3C,manager);W(manager+0xC,world);W(world+0xC4,havok);W(body+0x20,0x454000);
 W(0x49A254,0x123456);W(0x49A258,0x20);WF(0x41E714,300);WF(0x41E808,500);WF(0x41B8A8,1);WF(0x418CC4,1);WF(0x41831C,1000000);WF(0x47A16C,3.402823466e38f);
 V(control+0x170,Vec(frame+0x30));V(control+0x1A8,Vec(frame+0x40));
}
static X86Context Context(){X86Context c{};c.esp=stack;c.ecx=wcomp;c.ebp=stack+32;c.top=2;c.fcw=0x37F;
 for(unsigned i=0;i<8;++i)c.st[i]=i+3;c.eax=123;c.ebx=456;return c;}
static Vector HostAim(const X86Context& c){
 Vector result{10,2,530}, origin{}, forward{};uint32_t w=0;
 const auto item=AimedWeapon(memory,actor,w);const auto ctl=OwnedComponent(memory,actor,0x41F878);
 if(!item||!Field(memory,ctl,0x170,forward)||!Field(memory,ctl,0x1A8,origin))return result;
 AimPoint(c,memory,actor,item,origin,forward,result);return result;
}

int main(){
 for(unsigned kind=0;kind<6;++kind){
  Setup(0); X86Context c{};c.ebp=0x480000;c.esp=c.ebp-0x360;c.ebx=wcomp;
  W(0x4AC9A0,0x300000);W(0x300044,1);W(0x300050,1);W(0x300054,0x310000);
  W(0x310118,actor);memory[0x310128]=kind!=1;W(0x310114,kind==2);stick=kind==3;
  W(wcomp+0x58,actor);W(c.esp+0x38,actor);W(c.esp+0x58,0x41E948);
  W(c.esp+0x5C,0x1B0);W(c.esp+0x78,1);W(c.esp+0x88,1);W(c.esp+0x8C,0x350000);
  W(c.esp+0xE0,kind==4?0:0x360000);W(0x360090,kind==5?0x42:0x40);
  DarkwatchPreciseShotTarget(c,memory);
  CHECK(R(c.esp+0x8C)==(kind?0x350000:0));CHECK(R(c.esp+0x88)==(kind?1:0));
 }
 stick=false;
 for(unsigned p=0;p<2;++p)for(unsigned pose=0;pose<8;++pose)for(unsigned hit:{1u,0u})
 for(unsigned actor_type=0;actor_type<2;++actor_type)for(unsigned infinite=0;infinite<2;++infinite)
 for(uint32_t weapon_type:{0x418390u,0x417E90u,0x417F78u,0x418098u,0x418150u,0x418208u}){Setup(p);++cases;hit_world=hit;
  W(wcomp,weapon_type);memory[wcomp+0xF5]=uint8_t(infinite);
  const float angle=(float(pose)-3)*.06f;V(frame+0x40,{10+float(pose)*.15f,2+float(pose)*.01f,30-float(pose)*.1f});
  V(frame+0x30,{std::sin(angle),0,std::cos(angle)});W(actor+0x90,actor_type?4:0);
  V(control+0x170,Vec(frame+0x30));V(control+0x1A8,Vec(frame+0x40));
  // Camera interpolation intentionally differs from the actual weapon control ray.
  V(frame+0x40,{9,2.5f,28});V(frame+0x30,{0,0,1});
  auto c=Context();W(stack+4,0x460000);W(stack+8,frame);W(stack+12,0);
  reference=true;try{__imp__sub_0001DCF5(c,memory);CHECK(false);}catch(int){}
  reference=false;c=Context();const auto saved_context=c;std::memset(memory+stack-16384,0x5A,16384);
  std::array<uint8_t,16384> saved;std::memcpy(saved.data(),memory+stack-16384,saved.size());W(0x4B4A24,0xAABBCCDD);
  std::array<uint8_t,0x78> cache;std::memcpy(cache.data(),memory+targeter,cache.size());
  const Vector actual=HostAim(c);for(unsigned i=0;i<3;++i)CHECK(Near(actual[i],native_target[i]));
  CHECK(actual_filter==native_filter&&queries==2);CHECK(R(0x4B4A24)==0xAABBCCDD);
  CHECK(!std::memcmp(&c,&saved_context,sizeof(c)));CHECK(!std::memcmp(saved.data(),memory+stack-16384,saved.size()));
  CHECK(!std::memcmp(cache.data(),memory+targeter,cache.size()));
 }
 for(unsigned p=0;p<2;++p)for(unsigned guard=0;guard<12;++guard){Setup(p);++cases;
  switch(guard){case 0:W(inventory+0x308,inventory+4);break;case 1:W(wcomp+0x58,actor+4);W(wcomp+0x120,actor);W(wcomp+0x178,component);break;
   case 2:W(control+0xC,actor+4);break;case 3:W(inventory+0x200,9);break;case 4:W(0x4ACA3C,0);break;
   case 5:W(world+0xC4,0);break;case 6:blocked.insert((stack-8192)&~0xFFFu);break;
   case 7:W(wcomp+0xC,weapon+4);break;case 8:W(inventory+0x88,0);break;case 9:WF(wcomp+0x194,std::numeric_limits<float>::quiet_NaN());break;
   case 10:V(control+0x170,{0,0,0});break;case 11:V(control+0x1A8,{std::numeric_limits<float>::infinity(),0,0});break;}
  auto c=Context();const auto actual=HostAim(c);CHECK(Near(actual[0],10)&&Near(actual[1],2)&&Near(actual[2],530));CHECK(!queries);
 }
 std::printf("%u moving aim/native firearm and restoration cases passed\n",cases);
}
'''


class ThirdPersonAimTests(unittest.TestCase):


    def test_moving_aim_matches_original_firearm_query(self):
        compiler = shutil.which("clang++")
        if not compiler:
            self.skipTest("clang++ required")
        with tempfile.TemporaryDirectory(prefix="third-person-aim-", dir=ROOT / "build") as folder:
            cpp, exe = Path(folder) / "test.cpp", Path(folder) / "test.exe"
            cpp.write_text(fixture())
            result = subprocess.run([compiler, "-std=c++20", "-march=x86-64-v2", "-O1", "-fuse-ld=lld",
                                     "-I", str(SDK), "-I", str(ROOT / "xbexbe/src/common"), str(cpp), str(ROOT / "xbexbe/src/common/third_person_aim.cpp"), "-o", str(exe)],
                                    capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            result = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("792 moving aim/native firearm", result.stdout)


if __name__ == "__main__":
    unittest.main()
