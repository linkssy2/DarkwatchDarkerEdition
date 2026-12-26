"""Campaign-only cheat gate and production hook tests with synthetic player records."""
import shutil
import subprocess
import tempfile
import tomllib
import unittest
from pathlib import Path



ROOT = Path(__file__).resolve().parents[1]

DRIVER = r"""
#include "common/cheats.cpp"
#include <cstdio>
#include <cstdlib>
#define CHECK(x) do{ if(!(x)){std::fprintf(stderr,"line %d: %s\n",__LINE__,#x);std::exit(90);} }while(0)
static uint8_t memory[0x500000];
bool mem::IsCommitted(uint32_t at){return at<sizeof(memory);}
void put(unsigned at,unsigned value){std::memcpy(memory+at,&value,4);}
constexpr unsigned game=0x30000,records=0x31000,manager=0x32000,app=0x33000,actor=0x34000,
    p2=0x35000,health=0x36000,other=0x37000,npc=0x38000,hit=0x39000,enemy_health=0x40000;
static unsigned grants;
const char* DarkwatchCampaignInventory(uint8_t*,unsigned i,uint32_t who,unsigned& attempted){
 CHECK((i==0&&who==actor)||(i==1&&who==p2));
 return attempted++?nullptr:"Shotgun";
}
uint32_t kernel::CallGuest(X86Context& c,uint32_t fn,const uint32_t* args,size_t n){
 if(fn==0x138FA){CHECK(n==1&&!std::strcmp((char*)memory+args[0],"Shotgun"));put(c.ecx,0x41000);}
 else if(fn==0x95FB7){CHECK((c.ecx==0x42000||c.ecx==0x52000)&&n==1&&Word(memory,args[0]+8)==0x41000);++grants;}
 else CHECK(fn==0x11C1A);
 return 0;
}
int main(){
 put(0x4AC9A0,game);put(0x4AC174,manager);put(manager+0x120,1);
 put(0x4ACFBC,app);put(app+8,5);put(game+0x54,records);
 for(unsigned i=0;i<2;++i){
  auto r=records+0x130*i;put(r+0x10C,i);put(r+0x114,i);put(r+0x128,1);put(r+0x118,i?p2:actor);
 }
 put(actor+0x60,3);put(actor+0x64,0x43000);
 put(0x43004,health);put(health,0x422674);put(health+12,actor);put(health+0x70,100);
 put(0x4300C,0x44000);put(0x44000,0x4227A4);put(0x4400C,actor);
 put(0x43014,0x42000);put(0x42000,0x41F29C);put(0x4200C,actor);
 put(p2+0x60,3);put(p2+0x64,0x53000);put(0x53004,other);put(other+0x70,60);
 put(0x5300C,0x54000);put(0x54000,0x4227A4);put(0x5400C,p2);
 put(0x53014,0x52000);put(0x52000,0x41F29C);put(0x5200C,p2);
 put(other,0x422674);put(other+12,p2);put(enemy_health,0x422674);put(enemy_health+12,npc);
 put(npc+0x50,0x45000);std::strcpy((char*)memory+0x45002,"Reaper");
 put(0x46000+0x7C,0x47000);put(0x47000,0x41F878);put(0x4700C,actor);
 X86Context c{};c.esp=0x90000;c.ebp=0x91000;c.ebx=0x46000;c.esi=health;c.edi=hit;
 CHECK(options.load()==0&&!DarkwatchPreventDamage(c,memory));
 options=(1u<<Count)-1;
 for(unsigned count:{1u,2u})for(unsigned mode:{0u,1u,2u,3u,~0u})for(unsigned variant=0;variant<6;variant++){
  put(game+0x44,count);put(game+0x4C,variant==3?count-1:count);put(game+0x50,count);
  put(game+12,variant==1);put(game+0xEC,mode);
  put(records+0x10C,variant==2?~0u:0);
  put(records+0x128,variant!=4);put(records+0x114,variant==5?~0u:0);
  bool ok=!variant&&(mode==0||(mode==1&&count==1));CHECK(Local(memory).count==(ok?count:0u));
  c.esi=health;CHECK(DarkwatchPreventDamage(c,memory)==ok);
  c.esi=other;CHECK(DarkwatchPreventDamage(c,memory)==(ok&&count==2));
  c.esi=0x49000;put(c.esi+0x58,actor);CHECK(DarkwatchKeepRound(c,memory)==ok);
  put(c.esi+0x58,p2);CHECK(DarkwatchKeepRound(c,memory)==(ok&&count==2));
  put(c.esi+0x58,npc);CHECK(!DarkwatchKeepRound(c,memory));c.esi=other;
  Store(memory,c.ebp-8,2.f);DarkwatchSuperJump(c,memory);CHECK(Number(memory,c.ebp-8)==(ok?4:2));
  put(0x4700C,p2);Store(memory,c.ebp-8,3.f);DarkwatchSuperJump(c,memory);
  CHECK(Number(memory,c.ebp-8)==(ok&&count==2?6:3));put(0x4700C,actor);
  Store(memory,c.ebp+8,5);Store(memory,other+0x9C,70);put(hit+8,actor);
  DarkwatchLethalHit(c,memory);CHECK(Number(memory,c.ebp+8)==5);
  c.esi=enemy_health;CHECK(!DarkwatchPreventDamage(c,memory));Store(memory,enemy_health+0x9C,75);
  put(hit+8,count==1?actor:p2);DarkwatchLethalHit(c,memory);CHECK(Number(memory,c.ebp+8)==(ok?75:5));
  c.esi=manager;Store(memory,other+0x100,10);Store(memory,health+0x100,20);DarkwatchCheatTick(c,memory);
  CHECK(Number(memory,health+0x100)==(ok?100:20));CHECK(grants==count);
  CHECK(Number(memory,other+0x100)==(ok&&count==2?60:10));
 }
 c.esi=0x48000;put(c.esi,0x429B80);
 for(unsigned mode:{0u,1u,2u,3u,~0u})for(bool online:{false,true})for(bool enabled:{false,true}){
  options=1u<<(enabled?Chapters:ConceptArt);
  put(game+12,online);put(game+0xEC,mode);
  bool ok=enabled&&!online&&mode<=1;
  c.eax=0x12340000;DarkwatchCheatGunslingerEntry(c,memory);CHECK(c.eax==0x12340000u+ok);
  for(unsigned selector:{0u,1u,3u,8u}){
   c.edi=c.eax=selector;put(c.esi+0x70,selector);
   DarkwatchCheatChapters(c,memory);
   CHECK(DarkwatchCheatGunslingerChapters(c,memory)==(ok&&selector==8));
   CHECK(Word(memory,c.esi+0x70)==(ok&&selector==0?1:selector));
  }
 }
}
"""


class CampaignCheats(unittest.TestCase):

    def test_campaign_hooks(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'build') as directory:
            src = Path(directory)/'test.cpp'
            exe = src.with_suffix('.exe')
            src.write_text(DRIVER)
            subprocess.run([shutil.which('clang++'), '-std=c++20', '-O1', '-fuse-ld=lld',
                            '-I', ROOT/'xbexbe/src', '-I', ROOT/'third_party/XboxXBERecomp/runtime',
                            src, '-o', exe], check=True, timeout=90)
            subprocess.run([exe], check=True, timeout=10)
