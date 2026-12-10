#include "cpu/x86_context.h"
#include "kernel/kernel.h"
#include "kernel/memory.h"
#include "online_native_setup.h"
#include <cstring>

#if defined(DARKWATCH_PRIVATE_ONLINE) || defined(DARKWATCH_ONLINE)
namespace darkwatch::native_setup {
namespace {
enum class Phase { Idle, Requested, Opening, Editing, Closing, Complete };
std::recursive_mutex mutex;
Phase phase=Phase::Idle;
system_link::Mode mode=system_link::Mode::Campaign;
bool service=false;
uint32_t root=0,depth=0,page=0,thread=0;
lobby::Config chosen;
bool Span(const uint8_t* base,uint64_t at,uint64_t size){
    if(base!=kernel::g_base||!at||at+size>(uint64_t(1)<<32))return false;
    for(auto p=at&~uint64_t(mem::kPage-1);p<at+size;p+=mem::kPage)
        if(!mem::IsCommitted(uint32_t(p)))return false;
    return true;
}
uint32_t Word(const uint8_t* base,uint64_t at){uint32_t v=0;if(Span(base,at,4))std::memcpy(&v,base+at,4);return v;}
bool String(const uint8_t* base,uint32_t ref,std::string& value){
    const auto ptr=Word(base,ref);value.clear();if(!ptr)return false;
    for(unsigned i=0;i<=80;++i){if(!Span(base,uint64_t(ptr)+2+i,1))return false;const char c=base[ptr+2+i];if(!c)return !value.empty();value+=c;}
    return false;
}
bool Owned(const X86Context& ctx,const uint8_t* base){
    return phase==Phase::Editing&&ctx.thread_handle==thread&&Word(base,0x4AD664)==root&&
        Word(base,root+8)>depth&&Word(base,root+8)<=depth+2&&Word(base,root+12+depth*4)==page;
}
void Restore(const char* notice){
    phase=Phase::Idle;page=0;system_link::Status(notice,false,true);system_link::Open(mode);
}
}
bool Begin(system_link::Mode selected,bool online){
    std::lock_guard lock(mutex);
    if(phase!=Phase::Idle||!system_link::Snapshot().can_start)return false;
    mode=selected;service=online;chosen={};phase=Phase::Requested;
    system_link::menu_visible=false;return true;
}
std::optional<bool> TakeCompleted(){
    std::lock_guard lock(mutex);if(phase!=Phase::Complete)return {};
    phase=Phase::Idle;system_link::HostConfig(chosen);return service;
}
}
void DarkwatchOnlineNativeSetupTick(const X86Context& ctx,uint8_t* base){
    using namespace darkwatch::native_setup;
    std::lock_guard lock(mutex);
    if(phase==Phase::Idle||phase==Phase::Complete)return;
    const auto loader=Word(base,0x4ACFBC),game=Word(base,0x4AC9A0);
    if(ctx.esp<0x2000||!Span(base,ctx.esp-0x2000,0x2000))return;
    if(Word(base,loader+8)!=1||Word(base,loader+0xC)!=7||!Span(base,game,0x138)||base[game+0xC]){
        Restore("Return to the main menu before configuring a match.");return;
    }
    auto call=ctx;call.esp-=0x100;
    if(phase==Phase::Requested){
        root=Word(base,0x4AD664);depth=Word(base,root+8);thread=ctx.thread_handle;
        if(!Span(base,root,0xA0)||depth>6){Restore("Could not open native match settings.");return;}
        const uint32_t name=ctx.esp-16,alias=ctx.esp-20;
        std::memset(base+alias,0,8);
        phase=Phase::Opening;
        call.ecx=name;kernel::CallGuest(call,0x138FA,{mode==darkwatch::system_link::Mode::Campaign?0x4297B0u:0x4297F0u});
        page=kernel::CallGuest(call,0xE4BDD,{name,alias});
        call.ecx=name;kernel::CallGuest(call,0x11C1A,{});
        if(!page||Word(base,root+8)!=depth+1){Restore("Could not open native match settings.");return;}
        phase=Phase::Editing;return;
    }
    if(ctx.thread_handle!=thread||Word(base,0x4AD664)!=root)return;
    if(phase==Phase::Closing){
        // Pop only the pages opened by this request. Native destructors still
        // own widgets and references; their load flags were never armed.
        auto count=Word(base,root+8);
        if(count<depth||count>depth+2||(count>depth&&Word(base,root+12+depth*4)!=page)){
            Restore("Match setup changed. Please try again.");return;
        }
        while(Word(base,root+8)>depth)kernel::CallGuest(call,0xE4D03,{});
        phase=Phase::Complete;darkwatch::system_link::Open(mode);return;
    }
    if(phase==Phase::Editing&&Word(base,root+8)<=depth)Restore("Choose Host or Join.");
}
void DarkwatchOnlineChapterSetup(X86Context& ctx,uint8_t* base){
    using namespace darkwatch::native_setup;
    std::lock_guard lock(mutex);
    // Constructor precedes native initialization. Mode 1 lists whole chapters
    // and opens difficulty without changing saved checkpoint progress.
    if(phase==Phase::Opening&&mode==darkwatch::system_link::Mode::Campaign&&ctx.thread_handle==thread&&
       Word(base,ctx.esi)==0x429B80)ctx.edi=1;
}
void DarkwatchOnlineMatchSetup(X86Context& ctx,uint8_t* base){
    using namespace darkwatch::native_setup;
    std::lock_guard lock(mutex);
    if(phase!=Phase::Opening||mode!=darkwatch::system_link::Mode::Versus||ctx.thread_handle!=thread||
       Word(base,ctx.esi)!=0x429EE8)return;
    const auto settings=Word(base,ctx.esi+0x100),players=Word(base,settings+0x28);
    if(!Span(base,players,0xA8))return;
    auto call=ctx;call.ecx=players;kernel::CallGuest(call,0x1F0267,{2,2});
    call.ecx=players;kernel::CallGuest(call,0x1F0210,{2,1});
}
bool DarkwatchOnlineDifficultyCommit(X86Context& ctx,uint8_t* base){
    using namespace darkwatch::native_setup;
    std::lock_guard lock(mutex);
    if(!Owned(ctx,base)||mode!=darkwatch::system_link::Mode::Campaign||Word(base,ctx.esi)!=0x42A130||
       ctx.eax!=root+0x48)return false;
    darkwatch::lobby::Config config;
    config.difficulty=Word(base,ctx.eax+0xC);
    if(config.difficulty>3||!String(base,ctx.eax+4,config.level))return true;
    chosen=std::move(config);phase=Phase::Closing;return true;
}
bool DarkwatchOnlineMatchCommit(X86Context& ctx,uint8_t* base){
    using namespace darkwatch::native_setup;
    std::lock_guard lock(mutex);
    if(!Owned(ctx,base)||mode!=darkwatch::system_link::Mode::Versus||Word(base,ctx.esi)!=0x429FD4||
       Word(base,ctx.esi+8)!=page||ctx.ebp<0x34||!Span(base,ctx.ebp-0x34,0x28))return false;
    const auto params=ctx.ebp-0x34;
    darkwatch::lobby::Config config;
    config.mode=Word(base,params+0x20);config.time=Word(base,params+0x10);config.score=Word(base,params+0x14);
    config.teams=base[params+0x24]!=0;
    if(config.mode<1||config.mode>5||!String(base,params,config.level))return true;
    chosen=std::move(config);phase=Phase::Closing;return true;
}
#else
void DarkwatchOnlineChapterSetup(X86Context&,uint8_t*){}
void DarkwatchOnlineMatchSetup(X86Context&,uint8_t*){}
bool DarkwatchOnlineDifficultyCommit(X86Context&,uint8_t*){return false;}
bool DarkwatchOnlineMatchCommit(X86Context&,uint8_t*){return false;}
#endif
