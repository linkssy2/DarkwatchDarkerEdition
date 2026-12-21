#include "graphics_view.h"
#include "cpu/x86_ops.h"
#include "kernel/memory.h"
#include <array>
#include <chrono>
#include <cmath>
#include <cstring>

X86_EXTERN_FUNC(__imp__sub_001DB13A);
X86_EXTERN_FUNC(sub_000138FA);
X86_EXTERN_FUNC(sub_00011C1A);
X86_EXTERN_FUNC(sub_0001CA04);

namespace {
bool Valid(uint64_t p, size_t n) {
    if (!p || p+n > (1ull<<32)) return false;
    for (auto page=p & ~uint64_t(mem::kPage-1); page<p+n; page+=mem::kPage)
        if (!mem::IsCommitted(uint32_t(page))) return false;
    return true;
}
uint32_t Word(const uint8_t* base, uint64_t p) {
    uint32_t v=0;
    if (Valid(p,4)) std::memcpy(&v,base+p,4);
    return v;
}
using Vector = std::array<float,3>;
bool Unit(Vector& v) {
    const float len=std::sqrt(v[0]*v[0]+v[1]*v[1]+v[2]*v[2]);
    if (!std::isfinite(len) || len<0.001f) return false;
    for (auto& c:v) c/=len;
    return true;
}

// 65AB8 traces each pellet. 6593A uses a biased frame pointer and calls
// 1DB82A for actor hits. 65C77 is the separate scenery path.
[[clang::noinline]] void Spray(const X86Context& entry, uint8_t* base) {
    const uint64_t frame=entry.ebp, stack=entry.esp;
    if (Word(base,frame+4)!=0x65A7F || Word(base,frame+0x1C)!=23) return;
    const uint64_t actorFrame=Word(base,frame);
    if (!actorFrame || Word(base,actorFrame+0x50)!=0x65C4C) return;
    const uint64_t ray=Word(base,actorFrame+0x4C);
    if (!ray || Word(base,ray+4)!=0x65D24) return;
    const uint64_t projectile=Word(base,ray+0x10);
    if (!projectile || !Valid(projectile,0x24)) return;
    const auto point=Word(base,stack+16), direction=Word(base,ray+12);
    if (!Valid(point,12) || !Valid(direction,12)) return;
    Vector axis;
    std::memcpy(axis.data(),base+direction,12);
    if (!Unit(axis)) return;
    // Projectile template fields copied by 64E22. Shotgun emits 15 rays.
    const bool pellets=Word(base,projectile+0x20)>1;
    float damage;
    std::memcpy(&damage,base+projectile+0x14,4);
    if (!std::isfinite(damage) || damage<=0) return;
    const bool heavy=pellets || damage>=100.f;

    using Clock=std::chrono::steady_clock;
    // The ray excludes the shooter at 65B1D. Keep only its numeric identity
    // for a short cooldown so simultaneous local hits get separate bursts.
    struct Slot { uint32_t shooter; Clock::time_point next; };
    static thread_local std::array<Slot,4> slots{};
    const auto shooter=Word(base,ray+0x14);
    const auto now=Clock::now();
    Slot* available=nullptr;
    for (auto& slot:slots) {
        if (slot.next<=now) available=&slot;
        else if (slot.shooter==shooter) return;
    }
    if (!available) return;
    *available={shooter,now+std::chrono::milliseconds(pellets ? 48 : 32)};

    // Match the native transient particle call and release its temporary
    // handle exactly as at 1DB8AE. Never retain a guest pointer across shots.
    std::array<uint8_t,16384> saved;
    if (stack<=saved.size() || !Valid(stack-saved.size(),saved.size())) return;
    auto* scratch=base+stack-saved.size();
    std::memcpy(saved.data(),scratch,saved.size());
    struct Restore {
        uint8_t* scratch;
        const decltype(saved)& bytes;
        ~Restore(){std::memcpy(scratch,bytes.data(),bytes.size());}
    } restore{scratch,saved};
    const uint32_t out=(entry.esp-128)&~15u, name=out+16, text=out+32, vec=out+64, sp=out-64;
    constexpr char spray[]="squib_actor_bloody";
    std::memcpy(base+text,spray,sizeof(spray));
    auto call=entry;
    call.ecx=name; call.esp=sp;
    const uint32_t init[]{0,text};
    std::memcpy(base+sp,init,sizeof(init));
    sub_000138FA(call,base);
    if (!Word(base,name)) return;

    // Vary the cone independently of the game's simulation RNG.
    static thread_local uint32_t seed=0x8715ad13;
    for (unsigned i=0;i<(heavy ? 2u : 1u);++i) {
        Vector v=axis;
        for (float& c:v) {
            seed=1664525u*seed+1013904223u;
            c=c*(i ? 1.f : -1.f)+(float(seed>>16)/32768.f-1.f)*(i ? .35f : .16f);
        }
        if (!Unit(v)) break;
        std::memcpy(base+vec,v.data(),12);
        const uint32_t args[]{0x1DB8A5,out,Word(base,stack+8),name,point,vec,0,0,0};
        std::memcpy(base+sp,args,sizeof(args));
        call=entry;call.esp=sp;
        __imp__sub_001DB13A(call,base);
        if (auto handle=Word(base,out+4)) {
            const uint32_t unlink[]{0,out};
            std::memcpy(base+sp,unlink,sizeof(unlink));
            call=entry;call.esp=sp;call.ecx=handle;
            sub_0001CA04(call,base);
        } else break;
    }
    call=entry;call.esp=sp;call.ecx=name;
    std::memset(base+sp,0,4);
    sub_00011C1A(call,base);
}
}

X86_FUNC(sub_001DB13A) {
    if (!base || !darkwatch::view::EnhancedBlood() || Word(base,ctx.esp)!=0x1DB8A5) {
        __imp__sub_001DB13A(ctx,base);
        return;
    }
    const auto entry=ctx;
    __imp__sub_001DB13A(ctx,base);
    if (ctx.eax && Word(base,uint64_t(ctx.eax)+4)) Spray(entry,base);
}
