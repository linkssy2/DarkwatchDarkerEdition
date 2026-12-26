"""Native arm-aim blend and pose refresh; camera target/scene queries tested separately."""
import hashlib
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile
import unittest

try:
    from capstone import Cs, CS_ARCH_X86, CS_MODE_32
except ImportError:
    raise unittest.SkipTest("Install capstone for original camera checks")
from local_disc import XBE_SHA256, xbe_bytes
from test_xbexbe_io_apc import function
from local_disc import ROOT, SDK

WITNESSES = (
    (11, 0x6AF7B, 0x6AFC0, "ce80343e921ca43448202a32910cf96ca4341db3b53aeeb89a71f787ecfab04a"),
    (69, 0x227409, 0x227516, "68d0f553cd9fbba9e2462743d98a9eadc120dd19d1db5b2b7bff062e083c84c0"),
    (69, 0x227516, 0x227706, "eff45d0ff312685bbafcd1e2b8771611de928334da16b73758fcd1d6efbbd958"),
    (69, 0x2273B2, 0x227409, "70dafd93bb3d8e5c0ca564308fa3a5afec681e8c15a649eda9aefde130e9d6ba"),
    (2, 0x215A1, 0x215DC, "301112f4e2753636840c50980bf54d37077c66fd8cd49cdc218f29ac99c945d6"),
    (67, 0x219695, 0x2196BA, "865ffeca2cfb4a465ddea1f0a33e192e3388abf8fed779cc8d33939b6253dbd1"),
    (10, 0x66257, 0x66278, "235e2ff9199f65ccdd40470aee4ab924f1d8939abe2b41b6519a3a96b672a12b"),
    (67, 0x21CDC3, 0x21CEF7, "38f7cb01eefb438e67b54ca684530a7ade6d4c8873d6fb0cfb1ad3cc64f1e679"),
)


def bodies():
    return [function((ROOT / f"xbexbe/generated/game/x86_recomp.{part}.cpp").read_text(),
                     f"X86_FUNC(__imp__sub_{start:08X}) {{")
            for part, start, _, _ in WITNESSES]


@unittest.skipUnless((ROOT / "game_files/default.xbe").is_file(), "Local disc extraction required")
class ThirdPersonBodyTests(unittest.TestCase):
    def test_original_aim_contract(self):
        image = (ROOT / "game_files/default.xbe").read_bytes()
        self.assertEqual(hashlib.sha256(image).hexdigest(), XBE_SHA256)
        expected = set()
        for _, start, end, digest in WITNESSES:
            raw = xbe_bytes(image, start, end-start)
            self.assertEqual(hashlib.sha256(raw).hexdigest(), digest)
            instructions = list(Cs(CS_ARCH_X86, CS_MODE_32).disasm(raw, start))
            self.assertEqual(instructions[-1].address + instructions[-1].size, end)
            expected.update(i.address for i in instructions)
        actual = [int(a, 16) for body in bodies()
                  for a in re.findall(r"^\s*// ([0-9A-F]{8}) ", body, re.M)]
        self.assertEqual(set(actual), expected)
        self.assertEqual(len(actual), len(expected))
        for address, name in ((0x43F660, b"AIM_POSE_UP"), (0x43F650, b"AIM_POSE_DOWN"),
                              (0x43F640, b"AIM_POSE_RIGHT"), (0x43F630, b"AIM_POSE_LEFT")):
            self.assertEqual(xbe_bytes(image, address, len(name)+1), name+b"\0")
        # State animation aiming precedes current origin/direction writes, hence
        # the helper belongs after camera update, not inside the first 6AF7B call.
        self.assertEqual(hashlib.sha256(xbe_bytes(image, 0x9D169, 5)).hexdigest(), "688cc5523301c54a46fce6c553646c97e5b65d017b10f4c3210fd40113580017")
        self.assertEqual(hashlib.sha256(xbe_bytes(image, 0x21606A, 3)).hexdigest(), "6c859319848ff999b0fdd114fa0556e9f88f5e5868b7f4ae40af7ff42b1885db")
        self.assertEqual(hashlib.sha256(xbe_bytes(image, 0x69973, 12)).hexdigest(), "297ad7ac3c28e411553e5006603e4c70c859b1973ab5982e8056177937317f5d")

    def test_native_pose_weights_follow_current_target_without_clock_advance(self):
        compiler = shutil.which("clang++")
        if not compiler:
            self.skipTest("clang++ required")
        image = (ROOT / "game_files/default.xbe").read_bytes()
        originals = "\n".join(bodies()).replace("__imp__sub_", "sub_")
        constants = sorted(set(int(a,16) for a in re.findall(r"0x(00(?:41|42|43|44|47)[0-9A-F]{4})", originals)))
        initialize = "\n".join(f"W(0x{a:X},{struct.unpack('<I',xbe_bytes(image,a,4))[0]}u);" for a in constants)
        declarations = "\n".join(f"X86_EXTERN_FUNC(sub_{a:08X});" for _,a,_,_ in WITNESSES)
        source = r'''
#include <cstdio>
#include <cstdlib>
#include <map>
#include <limits>
#include "third_person_body.cpp"
#define CHECK(x) do{if(!(x)){std::fprintf(stderr,"line%d: %s\n",__LINE__,#x);std::exit(90);}}while(0)
static uint8_t memory[0x500000], snapshot[0x500000];
static constexpr uint32_t stack=0x30000, actors[2]{0x40000,0x42000}, controls[2]{0x50000,0x52000};
static constexpr uint32_t animations[2]{0x60000,0x62000}, controllers[2]{0x70000,0x72000};
static constexpr uint32_t upper_entries=0x86000+7*6*0x40;
static constexpr Quaternion pistol_ready{-.0600593926f,.2487826039f,-.0086060714f,.9666571372f};
static bool eligible[2]{true,true}, blocked=false;
static unsigned queries, poses, blend_calls, selected;
static std::array<float,3> target;
static std::map<uint32_t,float> weights, applied;
static uint32_t R(uint32_t a){uint32_t v;std::memcpy(&v,memory+a,4);return v;}
static void W(uint32_t a,uint32_t v){std::memcpy(memory+a,&v,4);}
static float F(uint32_t a){float v;std::memcpy(&v,memory+a,4);return v;}
static void V(uint32_t a,std::array<float,3> v){std::memcpy(memory+a,v.data(),12);}
static void Q(uint32_t a,std::array<float,4> v){std::memcpy(memory+a,v.data(),16);}
static bool Near(float a,float b){return std::abs(a-b)<.00001f;}
static std::array<float,3> Axis(std::array<float,3> v,std::array<float,3> a,float angle){
 const float c=std::cos(angle),s=std::sin(angle),dot=v[0]*a[0]+v[1]*a[1]+v[2]*a[2];
 return {v[0]*c+(a[1]*v[2]-a[2]*v[1])*s+a[0]*dot*(1-c),
         v[1]*c+(a[2]*v[0]-a[0]*v[2])*s+a[1]*dot*(1-c),
         v[2]*c+(a[0]*v[1]-a[1]*v[0])*s+a[2]*dot*(1-c)};
}
bool mem::IsCommitted(uint32_t a){return !blocked&&a<sizeof(memory);}
bool DarkwatchThirdPersonPlayer(const X86Context&,uint8_t*,uint32_t a,uint32_t c){CHECK(a==actors[selected]&&c==controls[selected]);return eligible[selected];}
bool DarkwatchThirdPersonBodyAimTarget(const X86Context&,uint8_t* b,uint32_t a,
                                      std::array<float,3>& result){
 CHECK(b==memory&&a==actors[selected]);++queries;result=target;return eligible[selected];
}
// Visible teammate bodies may be corrected while their owner's native shot ray is unchanged.
bool DarkwatchThirdPersonAimTarget(const X86Context&,uint8_t*,uint32_t,uint32_t,std::array<float,3>&,uint32_t*){CHECK(false);return false;}
[[noreturn]] void x86_trap(X86Context&,uint32_t,const char*){CHECK(false);std::abort();}
uint32_t x86_mmio_read32(X86Context&,uint32_t){CHECK(false);return 0;}
X86_FUNC(sub_0021D940){
 CHECK(ctx.ecx==controllers[selected]);const uint32_t symbol=R(ctx.esp+8);CHECK(std::isfinite(F(ctx.esp+4)));
 weights[symbol]=F(ctx.esp+4);++blend_calls;ctx.esp+=16;
}
// Leaf skeleton storage is controlled; the original pose evaluator still
// chooses and executes the blending/matrix-refresh sequence below.
X86_FUNC(sub_0002C067){CHECK(ctx.ecx==controllers[selected]+0xA0);ctx.esp+=4;}
X86_FUNC(sub_00231B30){CHECK(ctx.ecx==controllers[selected]+0xF0);ctx.esp+=4;}
X86_FUNC(sub_002311AA){CHECK(ctx.ecx==0x81000);x87_push(ctx,0.f);ctx.esp+=4;}
X86_FUNC(__imp__sub_002312F1){CHECK((ctx.ecx==0x82000&&R(ctx.esp+4)==0x81000)||
 (ctx.ecx==0x83000&&R(ctx.esp+4)==0x82000));applied=weights;ctx.esp+=8;}
X86_FUNC(sub_00230F2F){CHECK(ctx.ecx==0x83000);ctx.esp+=4;}
#define UNREACHED(a) X86_FUNC(sub_##a){CHECK(false);}
UNREACHED(0010BB90) UNREACHED(0010BF30) UNREACHED(0010C250) UNREACHED(0010D180)
UNREACHED(00216215) UNREACHED(0021CA88) UNREACHED(00230EE2) UNREACHED(00231514)
''' + declarations + "\n" + originals + r'''
void x86_icall(X86Context& c,uint8_t* b,uint32_t address){
 if(address==0x6AF7B){CHECK(c.ecx==controls[selected]+0x1E8);sub_0006AF7B(c,b);}
 else{
  // This is the existing pose evaluator, not the animation-time/event step.
  CHECK(address==0x21CDC3&&c.ecx==controllers[selected]);sub_0021CDC3(c,b);++poses;
 }
}
static X86Context Context(){X86Context c{};c.esp=stack;c.ebp=0xAAAA;c.ebx=0xBBBB;c.esi=0xCCCC;
 c.edi=0xDDDD;c.ecx=0xEEEE;c.eax=0xFFFF;c.top=7;c.fcw=0x37F;c.st[7]=12.5;return c;}
static void Setup(unsigned p,unsigned mode){
 std::memset(memory,0,sizeof(memory));selected=p;eligible[0]=eligible[1]=true;blocked=false;queries=poses=blend_calls=0;
 weights.clear();applied.clear();target={5,5,20};
 for(unsigned n=0;n<2;++n){const auto actor=actors[n],control=controls[n],animation=animations[n];
  W(actor+0x60,2);W(actor+0x64,actor+0x100);W(actor+0x104,control);W(actor+0x10C,animation);
  V(actor+0x10,{1,0,0});V(actor+0x20,{0,1,0});V(actor+0x30,{0,0,1});
  W(control,0x41F878);W(control+0xC,actor);V(control+0x1A8,{0,1,0});V(control+0x170,{0,0,1});
  W(control+0x1E8+0x6C,mode);W(control+0x1E8+0xD8,animation);V(control+0x1E8+0x18,{0,0,1});
  W(animation,0x41D258);W(animation+0xC,actor);W(animation+0x60,controllers[n]);W(animation+0x84,8);
  W(controllers[n]+0x9C,1);W(controllers[n]+0x5C,0x81000);W(controllers[n]+0x54,0x82000);W(controllers[n]+0x58,0x83000);
  W(controllers[n]+0x88,actor);
  W(controllers[n]+0xF0,0x82000);W(controllers[n]+0xFC,22);W(controllers[n]+0x104,2);
  W(controllers[n]+0xF4,0x86000);W(controllers[n]+0x28,1);W(controllers[n]+0x2C,0x88000);
 }
 W(0x82014,0x85000);Q(0x85000,pistol_ready);W(upper_entries+0x3C,0x87000);W(0x87000,0x3F800000);
 W(0x87010,111);W(0x88014,0x89000);W(0x89000,1);W(0x89004,0x8A000);
 W(0x8A06C,111);W(0x8A070,0x8C000);std::strcpy((char*)memory+0x8C002,"IDLE");W(0x8A080,2);W(0x8A084,0x8B000);W(0x8B000,2);W(0x8B004,0);W(0x8B008,0);W(0x8B00C,0);
''' + initialize + r'''
}
static std::map<uint32_t,float> Expected(){
 auto c=Context();c.ecx=controls[selected]+0x1E8;c.esp-=64;
 auto d=target;d[1]-=1;float scale=1/std::sqrt(d[0]*d[0]+d[1]*d[1]+d[2]*d[2]);for(auto& x:d)x*=scale;
 W(c.esp,0x21606D);W(c.esp+4,actors[selected]+0x30);W(c.esp+8,c.esp+16);W(c.esp+12,1);V(c.esp+16,d);
 sub_0006AF7B(c,memory);return weights;
}
int main(){
 unsigned cases=0;
 for(unsigned p=0;p<2;++p)for(unsigned mode:{1u,2u})for(float facing:{-.5f,0.f,.5f})for(float lag:{-.0864f,0.f,.0864f}){
  Setup(p,mode);const auto control=controls[p];V(control+0x1E8+0x18,{std::sin(facing-lag),0,std::cos(facing-lag)});
  V(actors[p]+0x30,{std::sin(facing),0,std::cos(facing)});
  V(actors[p]+0x10,{std::cos(facing),0,-std::sin(facing)});
  // A moving aim sequence must update this call's weights, not reuse the last target.
  for(auto t:{std::array<float,3>{-5,7,20},{5,-5,20},{0,1,100},{2,2,5}}){
   target=t;auto expected=Expected();weights.clear();applied.clear();blend_calls=poses=0;
   auto c=Context(),before=c;std::memcpy(snapshot,memory,sizeof(memory));
   DarkwatchThirdPersonBodyAim(c,memory,actors[p]);
   CHECK(!std::memcmp(&c,&before,sizeof(c)));CHECK(!std::memcmp(snapshot,memory,sizeof(memory)));
   CHECK(poses==1&&blend_calls>=4&&applied.size()==expected.size());
   for(auto [key,value]:expected)CHECK(Near(applied[key],value));++cases;
  }
 }
 // Pelvis tilt must not alter native target weights. It is compensated only
 // after final additive mixing at publication (tested through native2312F1).
 for(unsigned p=0;p<2;++p)for(unsigned mode:{1u,2u})for(float tilt:{-.35f,.35f}){
  Setup(p,mode);target={0,1,20};Q(0x85000,{std::sin(tilt/2),0,0,std::cos(tilt/2)});
  auto expected=Expected();auto c=Context();
  weights.clear();applied.clear();blend_calls=poses=0;c=Context();auto before=c;std::memcpy(snapshot,memory,sizeof(memory));
  DarkwatchThirdPersonBodyAim(c,memory,actors[p]);CHECK(poses==1&&applied.size()==expected.size());
  for(auto [key,value]:expected)CHECK(Near(applied[key],value));
  CHECK(!std::memcmp(&c,&before,sizeof(c)));CHECK(!std::memcmp(snapshot,memory,sizeof(memory)));++cases;
 }
 // An already-correct ready root must not alter aim for any admitted weapon
 // or stance. Real-asset tests independently verify the calibrated references.
 for(unsigned weapon:{0u,1u,2u,4u,5u,6u,7u,8u})for(unsigned stance:{0u,1u})for(const char* action:{"IDLE","RELOAD"}){
  Setup(0,1);W(0x8B004,stance);W(0x8B00C,weapon);W(0x8A070,0x8C000);std::strcpy((char*)memory+0x8C002,action);
  Quaternion ready{};CHECK(ReadyRoot(weapon,stance,ready));Q(0x85000,ready);
  auto expected=Expected();weights.clear();applied.clear();blend_calls=poses=0;
  auto c=Context();DarkwatchThirdPersonBodyAim(c,memory,actors[0]);CHECK(poses==1&&applied.size()==expected.size());
  for(auto [key,value]:expected)CHECK(Near(applied[key],value));++cases;
 }
 for(unsigned p=0;p<2;++p)for(unsigned mode:{1u,2u}){
  Setup(p,mode);const float yaw=.7f,angle=.6f,inv=1/std::sqrt(14.f);
  const std::array<float,3> axis{inv,2*inv,3*inv};
  Q(0x85000,{axis[0]*std::sin(angle/2),axis[1]*std::sin(angle/2),axis[2]*std::sin(angle/2),std::cos(angle/2)});
  V(actors[p]+0x10,{std::cos(yaw),0,-std::sin(yaw)});V(actors[p]+0x30,{std::sin(yaw),0,std::cos(yaw)});
  target={4,-1,20};auto expected=Expected();weights.clear();applied.clear();blend_calls=poses=0;auto c=Context();
  c=Context();DarkwatchThirdPersonBodyAim(c,memory,actors[p]);CHECK(poses==1&&applied.size()==expected.size());
  for(auto [key,value]:expected)CHECK(std::abs(applied[key]-value)<.00002f);++cases;
 }
 // Only the audited rocket descent may infer standing from a missing stance.
 for(unsigned mutation=0;mutation<7;++mutation){
  Setup(0,1);W(0x8A080,3);W(0x8B000,0);W(0x8B004,6);W(0x8B008,4);W(0x8B00C,1);W(0x8B010,8);W(0x8B014,0);
  W(0x8A070,0x8C000);std::memcpy(memory+0x8C002,"JUMP_DESCENT",13);
  if(mutation==1)std::memcpy(memory+0x8C002,"RELOAD",7);
  if(mutation==2)W(0x8B00C,0);
  if(mutation==3)W(0x8B014,1);
  if(mutation==4)W(0x8B004,1);
  if(mutation==5)W(0x8A070,0xFFFFFFF0);
  if(mutation==6){W(0x8A080,4);W(0x8B018,6);W(0x8B01C,2);}
  Quaternion reference{};CHECK(RootReference(memory,controllers[0],reference)==(mutation==0));
  Quaternion ready{};CHECK(ReadyRoot(6,0,ready));Q(0x85000,ready);
  auto expected=Expected();weights.clear();applied.clear();blend_calls=poses=0;
  auto c=Context();DarkwatchThirdPersonBodyAim(c,memory,actors[0]);CHECK(poses==1&&applied.size()==expected.size());
  for(auto [key,value]:expected)CHECK(Near(applied[key],value));++cases;
 }
 for(unsigned p=0;p<2;++p)for(unsigned mutation=0;mutation<32;++mutation){
  Setup(p,1);auto c=Context();const uint32_t control=controls[p],actor=actors[p],animation=animations[p];
  switch(mutation){
   case 0:eligible[p]=false;break; // scripted, dead or unregistered body view
   case 1:W(control,0);break;case 2:W(control+0xC,actors[1-p]);break;
   case 3:W(control+0x1E8+0xD8,animations[1-p]);break;case 4:W(animation+0xC,actors[1-p]);break;
   case 5:W(control+0x1E8+0x6C,0);break;case 6:W(animation+0x84,0);break;
   case 7:V(control+0x170,{0,0,0});break;case 8:V(control+0x1A8,{NAN,1,0});break;
   case 9:target={0,1,-5};break;case 10:target={0,1,0};break;case 11:target={INFINITY,0,0};break;
   case 12:W(actor+0x60,129);break;case 13:blocked=true;break;case 14:c.esp=1024;break;
   case 15:W(controllers[p]+0x88,actors[1-p]);break;
   case 16:V(actor+0x30,{NAN,0,1});break;case 17:V(actor+0x30,{0,0,0});break;
   case 18:W(controllers[p]+0xF0,0);break;case 19:W(controllers[p]+0xFC,23);break;
   case 20:Q(0x85000,{NAN,0,0,1});break;case 21:Q(0x85000,{0,0,0,0});break;
   case 22:V(actor+0x10,{0,0,1});break;case 23:W(0x87010,333);break;
   case 24:W(0x8B004,2);break;case 25:W(controllers[p]+0x104,3);break;
   case 26:W(0x89000,257);break;case 27:W(0x8A080,33);break;
   case 28:W(0x8B00C,3);break; // FLAG is not an aimed-weapon basis
   case 29:W(0x8A080,1);break; // no weapon selector
   case 30:W(0x8A080,3);W(0x8B010,0);W(0x8B014,1);break; // ambiguous weapon alternatives
   case 31:W(upper_entries+0x3C,0);W(0x8603C,0x87000);break; // root alone cannot choose upper-body basis
  }
  std::map<uint32_t,float> expected;
  if(mutation>=18){expected=Expected();weights.clear();applied.clear();blend_calls=poses=0;}
  auto before=c;std::memcpy(snapshot,memory,sizeof(memory));DarkwatchThirdPersonBodyAim(c,memory,actor);
  if(mutation>=18){CHECK(poses==1&&applied.size()==expected.size());for(auto [key,value]:expected)CHECK(Near(applied[key],value));}
  else CHECK(!poses&&!blend_calls);
  CHECK(!std::memcmp(&c,&before,sizeof(c)));CHECK(!std::memcmp(snapshot,memory,sizeof(memory)));++cases;
 }
 CHECK(cases==259);std::puts("259 native arm-aim cases: owned ready basis, all weapons/stances, both players, current turn, targets, isolation and guards");
}
'''
        with tempfile.TemporaryDirectory(prefix="xbexbe-body-aim-", dir=ROOT / "build") as folder:
            folder = Path(folder)
            cpp, exe = folder / "test.cpp", folder / "test.exe"
            cpp.write_text(source)
            command = [compiler, "-std=c++20", "-march=x86-64-v2", "-O1", "-fuse-ld=lld",
                       "-I", str(SDK), "-I", str(ROOT / "xbexbe/src/common"), str(cpp), "-o", str(exe)]
            result = subprocess.run(command, capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
            result = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
            print(result.stdout.strip())
            # Without target convergence the same native aim blend cannot follow the reticle.
            actual = (ROOT / "xbexbe/src/common/third_person_body.cpp").read_text()
            stale = actual.replace("direction[i] = target[i] - origin[i];", "direction[i] = original[i];")
            self.assertNotEqual(stale,actual)
            (folder / "third_person_body.cpp").write_text(stale)
            result = subprocess.run(command, capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            result = subprocess.run([str(exe)], capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,90,result.stdout+result.stderr)
            self.assertIn("Near(applied[key],value)",result.stderr)
            # The previous simulation-facing reference must not drive a pose
            # rendered through the actor's newer world orientation.
            stale = actual.replace("base + actor + 0x30, sizeof(facing)",
                                   "base + driver + 0x18, sizeof(facing)")
            self.assertNotEqual(stale,actual)
            (folder / "third_person_body.cpp").write_text(stale)
            result = subprocess.run(command,capture_output=True,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            result = subprocess.run([str(exe)],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,90,result.stdout+result.stderr)
            self.assertIn("Near(applied[key],value)",result.stderr)


if __name__ == "__main__":
    unittest.main()
