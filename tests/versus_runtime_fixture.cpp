// Maintained resident-resource fixture, shared contracts with character runtime tests.

#include <cassert>
#include <cstdio>
#include <cstdlib>
#include <map>
#include <set>
#include "common/character_runtime.cpp"
static unsigned secondary_resets=0;
void DarkwatchCharacterSecondaryReset(){++secondary_resets;}
void DarkwatchResetRespawnWeapons(){}
static unsigned weapon_choice_resets=0;
void DarkwatchResetWeaponChoices(){++weapon_choice_resets;}
void DarkwatchResetSightMode(){}
#include "common/character_melee.cpp"
static std::array<uint8_t, 0x800000> memory;
uint8_t* kernel::g_base = memory.data();
static std::array<darkwatch::settings::Character,2> choices{};
std::array<darkwatch::settings::Character,2> darkwatch::settings::characters(){return choices;}
static std::array<darkwatch::settings::Character,4> versus_choices{};
std::array<darkwatch::settings::Character,4> darkwatch::settings::versus_characters(){return versus_choices;}
static bool online=false;
static unsigned online_local=0;
bool DarkwatchOnlineCharacterChoices(const X86Context&,const uint8_t*,uint32_t game,
 std::array<darkwatch::settings::Character,2>& selected,unsigned& local){
 assert(game==0x20000);if(!online)return false;selected=choices;local=online_local;return true;
}
static bool content=true, audio=true, original=false;
bool DarkwatchOriginalContentReady(){return original;}
bool DarkwatchCharacterContentReady(){return content;}
bool DarkwatchCharacterAudioReady(uint8_t*,const char** failure,bool){if(!audio&&failure)*failure="bank-state";return audio;}
void DarkwatchCharacterVoiceMelee(X86Context&,uint8_t*){}
static unsigned melee_calls=0, melee_strings=0;
static std::vector<std::string> errors;
void logx::Write(Level level,const char* format,...){
 assert(level==Level::Error);char text[512];va_list args;va_start(args,format);
 const int size=std::vsnprintf(text,sizeof(text),format,args);va_end(args);
 assert(size>=0&&size<int(sizeof(text)));errors.emplace_back(text);
}
bool mem::IsCommitted(uint32_t va){return va<memory.size();}
[[noreturn]] void x86_trap(X86Context&,uint32_t,const char*){std::abort();}
uint32_t x86_mmio_read32(X86Context&,uint32_t){std::abort();}
X86_EXTERN_FUNC(sub_001BD8E1);
X86_EXTERN_FUNC(sub_001BD8FE);
X86_EXTERN_FUNC(sub_002172F1);
static uint32_t R(uint32_t p){uint32_t v;std::memcpy(&v,memory.data()+p,4);return v;}
static uint16_t R16(uint32_t p){uint16_t v;std::memcpy(&v,memory.data()+p,2);return v;}
static void W(uint32_t p,uint32_t v){std::memcpy(memory.data()+p,&v,4);}
static uint32_t next_handle=0x600000, typed_calls=0, releases=0, fail_at=~0u;
static std::map<uint32_t,uint32_t> native_handles;
void x86_icall(X86Context& c,uint8_t* base,uint32_t target){
 if(target==0x1BD8E1){sub_001BD8E1(c,base);return;}
 if(target==0x2172F1){sub_002172F1(c,base);return;}
 if(target==0x1B54C){c.esp+=8;return;}
 if(target==0x6F2000){
  const uint32_t data=c.ecx, record=R(data+8), original_stack=c.esp;
  assert(native_handles.erase(data)==1); ++releases;
  c.esp-=8;W(c.esp,0xFEED);W(c.esp+4,data);c.ecx=record;
  sub_001BD8FE(c,base); assert(c.esp==original_stack);
  c.esp+=8;c.eax=data;return;
 }
 bool known=false;for(auto t:types)known|=target==t.accessor;assert(known);
 ++typed_calls;
 if(typed_calls==fail_at){c.eax=0;c.esp+=4;return;}
 const uint32_t data=next_handle;next_handle+=32;
 assert(next_handle<0x6F0000);W(data,0x6F1000);W(data+4,0);W(data+8,c.ecx);
 native_handles[data]=c.ecx;c.eax=data;c.esp+=4;
}
uint32_t kernel::CallGuest(X86Context& c,uint32_t target,const uint32_t* args,size_t count){
 if(target==0x138FA){assert(count==1);W(c.ecx,args[0]);++melee_strings;return c.ecx;}
 if(target==0x15201){
  assert(count==8&&args[1]==0x35000&&!args[4]&&args[5]==0x3F800000&&!args[6]&&args[7]==1);
  const bool tala=DarkwatchCharacterIsTalaPlayer(memory.data(),args[1]);
  assert(!std::strcmp((char*)memory.data()+R(args[2]),tala?"TALA":"CASSIDY"));
  assert(!std::strcmp((char*)memory.data()+R(args[3]),tala?"TALA_ATTACK":"CASS_ATTK"));
  W(args[0],0x37000);W(args[0]+4,0x37004);W(args[0]+16,0);++melee_calls;return args[0];
 }
 if(target==0x1CA04){assert(count==1&&c.ecx==0x37004);W(args[0],0);W(args[0]+4,0);return 0;}
 if(target==0x11C1A){assert(!count&&melee_strings);--melee_strings;W(c.ecx,0);return 0;}
 assert(count==0);const auto before=c.esp;c.esp-=4;W(c.esp,0xFEED);
 x86_icall(c,g_base,target);assert(c.esp==before);return c.eax;
}

// ORIGINAL_NATIVE_BODIES

static void Name(uint32_t slot,uint32_t text,const char* name){W(slot,text);Write(memory.data(),text,uint16_t(1));std::strcpy((char*)memory.data()+text+2,name);}
static X86Context Context(){X86Context c{};c.ebp=0x710000;c.esp=c.ebp-0xD0;c.esi=0x20000;c.eax=99;c.ebx=72;c.ecx=84;c.edx=63;c.cf=1;c.st[0]=3.5;return c;}
static void Setup(unsigned count,bool coop){
 // Size the synthetic native buckets from the admitted dependency set. The
 // character animation pack can grow without changing the game's hash table.
 static const unsigned bucket_capacity=[](){
  std::array<unsigned,257> counts{};
  for(const auto& d:versus_dependencies)++counts[((d.type+11)^17^d.hash)%counts.size()];
  return *std::max_element(counts.begin(),counts.end());
 }();
 assert(bucket_capacity>0&&bucket_capacity<=4096);
 assert(0x100000+std::size(versus_dependencies)*32<=0x200000);
 assert(0x200000+257*24*bucket_capacity<=0x400000);
 assert(held.empty());memory.fill(0);next_handle=0x600000;typed_calls=releases=0;fail_at=~0u;
 native_handles.clear();errors.clear();owner=0;mission=0;versus_mission=0;mission_mode=0;content=audio=true;online=original=false;
 W(0x2004C,count);W(0x200EC,0);W(0x4AC17C,0x500000);W(0x4AD370,0x30000);
 Name(0x20000,0x32000,"WrongTrain");
 W(0x500000,0x510000);W(0x500004,257);W(0x500060,17);W(0x6F1000,0x6F2000);
 const char* names[]={"JerichoVersus","CassidySolo","CassidySoloHands","CassidyPlayerTwo","CassidyPlayerTwoHands","JerichoCoop","ChazHands",
                     "CassidySpectralPlayerTwo","CassidySpectralHands","CassidySpectralSolo","CassidySpectralSoloHands",
                     "CivilianJerichoSolo","CivilianJerichoCoop","TrooperSolo","TrooperCoop","BlueTrooperSolo","BlueTrooperCoop",
                     "RedTrooperSolo","RedTrooperCoop","TalaSolo","TalaCoop","TalaSoloHands","TalaCoopHands",
                     "VampireTalaSolo","VampireTalaCoop","VampireTalaSoloHands","VampireTalaCoopHands",
                     "BossTalaSolo","BossTalaCoop","BossTalaSoloHands","BossTalaCoopHands",
                     "CivilianJerichoHands","BlueTrooperHands","RedTrooperHands"};
 Write(memory.data(),0x30008,uint16_t(std::size(names)));W(0x3000C,0x30100);
 for(unsigned i=0;i<std::size(names);++i){uint32_t a=0x30400+i*32;W(0x30100+4*i,a);Name(a,0x33000+i*96,names[i]);memory[a+0x13]=1;}
 Write(memory.data(),0x30014,uint16_t(coop));W(0x30018,0x30200);
 if(coop){Name(0x30200,0x31800,"Chaz");Name(0x30204,0x31840,"CoOpChaz");}
 for(unsigned i=0;i<std::size(types);++i){W(types[i].id,i+11);W(types[i].vtable+4,types[i].accessor);W(types[i].vtable+8,0x1B54C);}
 for(unsigned i=0;i<std::size(versus_dependencies);++i){
  const auto d=versus_dependencies[i];uint32_t type=d.type+11, bucket=(type^17^d.hash)%257;
  uint32_t head=0x510000+8*bucket,rowbase=0x200000+bucket*24*bucket_capacity,record=0x100000+i*32;
  auto count=R16(head);assert(count<bucket_capacity);Write(memory.data(),head,uint16_t(count+1));W(head+4,rowbase);
  const auto row=rowbase+24*count;W(row+4,type);W(row+8,17);W(row+12,d.hash);W(row+16,record);
  W(record,types[d.type].vtable);Write(memory.data(),record+4,uint16_t(1));W(record+8,3);W(record+12,0);
 }
}
static void SpawnFrame(X86Context& c,unsigned ordinal,unsigned id=0){c.edi=ordinal;W(c.esp,0x425814);W(c.ebp+8,id);W(c.ebp+0x10,0x20000);W(c.ebp-8,0x20040);}
static uint32_t NativeFind(uint32_t type,uint32_t group,uint32_t hash){X86Context c{};c.ecx=0x500000;c.esp=0x700000;W(c.esp,0xFEED);W(c.esp+4,0x40000);W(0x40004,type);W(0x40008,group);W(0x4000C,hash);sub_001BD34F(c,memory.data());assert(c.esp==0x700008);return R(c.eax);}
static void ExpectSpawn(X86Context& c,const char* name){auto before=c;DarkwatchCharacterSpawn(c,memory.data());assert(std::memcmp(&before,&c,sizeof(c))==0);if(name){assert(R(c.esp)==c.ebp-0xC0);assert(std::strcmp((char*)memory.data()+R(c.esp),name)==0);}else assert(R(c.esp)==0x425814);}
static void Finish(X86Context& c){auto end=c;end.ecx=0x20000;const auto weapon_resets=weapon_choice_resets;const bool owns_mission=owner==end.ecx;DarkwatchCharacterMissionEnd(end,memory.data());assert(weapon_choice_resets==weapon_resets+(owns_mission?1:0));assert(held.empty()&&native_handles.empty());for(unsigned i=0;i<std::size(versus_dependencies);++i){assert(R16(0x100004+i*32)==1);assert(R(0x10000C+i*32)==0);}}
static void ExpectRoute(X86Context& c,const std::string& input,const std::string& output){
 const uint32_t buffer=c.ebp-0x108;assert(input.size()<=256);std::memset(memory.data()+buffer,0xCD,288);
 std::memcpy(memory.data()+buffer,input.c_str(),input.size()+1);const auto before=c;
 std::array<uint8_t,32> tail;std::memcpy(tail.data(),memory.data()+buffer+256,tail.size());
 DarkwatchCharacterFile(c,memory.data());assert(std::memcmp(&before,&c,sizeof(c))==0);
 if(std::strcmp((char*)memory.data()+buffer,output.c_str()))std::fprintf(stderr,"Route %s: expected %s, got %s\n",input.c_str(),output.c_str(),(char*)memory.data()+buffer);
 assert(std::strcmp((char*)memory.data()+buffer,output.c_str())==0);
 assert(!std::memcmp(tail.data(),memory.data()+buffer+256,tail.size()));
}
static void ExpectPlayerHooks(const char* name,bool cassidy,bool added=false,bool tala=false){
 Name(0x35050,0x36000,name);W(0x35098,9);W(0x35068,123);W(0x3506C,456);
 assert(DarkwatchCharacterIsCassidyPlayer(memory.data(),0x35000)==cassidy);
 assert(DarkwatchCharacterIsTalaPlayer(memory.data(),0x35000)==tala);
 auto c=Context();c.esp=c.ebp-0x34;c.edi=0x36100;
 Name(c.edi,0x36200,"Civ_cloak");W(c.ebp+8,0x35000);W(c.ebp+12,c.edi);W(c.ebp-4,0);
 const uint32_t args[]{c.edi,123,456,1,1,c.ebp-4,1};std::memcpy(memory.data()+c.esp,args,sizeof(args));
 auto before=c;assert(DarkwatchCharacterCostume(c,memory.data())==(cassidy||added));if(cassidy||added)before.eax=0;
 assert(!std::memcmp(&before,&c,sizeof(c)));
 c=Context();c.esi=0x36300;W(c.ebp-0x14,0x36400);W(0x3640C,c.esi);W(0x36458,0x35000);
 W(c.esp,c.esi);W(c.ebp-8,0x36500);W(0x36504,0x17C);before=c;const auto calls=melee_calls;
 assert(DarkwatchCharacterMelee(c,memory.data())==((cassidy||tala)&&audio));
 assert(!std::memcmp(&before,&c,sizeof(c))&&!melee_strings&&melee_calls==calls+((cassidy||tala)&&audio));
 // The same name on an NPC never gets a player effort vocal.
 W(0x35098,7);assert(!DarkwatchCharacterIsCassidyPlayer(memory.data(),0x35000));
 assert(!DarkwatchCharacterIsTalaPlayer(memory.data(),0x35000));
 assert(!DarkwatchCharacterMelee(c,memory.data()));
}
