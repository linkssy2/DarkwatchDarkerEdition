#include "common/coop.h"
#include "core/input.h"
#include "cpu/x86_context.h"
#include "kernel/memory.h"
#include <cstring>
#if defined(DARKWATCH_PRIVATE_ONLINE) || defined(DARKWATCH_ONLINE)
#include "kernel/kernel.h"
#include "online_guide/xbe_online_guest_net.h"
#include "online_system_link.h"
X86_EXTERN_FUNC(__imp__sub_000EA939);
#endif

namespace {
bool HasLiteral(const X86Context& ctx, const uint8_t* base, uint32_t expected) {
    if (!base || !ctx.esp || uint64_t(ctx.esp)+4 > (uint64_t(1)<<32) ||
        !mem::IsCommitted(ctx.esp) || !mem::IsCommitted(ctx.esp+3)) return false;
    uint32_t value;
    std::memcpy(&value,base+ctx.esp,4);
    return value == expected;
}
void ReplaceLiteral(X86Context& ctx, uint8_t* base, uint32_t expected, uint32_t replacement) {
    if (HasLiteral(ctx,base,expected)) std::memcpy(base+ctx.esp,&replacement,4);
}
}

// v2.0 coop.ips frontend edits, applied before the original owned-string APIs.
void DarkwatchCoopLabel(X86Context& ctx, uint8_t* base) {
    ReplaceLiteral(ctx,base,0x429868,0x42A688); // XBL_XboxLive -> GEN_COOP
}
void DarkwatchCoopProfile(X86Context& ctx, uint8_t* base) {
    if (HasLiteral(ctx,base,0x4298F8)) {
        // Reserve the PC slot before versus scans devices, including later hot-plugs.
        input::SetSinglePlayerController(false);
        input::SetCoopKeyboard(!input::GetLastDevice().controller);
    }
    ReplaceLiteral(ctx,base,0x4298F8,0x429918); // Xbox local profile-selection page.
}
void DarkwatchCoopCallback(X86Context& ctx, uint8_t*) {
    if(ctx.esi==0xEA88F) ctx.esi=0xEA939;
}
void DarkwatchOnlineModeEntry(X86Context& ctx, uint8_t* base) {
#if defined(DARKWATCH_PRIVATE_ONLINE) || defined(DARKWATCH_ONLINE)
    // Append to the native modal; its existing input, ownership and dismissal stay native.
    if (ctx.esi != 0xEA939 || !ctx.ebx || !ctx.edi || base != kernel::g_base || ctx.esp < 0x1000) return;
    for (uint32_t p=ctx.esp-0x1000;p<ctx.esp;p+=mem::kPage)
        if (!mem::IsCommitted(p)) return;
    if (!mem::IsCommitted(ctx.ebx) || !mem::IsCommitted(ctx.ebx+0x9F) || !mem::IsCommitted(ctx.edi)) return;
    // Native dialog width (+9C) is consumed by its normal layout pass.
    const float width=.86f;std::memcpy(base+ctx.ebx+0x9C,&width,4);
    const uint32_t name=ctx.esp-16, label=ctx.esp-64;
    X86Context call=ctx;call.esp-=128;
    for (const char* caption : {"~SPLIT SCREEN MULTIPLAYER", "~ONLINE MULTIPLAYER"}) {
        std::memset(base+name,0,4);std::strcpy(reinterpret_cast<char*>(base+label),caption);
        call.ecx=name;kernel::CallGuest(call,0x138FA,{label});
        call.ecx=ctx.ebx;kernel::CallGuest(call,0x1EC330,{name,0x42A65C,ctx.edi,0xEA939,0,1});
        call.ecx=name;kernel::CallGuest(call,0x11C1A,{});
    }
#endif
}
#if defined(DARKWATCH_PRIVATE_ONLINE) || defined(DARKWATCH_ONLINE)
void DarkwatchOnlineModeLabel(X86Context& ctx, uint8_t* base) {
    if (base != kernel::g_base || !ctx.esp || !mem::IsCommitted(ctx.esp) || !mem::IsCommitted(ctx.esp+3)) return;
    uint32_t literal=0;std::memcpy(&literal,base+ctx.esp,4);
    if (literal!=0x42A694 && literal!=0x42A664 && literal!=0x42A688) return;
    static uint32_t captions=0;
    if (!captions) {
        captions=mem::AllocSystem(64);
        if (!captions) return;
        std::strcpy(reinterpret_cast<char*>(base+captions),"~SPLIT SCREEN CO-OP");
        std::strcpy(reinterpret_cast<char*>(base+captions+32),"~ONLINE CO-OP");
    }
    const uint32_t replacement=captions+(literal==0x42A688?32:0);
    std::memcpy(base+ctx.esp,&replacement,4);
}
X86_FUNC(sub_000EA939) {
    if (base==kernel::g_base && ctx.esp && uint64_t(ctx.esp)+12 < (uint64_t(1)<<32) &&
        mem::IsCommitted(ctx.esp) && mem::IsCommitted(ctx.esp+11)) {
        uint32_t index=0;std::memcpy(&index,base+ctx.esp+4,4);
        if(index==1 || index==3){
            darkwatch::system_link::Open(index==1?darkwatch::system_link::Mode::Campaign:darkwatch::system_link::Mode::Versus);
            ctx.eax=(ctx.eax&~255u)|1;ctx.esp+=12;return;
        }
        if(index==0 || index==2){
            const uint32_t native=index==0?1:0;std::memcpy(base+ctx.esp+4,&native,4);
            __imp__sub_000EA939(ctx,base);return;
        }
    }
    __imp__sub_000EA939(ctx,base);
}
#endif
void DarkwatchCoopEnter(X86Context& ctx, uint8_t* base) {
    if (HasLiteral(ctx,base,0x4298B8)) {
        input::SetSinglePlayerController(false);
        input::SetCoopKeyboard(!input::GetLastDevice().controller);
    }
}
void DarkwatchCoopTextureQuality(X86Context& ctx, uint8_t* base) {
    // Keep the full single-player dictionary; the optional HD pack still overrides it.
    if (ctx.esi == 1) ReplaceLiteral(ctx,base,1,0);
}
void DarkwatchCoopParticipants(X86Context& ctx, uint8_t* base) {
    if (!base || ctx.ebp < 0x84 || !ctx.esi || ctx.esi > 0xFFFFFFFC ||
        ctx.ebx != 0 || (ctx.edi != 0 && ctx.edi != 0x20) ||
        ctx.eax != ctx.ebp-0xC || ctx.esp != ctx.ebp-0x84 ||
        !mem::IsCommitted(ctx.esi) || !mem::IsCommitted(ctx.esi+3) ||
        !mem::IsCommitted(ctx.ebp-0xC) || !mem::IsCommitted(ctx.ebp-5)) return;
    uint32_t vtable, count;
    std::memcpy(&vtable,base+ctx.esi,4);
    std::memcpy(&count,base+ctx.ebp-8,4);
    if (vtable != 0x429D38 || base[ctx.ebp-0xC] != 0xF || count != 4) return;
    // This page creates two players; unused ports must not trigger disconnect prompts.
    base[ctx.ebp-0xC] = 3;
    count = 2;
    std::memcpy(base+ctx.ebp-8,&count,4);
}
namespace darkwatch {
void ResetCoopInput() {
    input::SetCoopKeyboard(false);
    input::SetSinglePlayerController(true);
}
}

#if !defined(DARKWATCH_PRIVATE_ONLINE) && !defined(DARKWATCH_ONLINE)
void DarkwatchOnlineModeLabel(X86Context&, uint8_t*) {}
#endif
