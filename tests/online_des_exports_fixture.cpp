#undef NDEBUG
#include "xbe_online_des.h"
#include <cassert>
#include <cstdio>
std::array<uint8_t,4096> ram{};
namespace mem {bool IsCommitted(uint32_t p){return p<4096;}}
void* HostPtr(uint32_t p){assert(p<ram.size());return ram.data()+p;}
#define KERNEL_EXPORT(ord,name,count) uint32_t name(std::array<uint32_t,count> a)
static void* DesBuffer(uint32_t address,uint32_t size) {
    if(!size)return nullptr;
    const uint64_t end=uint64_t(address)+size;
    if(!address||end>0x100000000ull)throw std::invalid_argument("Invalid Xbox DES guest range");
    for(uint64_t page=address&~uint64_t(4095);page<end;page+=4096)
        if(!mem::IsCommitted(uint32_t(page)))throw std::invalid_argument("Unmapped Xbox DES guest range");
    return HostPtr(address);
}
KERNEL_EXPORT(346, XcDESKeyParity, 2) {
    trial_des::Parity(static_cast<uint8_t*>(DesBuffer(a[0],a[1])), a[1]); return 0;
}
KERNEL_EXPORT(347, XcKeyTable, 3) {
    trial_des::KeyTable(a[0], DesBuffer(a[1],a[0]?384:128), DesBuffer(a[2],a[0]?24:8)); return 0;
}
KERNEL_EXPORT(348, XcBlockCrypt, 5) {
    trial_des::Crypt(a[0], 8, DesBuffer(a[1],8), DesBuffer(a[2],8), DesBuffer(a[3],a[0]?384:128), a[4], nullptr); return 0;
}
KERNEL_EXPORT(349, XcBlockCryptCBC, 7) {
    if(!a[1])return 0;
    trial_des::Crypt(a[0], a[1], DesBuffer(a[2],a[1]), DesBuffer(a[3],a[1]), DesBuffer(a[4],a[0]?384:128), a[5], static_cast<uint8_t*>(DesBuffer(a[6],8))); return 0;
}


int main(){
    const uint8_t raw[]={0x13,0x34,0x57,0x79,0x9b,0xbc,0xdf,0xf1};
    const uint8_t plain[]={1,0x23,0x45,0x67,0x89,0xab,0xcd,0xef};
    const uint8_t cipher[]={0x85,0xe8,0x13,0x54,0x0f,0x0a,0xb4,0x05};
    ram.fill(0xa5);std::memcpy(HostPtr(64),raw,8);std::memcpy(HostPtr(80),plain,8);
    XcDESKeyParity({64,8});assert(!std::memcmp(HostPtr(64),raw,8)&&ram[63]==0xa5&&ram[72]==0xa5);
    XcKeyTable({0,128,64});assert(ram[127]==0xa5&&ram[256]==0xa5);
    XcBlockCrypt({0,512,80,128,1});assert(!std::memcmp(HostPtr(512),cipher,8)&&ram[511]==0xa5&&ram[520]==0xa5);
    std::memset(HostPtr(600),0,8);XcBlockCryptCBC({0,8,512,80,128,1,600});assert(!std::memcmp(HostPtr(512),cipher,8)&&!std::memcmp(HostPtr(600),cipher,8));
    std::memset(HostPtr(600),0,8);XcBlockCryptCBC({0,8,512,512,128,0,600});assert(!std::memcmp(HostPtr(512),plain,8)&&!std::memcmp(HostPtr(600),cipher,8));
    assert(ram[599]==0xa5&&ram[608]==0xa5);
    auto before=ram;bool rejected=false;
    try{XcDESKeyParity({4095,2});}catch(const std::invalid_argument&){rejected=true;}assert(rejected&&ram==before);
    rejected=false;try{XcKeyTable({1,0xfffffff0,64});}catch(const std::invalid_argument&){rejected=true;}assert(rejected&&ram==before);
    std::puts("PASS emitted DES kernel exports: argument order, bounds, in-place and feedback");
}
