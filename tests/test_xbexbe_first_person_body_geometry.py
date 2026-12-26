"""Owner-local triangle filtering; no bone collapse or shared mesh edits."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from local_disc import xbe_bytes
from local_disc import ROOT, SDK


@unittest.skipUnless((ROOT / "game_files/default.xbe").is_file(), "Local disc extraction required")
class BodyGeometryTests(unittest.TestCase):
    def test_scoped_draw_and_strip_winding(self):
        image=(ROOT/'game_files/default.xbe').read_bytes()
        for start,end,digest in [
            (0x262D38,0x262EFA,'6e9e040c2d15a29dfb188417359ca75b57f4e3c4c471108f21465d8baa3f58f3'),
            (0x131950,0x13196A,'12d996a21be6a898eae8370b5e83d2ac5944c5d70aa8410d50df8f8811ec43ff')]:
            self.assertEqual(hashlib.sha256(xbe_bytes(image,start,end-start)).hexdigest(),digest)
        source=r'''
#include <cstdio>
#include <cstdlib>
#include "first_person_body_geometry.cpp"
#define CHECK(x) do{if(!(x)){std::fprintf(stderr,"line %d: %s\n",__LINE__,#x);std::exit(90);}}while(0)
static uint8_t memory[0x500000];
namespace kernel {uint8_t* g_base=memory;}
static bool oom=false;static unsigned allocated=0,freed=0,calls=0;
bool mem::IsCommitted(uint32_t p){return p<sizeof(memory);}
uint32_t mem::VirtualFromPhysical(uint32_t p){return p;}
uint32_t mem::AllocSystem(uint32_t size,uint32_t){CHECK(size<0x10000);if(oom)return 0;++allocated;return 0x300000;}
void mem::FreeSystem(uint32_t p){CHECK(p==0x300000);++freed;}
uint32_t DarkwatchFirstPersonBodyHierarchy(const uint8_t*){return 0x10000;}
uint64_t DarkwatchFirstPersonHiddenBones(const uint8_t*){return (uint64_t(1)<<7)|(uint64_t(1)<<10);}
bool DarkwatchFirstPersonBodyFrame(const uint8_t*,uint32_t h,DarkwatchFirstPersonFrame& frame){
 frame.head=uint64_t(1)<<11;return h==0x10000;
}
static void W(uint32_t a,uint32_t v){std::memcpy(memory+a,&v,4);}
static uint32_t R(uint32_t a){uint32_t v;std::memcpy(&v,memory+a,4);return v;}
static std::vector<uint16_t> result;
static uint32_t observed_primitive=0;
extern "C" void __imp__sub_00131950(X86Context& c,uint8_t*){
 ++calls;observed_primitive=R(c.esp+4);const auto n=R(c.esp+8),p=R(c.esp+12);
 result.resize(n);std::memcpy(result.data(),memory+p,n*2);c.esp+=4;c.eax=123;
}
static constexpr uint32_t stack=0x2000,atomic=0x4000,skin=0x20000,data=0x30000,indices=0x40000;
extern "C" void __imp__sub_00262D38(X86Context&,uint8_t*){
 X86Context c{};c.esp=stack+128;
 const auto before=std::array<uint32_t,3>{R(c.esp+4),R(c.esp+8),R(c.esp+12)};
 sub_00131950(c,memory);CHECK(c.esp==stack+132);
 CHECK(R(stack+132)==before[0]&&R(stack+136)==before[1]&&R(stack+140)==before[2]);
}
void Setup(bool owner=true){
 std::memset(memory,0,sizeof(memory));active={};calls=allocated=freed=0;oom=false;result.clear();
 W(0x4BA834,0x80);W(stack+4,atomic);W(atomic+0x80,owner?0x10000:0x11000);
 W(skin+0x81C,3);W(skin+0x828,6);W(skin+0x824,0x50000);W(0x50004,data);
 W(skin+0x1C,1);W(skin+0x20,7);W(skin+0x24,24);
 for(unsigned i=0;i<8;++i){memory[data+i*6]=255;}
 const uint16_t src[]{0,1,2,3,4,5,6,7};std::memcpy(memory+indices,src,sizeof(src));
 W(stack+132,6);W(stack+136,8);W(stack+140,indices);
}
void Run(){X86Context c{};c.esp=stack;c.ebx=skin;sub_00262D38(c,memory);CHECK(active.skin==0&&allocated==freed);}
int main(){
 Setup(); // hide vertex zero: first retained triangle starts at odd strip parity
 uint16_t upper=3;std::memcpy(memory+data+2,&upper,2);Run();
 CHECK(calls==1&&observed_primitive==5);
 CHECK((result==std::vector<uint16_t>{2,1,3,2,3,4,4,3,5,4,5,6,6,5,7}));
 for(unsigned i=0;i<8;++i){uint16_t v;std::memcpy(&v,memory+indices+i*2,2);CHECK(v==i);}
 Setup(); // lower-body helper 24 survives while spine 7 is hidden
 uint16_t hip=6;std::memcpy(memory+data+2,&hip,2);Run();CHECK(result.size()==18);
 Setup();for(unsigned i=0;i<8;++i)std::memcpy(memory+data+i*6+2,&upper,2);Run();CHECK(calls==0&&allocated==0);
 Setup(false);Run();CHECK(calls==1&&observed_primitive==6&&allocated==0);
 for(unsigned bad=0;bad<8;++bad){Setup();
  switch(bad){case 0:W(skin+0x83C,1);break;case 1:W(skin+0x828,5);break;
   case 2:W(skin+0x81C,0);break;case 3:memory[data]=0;break;
   case 4:memory[data+2]=1;break;case 5:W(skin+0x1C,99);break;
   case 6:W(skin+0x824,0xFFFFFFF0);break;case 7:oom=true;break;}
  Run();CHECK(calls==1&&observed_primitive==6&&allocated==0);
 }
 Setup();W(stack+132,5);W(stack+136,6);std::memcpy(memory+data+2,&upper,2);Run();
 CHECK((result==std::vector<uint16_t>{3,4,5}));
 // Only neck transition triangles get an opposite winding, including strips.
 for(unsigned primitive:{5u,6u}){
  Setup();W(skin+0x24,11);W(stack+132,primitive);W(stack+136,6);
  uint16_t neck=6;std::memcpy(memory+data+2,&neck,2);Run();
  CHECK(result[0]==0&&result[1]==1&&result[2]==2);
  CHECK(result[3]==2&&result[4]==1&&result[5]==0);
  CHECK(result.size()==(primitive==5?9u:15u));
  for(unsigned i=0;i<8;++i){uint16_t v;std::memcpy(&v,memory+indices+i*2,2);CHECK(v==i);}
 }
 Setup();W(skin+0x24,11);W(stack+132,5);W(stack+136,3);
 for(unsigned i=0;i<3;++i){uint16_t head=6;std::memcpy(memory+data+i*6+2,&head,2);}
 Run();CHECK(result.size()==3); // Pure collapsed head has no cap surface.
 std::puts("owner scoping, strip winding, helper bones, empty draws, restoration and 8 failure guards passed");
}
'''
        with tempfile.TemporaryDirectory(dir=ROOT/'build',prefix='body-geometry-') as temp:
            cpp=Path(temp)/'test.cpp';exe=Path(temp)/'test.exe';cpp.write_text(source)
            run=subprocess.run([shutil.which('clang++'),'-std=c++20','-O2','-fuse-ld=lld',
                '-I'+str(SDK),'-I'+str(ROOT/'xbexbe/src/common'),str(cpp),'-o',str(exe)],capture_output=True,text=True)
            self.assertEqual(run.returncode,0,run.stdout+run.stderr)
            run=subprocess.run([str(exe)],capture_output=True,text=True)
            self.assertEqual(run.returncode,0,run.stdout+run.stderr)
            print(run.stdout.strip())
