"""Four-port versus spawn through production ownership and original resource handles."""
from pathlib import Path
import hashlib
import shutil
import subprocess
import tempfile
import unittest
from test_xbexbe_io_apc import function
from local_disc import XBE_SHA256

ROOT=Path(__file__).resolve().parents[1]
MAIN=r'''
void Versus(unsigned count){
 Setup(count,false);W(0x200EC,3);W(0x20044,count);Write(memory.data(),0x20050,uint16_t(count));W(0x20054,0x40000);
 constexpr unsigned ports[]{3,1,0,2};
 for(unsigned i=0;i<count;++i){const auto r=0x40000+i*0x130;W(r+0x10C,i);W(r+0x114,ports[i]);memory[r+0x128]=1;}
}
int main(){
 using C=darkwatch::settings::Character;unsigned cases=0;
 for(unsigned count=1;count<=4;++count)for(unsigned id=0;id<10;++id){
  Versus(count);for(unsigned p=0;p<4;++p)versus_choices[p]=C((id+p)%10);
  auto c=Context();DarkwatchCharacterMissionBegin(c,memory.data());assert(!mission&&(versus_mission&7)==count);
  constexpr unsigned ports[]{3,1,0,2};
  for(unsigned i=0;i<count;++i){
   const unsigned choice=unsigned(versus_choices[ports[i]]);SpawnFrame(c,i);
   ExpectSpawn(c,choice?presentations[choice].solo:"JerichoVersus");++cases;
   assert(!DarkwatchCharacterUnavailablePlayers());
   Name(0x35050,0x36000,choice?presentations[choice].solo:"JerichoVersus");W(0x35098,3);
   const auto record=0x40000+i*0x130;W(record+0x118,0x35000);
   assert(DarkwatchCharacterIsCassidyPlayer(memory.data(),0x35000)==(choice==1||choice==2));
   assert(DarkwatchCharacterIsTalaPlayer(memory.data(),0x35000)==(choice>=7));
  float neck=0,head=0;assert(DarkwatchCharacterNeckLengths(memory.data(),0x35000,neck,head));
   assert(neck>0.17f&&neck<0.27f&&head>0.07f&&head<0.11f);
   W(record+0x118,0); // A matching name/category alone must not admit an NPC.
   assert(!DarkwatchCharacterIsCassidyPlayer(memory.data(),0x35000));
   assert(!DarkwatchCharacterIsTalaPlayer(memory.data(),0x35000));
   assert(!DarkwatchCharacterNeckLengths(memory.data(),0x35000,neck,head));
   W(record+0x118,0x35000);memory[record+0x128]=0;
   assert(!DarkwatchCharacterIsCassidyPlayer(memory.data(),0x35000));
   assert(!DarkwatchCharacterIsTalaPlayer(memory.data(),0x35000));
   memory[record+0x128]=1;W(record+0x118,0);
   W(0x35098,7);
   assert(!DarkwatchCharacterIsCassidyPlayer(memory.data(),0x35000));
   assert(!DarkwatchCharacterIsTalaPlayer(memory.data(),0x35000));
   // Choices remain the match snapshot even after a frontend setting changes.
   auto old=versus_choices;versus_choices.fill(C::Trooper);SpawnFrame(c,i);
   ExpectSpawn(c,choice?presentations[choice].solo:"JerichoVersus");versus_choices=old;
  }
  const char* paths[]{
#include "common/character_versus_routes.h"
  };
  for(const std::string stem:paths){
   auto audio=stem;audio.replace(audio.rfind("/streaming/"),11,"/resources/audio/");
   for(const auto& path:{stem+"_resources.bxml",stem+"_streamfile.str",stem+"Audio.str",audio+".bblf"}){
    auto expected=path;expected.insert(expected.rfind('.'),"_versus");ExpectRoute(c,path,expected);++cases;
   }
  }
  ExpectRoute(c,"levels/multiplayer/unknown/streaming/no_resources.bxml","levels/multiplayer/unknown/streaming/no_resources.bxml");
  ExpectRoute(c,"levels/singleplayer/unknown_resources.bxml","levels/singleplayer/unknown_resources.bxml");
  Finish(c);assert(!versus_mission);
 }

 // Campaign category 9 remains supported; category 3 never bypasses campaign ownership.
 for(unsigned count=1;count<=2;++count)for(auto character:{C::SpectralCassidy,C::BossTala}){
  Setup(count,false);choices={character,character};auto c=Context();DarkwatchCharacterMissionBegin(c,memory.data());
  const bool spectral=character==C::SpectralCassidy;
  Name(0x35050,0x36000,spectral?"CassidySpectralSolo":"BossTalaSolo");W(0x35098,9);
  assert(DarkwatchCharacterIsCassidyPlayer(memory.data(),0x35000)==spectral);
  assert(DarkwatchCharacterIsTalaPlayer(memory.data(),0x35000)==!spectral);
  W(0x35098,3);assert(!DarkwatchCharacterIsCassidyPlayer(memory.data(),0x35000));
  assert(!DarkwatchCharacterIsTalaPlayer(memory.data(),0x35000));Finish(c);
 }

 // Keyboard P1 / first-controller P2: all roster pairings retain distinct actors.
 for(unsigned first=0;first<10;++first)for(unsigned second=0;second<10;++second){
  Versus(2);W(0x40114,0);W(0x40000+0x130+0x114,1);
  versus_choices={C(first),C(second),C::Trooper,C::Trooper};
  auto c=Context();DarkwatchCharacterMissionBegin(c,memory.data());
  for(unsigned player=0;player<2;++player){const auto choice=player?second:first;
   SpawnFrame(c,player);ExpectSpawn(c,choice?presentations[choice].solo:"JerichoVersus");
   assert(!DarkwatchCharacterUnavailablePlayers());++cases;
  }
  Finish(c);
 }
 for(unsigned failure=0;failure<6;++failure){
  Versus(4);versus_choices.fill(C::Tala);auto c=Context();DarkwatchCharacterMissionBegin(c,memory.data());
  if(failure==0)W(0x40114,4); // Wrong field alone must not fabricate a new controller.
  if(failure==1)W(0x40000+0x130+0x114,3); // Duplicate input owner.
  if(failure==2)memory[0x40128]=0;
  if(failure==3)W(0x20044,3);
  if(failure==4)memory[0x2000C]=1;
  if(failure==5)W(0x200EC,0);
  SpawnFrame(c,0);ExpectSpawn(c,nullptr);Finish(c);++cases;
 }
 // Online choices are host/client ordinals, not local controller ports.
 for(unsigned first=0;first<10;++first)for(unsigned second=0;second<10;++second)for(unsigned local=0;local<2;++local){
  Versus(1);online=true;online_local=local;memory[0x2000C]=1;
  W(0x20044,2);Write(memory.data(),0x20050,uint16_t(2));choices={C(first),C(second)};
  for(unsigned i=0;i<2;++i){const auto r=0x40000+i*0x130;W(r+0x10C,i);W(r+0x114,i==local?0:~0u);memory[r+0x128]=i==local;}
  auto c=Context();DarkwatchCharacterMissionBegin(c,memory.data());
  assert(!mission&&(versus_mission&7)==2&&local_count==1&&online_ordinal==local);
  assert(DarkwatchCharacterPrepareOnline(c,memory.data()));
  const auto references=held.size();assert(references);
  choices={C::Trooper,C::Trooper};versus_choices.fill(C::Trooper);
  const auto choice=local?second:first;SpawnFrame(c,0);ExpectSpawn(c,choice?presentations[choice].solo:"JerichoVersus");
  assert(held.size()==references&&!DarkwatchCharacterUnavailablePlayers());
  for(auto h:held){const auto i=(h.record-0x100000)/32;assert(versus_dependencies[i].modes&((1u<<first)|(1u<<second)));}
  Name(0x35050,0x36000,choice?presentations[choice].solo:"JerichoVersus");W(0x35098,3);
  W(0x40000+local*0x130+0x118,0x35000);
  assert(DarkwatchCharacterIsCassidyPlayer(memory.data(),0x35000)==(choice==1||choice==2));
  assert(DarkwatchCharacterIsTalaPlayer(memory.data(),0x35000)==(choice>=7));
  W(0x40000+local*0x130+0x118,0);
  const auto peer=1-local, peer_choice=peer?second:first, peer_record=0x40000+peer*0x130;
  Name(0x35050,0x36000,peer_choice?presentations[peer_choice].solo:"JerichoVersus");W(peer_record+0x118,0x35000);
  assert(DarkwatchCharacterIsCassidyPlayer(memory.data(),0x35000)==(peer_choice==1||peer_choice==2));
  assert(DarkwatchCharacterIsTalaPlayer(memory.data(),0x35000)==(peer_choice>=7));
  W(0x35098,0);assert(DarkwatchCharacterIsCassidyPlayer(memory.data(),0x35000)==(peer_choice==1||peer_choice==2));
  assert(DarkwatchCharacterIsTalaPlayer(memory.data(),0x35000)==(peer_choice>=7));
  float neck=0,head=0;assert(DarkwatchCharacterNeckLengths(memory.data(),0x35000,neck,head));
  memory[peer_record+0x128]=1;assert(!DarkwatchCharacterNeckLengths(memory.data(),0x35000,neck,head));
  memory[peer_record+0x128]=0;W(peer_record+0x10C,2);assert(!DarkwatchCharacterNeckLengths(memory.data(),0x35000,neck,head));
  W(peer_record+0x10C,peer);W(peer_record+0x118,0);assert(!DarkwatchCharacterNeckLengths(memory.data(),0x35000,neck,head));
  W(0x40000+local*0x130+0x114,1);SpawnFrame(c,0);ExpectSpawn(c,nullptr);
  Finish(c);assert(online_ordinal==2);++cases;
 }
 // A stock campaign has two peers but no replacement templates or handles.
 for(unsigned local=0;local<2;++local)for(bool valid:{false,true}){
  Setup(1,true);online=true;online_local=local;content=false;original=valid;
  choices={C::Jericho,C::Cassidy};auto c=Context();DarkwatchCharacterMissionBegin(c,memory.data());
  assert(!mission&&!versus_mission);
  ExpectRoute(c,"streaming/set0_resources.str",valid?"streaming/set0_resources_cassidy.str":"streaming/set0_resources.str");
  const std::string root="levels/singleplayer/wrongtrain/";
  const auto path=root+"streaming/wrongtrain_a";
  ExpectRoute(c,path+"Audio.str",path+(valid?"Audio_jericho.str":"Audio.str"));
  ExpectRoute(c,path+"_coopAudio.str",path+(valid?"_coopAudio_jericho.str":"_coopAudio.str"));
  for(const auto& stock:{path+"_resources.bxml",path+"_streamfile.str",root+"resources/audio/wrongtrain_a.bblf",root+"streaming/unknownAudio.str"})
   ExpectRoute(c,stock,stock);
  assert(DarkwatchCharacterPrepareOnline(c,memory.data())==valid);
  assert(held.empty()&&bool(DarkwatchCharacterUnavailablePlayers())==!valid);
  SpawnFrame(c,0);ExpectSpawn(c,nullptr);
  Finish(c);ExpectRoute(c,path+"Audio.str",path+"Audio.str");++cases;
 }
 // Remote campaign secondary motion uses both agreed roster records, even with category 0.
 for(unsigned first=0;first<10;++first)for(unsigned second=0;second<10;++second)for(unsigned local=0;local<2;++local){
  Setup(1,false);online=true;online_local=local;choices={C(first),C(second)};auto c=Context();
  DarkwatchCharacterMissionBegin(c,memory.data());
  // Native remote campaign ActorDOs remain category 0 after binding.
  const auto peer=1-local, peer_choice=peer?second:first;
  W(0x20050,2);W(0x20054,0x40000);
  for(unsigned i=0;i<2;++i){const auto row=0x40000+i*0x130;W(row+0x10C,i);W(row+0x114,i==local?0:~0u);W(row+0x128,i==local);W(row+0x118,i==peer?0x35000:0);}
  Name(0x35050,0x36000,peer_choice?presentations[peer_choice].coop:"JerichoCoop");W(0x35098,0);
  assert(DarkwatchCharacterIsCassidyPlayer(memory.data(),0x35000)==(peer_choice==1||peer_choice==2));
  assert(DarkwatchCharacterIsTalaPlayer(memory.data(),0x35000)==(peer_choice>=7));
  float neck,head;assert(DarkwatchCharacterNeckLengths(memory.data(),0x35000,neck,head));
  W(0x40000+peer*0x130+0x118,0);assert(!DarkwatchCharacterNeckLengths(memory.data(),0x35000,neck,head));
  Finish(c);++cases;
 }
 // Unagreed online and missing-content missions do not enable replacement.
 for(unsigned failure=0;failure<2;++failure){Versus(2);if(failure)content=false;else memory[0x2000C]=1;
  auto c=Context();DarkwatchCharacterMissionBegin(c,memory.data());assert(!versus_mission);Finish(c);}
 std::printf("%u versus native handle, controller ownership, snapshot and file-route cases passed\n",cases);
}
'''

class VersusRuntimeTests(unittest.TestCase):
    def test_native_loading(self):
        self.assertEqual(hashlib.sha256((ROOT/'game_files/default.xbe').read_bytes()).hexdigest(),XBE_SHA256)
        addresses=[0x1BD8E1,0x1BD8FE,0x2172F1,0x1BC6DA,0x1BD28C,0x1BD2CB,0x204FCE,0x1BD34F]
        bodies={}
        for path in (ROOT/'xbexbe/generated/game').glob('x86_recomp.*.cpp'):
            source=path.read_text()
            for address in addresses:
                marker=f'X86_FUNC(__imp__sub_{address:08X}) {{'
                if marker in source:
                    bodies[address]=function(source,marker).replace(f'__imp__sub_{address:08X}',f'sub_{address:08X}')
        self.assertEqual(set(bodies),set(addresses))
        native='\n'.join(f'X86_EXTERN_FUNC(sub_{a:08X});' for a in addresses)+'\n'+'\n'.join(bodies.values())
        source=(ROOT/'tests/versus_runtime_fixture.cpp').read_text().replace('// ORIGINAL_NATIVE_BODIES',native)+MAIN
        with tempfile.TemporaryDirectory(dir=ROOT/'build',prefix='versus-runtime-') as tmp:
            folder=Path(tmp);cpp=folder/'test.cpp';cpp.write_text(source)
            built=subprocess.run([shutil.which('clang++'),'-std=c++20','-O1','-march=x86-64-v2',
                '-I',str(ROOT/'third_party/XboxXBERecomp/runtime'),'-I',str(ROOT/'xbexbe/src'),
                str(cpp),'-o',str(folder/'test.exe')],capture_output=True,text=True,timeout=90)
            self.assertEqual(built.returncode,0,built.stdout+built.stderr)
            ran=subprocess.run([str(folder/'test.exe')],capture_output=True,text=True,timeout=90)
            self.assertEqual(ran.returncode,0,ran.stdout+ran.stderr)
            print(ran.stdout.strip())
