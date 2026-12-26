"""Native camera sweep/position routines with controlled collision geometry.

Checks render scoping and original aiming-state preservation, not live pixels.
"""
import hashlib
import mmap
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

try:
    from capstone import Cs, CS_ARCH_X86, CS_MODE_32
except ImportError:
    raise unittest.SkipTest("Install capstone for original camera checks")
from local_disc import XBE_SHA256, xbe_bytes
from test_xbexbe_io_apc import function

ROOT = Path(__file__).resolve().parents[1]
SDK = ROOT / "third_party/XboxXBERecomp/runtime"
WITNESSES = (
    (66, 0x216BCD, 0x216BE2, "66832dbde55c370c8f58283791231354ec5f9e8218c55691c78421d44b222313"),
    (33, 0x117690, 0x1176BA, "53258da4d79d6d93107c7556a7affed051f69eeb36b01fa2a9edcb7a7b012cae"),
    (17, 0x9EDE7, 0x9EE4A, "f11765f2bb38e1121bb67eebf358fedf79f694661323f54c88e44864692d6f78"),
    (21, 0xBD091, 0xBD125, "952409cbea6459c28c916a9f30b91fdbc0801431e12ba7c9ea4fa50d9fce0237"),
    (66, 0x216D9A, 0x216DB1, "341c784f2892115b859a0ab6a7a27d596a1e9163ef1149b051d5641ffe2be43b"),
    (66, 0x216B7C, 0x216BCD, "ebfb4565b10f742c5fa5c20410a8e49523f22b212e23368dfd971c066b981b1c"),
    (32, 0x10D320, 0x10D345, "3579fa0040089dcc7aaeccb2b6ef3a5b0470e46d7a4e77fe19accebc101394b9"),
    (32, 0x10C250, 0x10C30B, "17b13d9be7889b43e1959238141a98d7a9324743009862ee962e0abcdbf331c5"),
    (17, 0x9B54B, 0x9B5A3, "e9d6b524c8ecffb2b3c2d26bff51ab9162954fd31ef3fd87db18b69751389d18"),
    (2, 0x215A1, 0x215DC, "301112f4e2753636840c50980bf54d37077c66fd8cd49cdc218f29ac99c945d6"),
    (22, 0xBF198, 0xBF2BB, "7ac62b1a5550b28b0180b9e1ba901ea592d386eb8f168aab9d38725b4093a469"),
    (66, 0x216C25, 0x216C46, "1d8de31730d7b9f2482262809577f7d79504b7edf59f6534a17098ba70b24233"),
    (60, 0x1E89C0, 0x1E8A14, "ca4b5fcda45f9fc05f1ec7162e2d4c0c0075e401b4791c93ce99c504c0117b5c"),
)


def body(part, start):
    return function((ROOT / f"xbexbe/generated/game/x86_recomp.{part}.cpp").read_text(),
                    f"X86_FUNC(__imp__sub_{start:08X}) {{")


@unittest.skipUnless((ROOT / "game_files/default.xbe").is_file(), "Local disc extraction required")
class ThirdPersonCameraTests(unittest.TestCase):
    def test_original_ragdoll_root_and_world_translation(self):
        image = (ROOT / "game_files/default.xbe").read_bytes()
        self.assertEqual(hashlib.sha256(image).hexdigest(), XBE_SHA256)
        instructions = {}
        for start, end, digest in (
            (0x6F21F, 0x6F23D, "8489e040aab6aa86428ce0b7d3c150ec03aae11c01567ce5ebd79c9473f5645f"),
            (0x6D2CB, 0x6D2E0, "0db6696a29e2b234e9f5d342fe8a70bccb68881750088a5f6bb7ec4ad1b925f6"),
            (0x6DC45, 0x6DC58, "1c766f7a78cc053be72791ce5e134bbfe9f390c1f8813caf63bcf632c3d64ef0"),
        ):
            raw = xbe_bytes(image, start, end-start)
            self.assertEqual(hashlib.sha256(raw).hexdigest(), digest)
            decoded = list(Cs(CS_ARCH_X86, CS_MODE_32).disasm(raw, start))
            self.assertEqual(decoded[-1].address+decoded[-1].size, end)
            instructions.update({i.address: (i.mnemonic, i.op_str) for i in decoded})
        self.assertEqual(instructions[0x6F22D], ("cmp", "ecx, dword ptr [esp + 0x4c]"))
        self.assertEqual(instructions[0x6F231], ("jge", "0x6f23d"))
        self.assertEqual(instructions[0x6F23A], ("mov", "dword ptr [ecx + 0x30], eax"))
        self.assertEqual(instructions[0x6D2CB], ("mov", "eax, dword ptr [edi + 8]"))
        self.assertEqual(instructions[0x6D2CE], ("mov", "eax, dword ptr [eax + ebx*4]"))
        self.assertEqual(instructions[0x6D2D1], ("mov", "eax, dword ptr [eax + 0x3c]"))
        self.assertEqual(instructions[0x6D2D4], ("movaps", "xmm0, xmmword ptr [eax + 0xb0]"))
        self.assertEqual(instructions[0x6DC4A], ("mov", "eax, dword ptr [ebx + 0x30]"))
        self.assertEqual(instructions[0x6DC50], ("mov", "eax, dword ptr [ecx + eax*4]"))

    def test_native_first_person_body_pass_fields(self):
        image=(ROOT/'game_files/default.xbe').read_bytes()
        self.assertEqual(hashlib.sha256(xbe_bytes(image,0x82405,15)).hexdigest(), "26406e5fee9d8a15540b4472c72fef387a8333bc1f57988690a97e3b15054a2a")
        self.assertEqual(hashlib.sha256(xbe_bytes(image,0xAF619,6)).hexdigest(), "e6671b3b17597dee521e590508070d33388df63374429bbafaf6e11a70fea952")
        self.assertEqual(hashlib.sha256(xbe_bytes(image,0xAFEF1,6)).hexdigest(), "3fc23cbcc252ce2485599a6fe98db2afc43727c31df4c849961f1b11368b1bb8")

    def test_original_head_joint_identity(self):
        sys.path.insert(0, str(ROOT / "launcher"))
        import character_archive as archive
        with (ROOT / "game_files/packfile.pck").open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as raw:
            entries = {e["name"]: e for e in archive.read(raw)["entries"]}
            for name in ("characters/player_third/base_chaz.jlist", "characters/cassidy/base_cassidy.jlist"):
                row = entries[name]
                lines = [line.strip() for line in raw[row["offset"]:row["offset"]+row["size"]].decode("ascii").splitlines() if line.strip()]
                self.assertEqual(lines[9:12], ["Neck", "Head", "Jaw"])

    def test_original_death_freezes_the_same_personal_camera(self):
        image = (ROOT / "game_files/default.xbe").read_bytes()
        self.assertEqual(hashlib.sha256(image).hexdigest(), XBE_SHA256)
        instructions = {}
        for start, end, digest in (
            (0xA8E2C, 0xA8E5B, "62b5c7b61b54477f5bbcfe35133b095b71f37718089d112cf35db504c360f801"),
            (0xA9082, 0xA9265, "8289bde111d5d0190d46cde57cd89898a94878e22ee629a4e1d0d908b462ab32"),
            (0xA9265, 0xA929B, "f6f912326f1e1db4b72345fbf7bdde3bbd9e84ca1f532709c08afff7ee70f5cd"),
            (0xA929B, 0xA92E3, "583cc4006239e0db4b43176877c7eae709aff1b90ef8604f422f8108f78c1e59"),
            (0xBCC0C, 0xBCC29, "c1ad1377d4007f363ebbf316d1a1e584c9faed58a26ee03d3a9e5ec37341015f"),
            (0xBCC29, 0xBCC42, "ff2b56e01c25aa7b1b749424086d805aba4b8242b5fe1e08653b5ad336c06ff6"),
            (0xBD186, 0xBD456, "aa988a3f2c1f362cd45eebe3cbab9065fb5bcd53820de9b29f562d5d1e20c39e"),
            (0x216B7C, 0x216BCD, "ebfb4565b10f742c5fa5c20410a8e49523f22b212e23368dfd971c066b981b1c"),
        ):
            raw = xbe_bytes(image, start, end - start)
            self.assertEqual(hashlib.sha256(raw).hexdigest(), digest)
            instructions.update({i.address: (i.mnemonic, i.op_str)
                                 for i in Cs(CS_ARCH_X86, CS_MODE_32).disasm(raw, start)})
        self.assertEqual(struct.unpack("<6I", xbe_bytes(image, 0x422158, 24))[3:],
                         (0xA9082, 0xA9265, 0xA929B))
        self.assertEqual(instructions[0xA90C2], ("call", "0x2168a4"))
        self.assertEqual(instructions[0xA9292], ("call", "0xa8e2c"))
        self.assertEqual(instructions[0xA8E47], ("call", "0xbcc0c"))
        self.assertEqual(instructions[0xBCC14], ("mov", "byte ptr [ecx + 0x188], 1"))
        self.assertEqual(instructions[0xBCC1B], ("lea", "edi, [ecx + 0x110]"))
        self.assertEqual(instructions[0xA92BA], ("call", "0xbcc29"))
        self.assertEqual(instructions[0xBCC39], ("mov", "byte ptr [esi + 0x188], 0"))
        self.assertEqual(instructions[0x216BA2], ("mov", "dword ptr [ecx + 0x44], eax"))
        self.assertEqual(instructions[0x216BC2], ("call", "0x117830"))

    def test_original_blood_vision_and_sniper_are_distinct(self):
        sys.path.insert(0, str(ROOT / "launcher"))
        import character_archive as pck
        import character_assets as art
        with (ROOT / "game_files/packfile.pck").open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as raw:
            entry = next(e for e in pck.read(raw)["entries"] if e["name"] == "characters/player_third/chaz.bxml")
            states = {n["attributes"].get("name"): n for n in art.walk(art.decode(raw[entry["offset"]:entry["offset"] + entry["size"]])) if n["name"] == "State"}
            effects = lambda name: [n["attributes"]["name"] for n in art.walk(states[name]) if n["name"] == "Effect"]
            self.assertEqual(effects("VampireZoom"), ["VampireVision"])
            self.assertEqual(effects("SniperZoomLow"), ["SniperZoomOverlay"])
            self.assertEqual(effects("SniperZoomHigh"), ["SniperZoomOverlay"])
            messages = [n["attributes"].get("startMessage") for n in art.walk(states["WhichVampireZoom"]) if n["name"] == "Message"]
            self.assertEqual(messages, ["SelectMediumZoom", "SelectLowZoom"])
        image = (ROOT / "game_files/default.xbe").read_bytes()
        instructions = {i.address: (i.mnemonic, i.op_str) for i in Cs(CS_ARCH_X86, CS_MODE_32).disasm(xbe_bytes(image, 0x9EDE7, 0x63), 0x9EDE7)}
        self.assertEqual(instructions[0x9EE1F], ("mov", "dword ptr [ebp - 0xc], 0x167"))
        self.assertEqual(instructions[0x9EE3D], ("cmp", "byte ptr [eax + 0x1b9], 0"))

    def test_original_camera_delta_is_game_seconds(self):
        image = (ROOT / "game_files/default.xbe").read_bytes()
        self.assertEqual(hashlib.sha256(image).hexdigest(), XBE_SHA256)
        instructions = {}
        for start, end, digest in (
            (0x1E22F4, 0x1E2330, "8d4e47e77e8ec83c67502dcc52a8c47f4a3892cf750c5185eecbab8064b27ec3"),
            (0x216040, 0x216090, "d464a1b318cf7070df885f1a258d2ee6ab08a12754c5575a3a92be0e412e5ff1"),
            (0x21C4C5, 0x21C4E6, "6a84bd6cf2caaf63b6f77a3f7a9786dc4d4505405f10b40076fbb3798326dbb0"),
            (0x21C4FC, 0x21C504, "ff65bfba0fc8e9bf83d079828c02d4e1c4620b7e7be7035c90d04787835df99c"),
        ):
            raw = xbe_bytes(image, start, end - start)
            self.assertEqual(hashlib.sha256(raw).hexdigest(), digest)
            decoded = list(Cs(CS_ARCH_X86, CS_MODE_32).disasm(raw, start))
            self.assertEqual(decoded[-1].address + decoded[-1].size, end)
            instructions.update({i.address: (i.mnemonic, i.op_str) for i in decoded})
        self.assertEqual(instructions[0x21C4D5], ("fmul", "dword ptr [0x41830c]"))
        self.assertEqual(xbe_bytes(image, 0x41830C, 4), struct.pack("<f", .001))
        self.assertEqual(instructions[0x21C4E3], ("fstp", "dword ptr [esi + 0x2c]"))
        self.assertEqual(instructions[0x1E230B], ("mov", "eax, dword ptr [eax + 0x2c]"))
        self.assertEqual(instructions[0x1E2321], ("call", "0x216040"))
        self.assertEqual(instructions[0x216057], ("fld", "dword ptr [ebp + 8]"))
        self.assertEqual(instructions[0x21606A], ("call", "dword ptr [eax + 4]"))
        self.assertEqual(instructions[0x21C4FC], ("fldz", ""))
        self.assertEqual(instructions[0x21C501], ("fstp", "dword ptr [esi + 0x2c]"))

    def test_native_bytes_render_order_and_collision(self):
        image = (ROOT / "game_files/default.xbe").read_bytes()
        self.assertEqual(hashlib.sha256(image).hexdigest(), XBE_SHA256)
        instructions = {}
        for part, start, end, digest in WITNESSES:
            raw = xbe_bytes(image, start, end - start)
            self.assertEqual(hashlib.sha256(raw).hexdigest(), digest)
            decoded = list(Cs(CS_ARCH_X86, CS_MODE_32).disasm(raw, start))
            self.assertEqual(decoded[-1].address + decoded[-1].size, end)
            generated = [int(v, 16) for v in re.findall(r"^\s*// ([0-9A-F]{8}) ", body(part, start), re.M)]
            self.assertEqual(generated, [v.address for v in decoded])
            instructions.update({i.address: (i.mnemonic, i.op_str) for i in decoded})
        self.assertEqual(instructions[0x1E89CD], ("call", "0x216112"))
        self.assertEqual(instructions[0x1E89DA], ("call", "0x217091"))
        self.assertEqual(instructions[0x1E89F7], ("call", "dword ptr [eax + 0x20]"))
        self.assertEqual(instructions[0x1E8A08], ("call", "0x21612a"))
        self.assertEqual(instructions[0xBF1FB], ("call", "0x1df76b"))
        self.assertEqual(instructions[0xBF234], ("call", "0xbf07d"))
        self.assertEqual(xbe_bytes(image, 0x47A0F8, 4).hex(), "0000003f")

    def test_native_sweep_and_scoped_view(self):
        compiler = shutil.which("clang++")
        if not compiler:
            self.skipTest("clang++ required")
        source = r'''
#include <cstdio>
#include <cstdlib>
#include <limits>
#include <set>
#include "cpu/x86_ops.h"
#include "graphics_camera.cpp"
void DarkwatchCorpseGrabTick(const X86Context&,uint8_t*){}
#define CHECK(x) do{if(!(x)){std::fprintf(stderr,"case%u line%d %s\n",cases,__LINE__,#x);std::exit(90);}}while(0)
static uint8_t memory[0x500000];
static std::set<uint32_t> blocked;
static unsigned cases, sweeps, dirty, aim_queries, hands_updates;
static bool audit_body_callbacks;
static std::array<unsigned,2> body_calls{}, body_admitted{};
static std::array<Vector,2> body_targets{};
static bool collision;
static float fraction, aim_plane;
static uint32_t query_weapon, query_actor;
static Vector query_origin, query_direction;
static std::array<darkwatch::view::Settings,4> preferences;
darkwatch::view::Settings darkwatch::view::Snapshot(uint32_t p){return preferences[p];}
float app::RenderAspect(){return 16.f/9.f;}
bool mem::IsCommitted(uint32_t p){return p<sizeof(memory)&&!blocked.contains(p);}
static unsigned death_records;
void logx::Write(Level,const char* format,...){if(std::strncmp(format,"death-eye frame=",16)==0)++death_records;}
[[noreturn]] void x86_trap(X86Context&,uint32_t,const char*){CHECK(false);std::abort();}
uint32_t x86_mmio_read32(X86Context&,uint32_t){CHECK(false);return 0;}
static uint32_t R(uint32_t a){uint32_t v;std::memcpy(&v,memory+a,4);return v;}
static float F(uint32_t a){float v;std::memcpy(&v,memory+a,4);return v;}
static void W(uint32_t a,uint32_t v){std::memcpy(memory+a,&v,4);}
static void WF(uint32_t a,float v){std::memcpy(memory+a,&v,4);}
static void V(uint32_t a,Vector v){std::memcpy(memory+a,v.data(),12);}
static bool Near(float a,float b){return std::abs(a-b)<.00001f;}
static constexpr uint32_t stack=0x380000;
static uint32_t actor,component,personal,follow,owner,camera,rw,frame,targeter;
static void Select(unsigned p){uint32_t b=0x10000+p*0x40000;actor=b;component=b+0x1000;follow=b+0x3000;
 personal=b+0x4000;owner=b+0x5000;rw=b+0x6000;camera=b+0x7000;frame=b+0x8000;targeter=b+0xC000;}
X86_FUNC(sub_00117830){const auto raster=R(ctx.esp+4),view=R(ctx.esp+8);
 CHECK(raster==rw);WF(raster+0x68,F(view));WF(raster+0x6C,F(view+4));ctx.esp+=4;}
X86_FUNC(sub_000BCFB1){CHECK(ctx.ecx==personal+0x190);W(personal+0x194,0);ctx.esp+=4;}
X86_FUNC(sub_002120F0){ctx.eax=1;ctx.esp+=4;}
X86_FUNC(sub_000137D3){CHECK(ctx.ecx==actor+0x90&&R(ctx.esp+4)==1);ctx.eax=0;ctx.esp+=8;}
X86_FUNC(sub_00216560){CHECK(ctx.ecx==actor);auto message=R(ctx.esp+4);
 CHECK(R(message)==0x41E948&&R(message+4)==0x167);W(message+12,actor+0xF000);ctx.esp+=8;}
void DarkwatchThirdPersonBodyAim(const X86Context& ctx,uint8_t* base,uint32_t body_actor){
 if(!audit_body_callbacks)return;
 const unsigned p=body_actor==0x10000?0:body_actor==0x50000?1:2;
 CHECK(base==memory);if(p==2){Vector invalid{};CHECK(!DarkwatchThirdPersonBodyAimTarget(ctx,base,body_actor,invalid));return;}
 CHECK(ctx.esi==body_actor+0x5000);++body_calls[p];
 if(DarkwatchThirdPersonBodyAimTarget(ctx,base,body_actor,body_targets[p]))++body_admitted[p];
}
X86_EXTERN_FUNC(sub_0010C250);
X86_EXTERN_FUNC(sub_0010D320);
X86_EXTERN_FUNC(sub_000215A1);
X86_FUNC(sub_0010D180){++dirty;ctx.esp+=4;}
X86_FUNC(sub_001164E0){CHECK(ctx.eax==rw);ctx.esp+=4;}
X86_FUNC(sub_0010BB90){CHECK(false);}
X86_FUNC(sub_0025B4E0){CHECK(false);}
X86_FUNC(sub_001134B0){CHECK(false);}
X86_FUNC(sub_0021961D){Vector value;std::memcpy(value.data(),base+R(ctx.esp+4),12);
 const float length=std::sqrt(Dot(value,value));CHECK(length>0);for(float&v:value)v/=length;
 V(R(ctx.esp+4),value);x87_push(ctx,length);ctx.esp+=4;}

void DarkwatchPrepareThirdPersonHands(const X86Context& c,uint8_t* b,uint32_t p){
 ++hands_updates;CHECK(b==memory&&p==personal&&!g_third_person_view.personal);
 CHECK(Near(F(frame+0x40),10)&&Near(F(frame+0x44),2)&&Near(F(frame+0x48),30));
 CHECK(!DarkwatchThirdPersonRenderActive(b,camera));
}
X86_FUNC(sub_00012D68){auto d=R(ctx.esp+4),a=R(ctx.esp+8),b=R(ctx.esp+12);
 for(unsigned i=0;i<3;++i)WF(d+i*4,F(a+i*4)-F(b+i*4));ctx.esp+=4;}
X86_FUNC(sub_000449E2){CHECK(R(ctx.esp+4)==32);W(ctx.ecx,0);W(ctx.ecx+4,0);ctx.esp+=8;}
X86_FUNC(sub_00044A04){ctx.esp+=4;}
X86_FUNC(sub_00070673){std::memset(base+ctx.ecx,0,40);ctx.esp+=4;}
X86_FUNC(sub_000BEFF3){std::memcpy(base+ctx.ecx,base+R(ctx.esp+4),8);ctx.esp+=8;}
X86_FUNC(sub_001DF76B){CHECK(Near(F(ctx.esp+12),.5f)&&R(ctx.esp+16)==2&&R(ctx.esp+20)==0xBF16D);
 ++sweeps;ctx.esp+=4;}
X86_FUNC(sub_000BF07D){WF(R(ctx.esp+8),fraction);ctx.eax=collision;ctx.esp+=32;}
X86_FUNC(sub_0010BB80){++dirty;ctx.esp+=4;}
''' + body(22, 0xBF198) + body(66, 0x216C25) + body(21, 0xBD091) + body(17, 0x9EDE7) + '\n'.join(body(p,a) + f'\nX86_WEAK_FUNC(sub_{a:08X}, __imp__sub_{a:08X})\n' for p,a in ((33,0x117690),(66,0x216BCD),(32,0x10C250),(32,0x10D320),(66,0x216D9A),(66,0x216B7C),(2,0x215A1),(17,0x9B54B))) + r'''
void x86_icall(X86Context& ctx,uint8_t* base,uint32_t target){
 if(target==0x82405){W(ctx.ecx+0x6C,R(ctx.esp+4));ctx.esp+=8;}
 else if(target==0xBF198)__imp__sub_000BF198(ctx,base);
 else if(target==0x216C25)__imp__sub_00216C25(ctx,base);
 else if(target==0x216D9A)__imp__sub_00216D9A(ctx,base);
 else if(target==0x216BCD)__imp__sub_00216BCD(ctx,base);
 else if(target==0x228EF){CHECK(R(ctx.esp+4)==actor);ctx.eax=0x123333;ctx.esp+=4;}
 else if(target==0x1DF12B){++aim_queries;const auto origin=R(ctx.esp+4),end=R(ctx.esp+8),out=R(ctx.esp+12);
  for(unsigned i=0;i<3;++i){query_origin[i]=F(origin+i*4);query_direction[i]=(F(end+i*4)-query_origin[i])/300.f;}
  CHECK(Unit(query_direction)&&R(ctx.esp+48)==0x123333);
  const auto ignore=R(ctx.esp+40);CHECK(R(ignore)==query_weapon&&R(ignore+4)==actor&&!R(ignore+8));
  CHECK(!R(ctx.esp+32)&&!R(ctx.esp+44)&&!R(ctx.esp+52)&&!R(ctx.esp+56)&&R(ctx.esp+60)==1);
  W(0x4B4A24,0);const float distance=(aim_plane-query_origin[2])/query_direction[2];
  ctx.eax=memory[targeter+0x64]&&std::isfinite(distance)&&distance>=0&&distance<=300;
  if(ctx.eax){Vector point;for(unsigned i=0;i<3;++i)point[i]=query_origin[i]+query_direction[i]*distance;
   V(out,point);W(R(ctx.esp+36),query_actor);}
  ctx.esp+=4;
 }else CHECK(false);
}
static X86Context Context(){X86Context c{};c.esp=stack;c.ebp=stack+32;c.ecx=personal;c.top=3;c.fcw=0x37f;
 for(unsigned i=0;i<8;++i)c.st[i]=17+i;c.eax=0xABC;c.ebx=0xDEF;W(stack,0x1E89D2);return c;}
static void Setup(){std::memset(memory,0,sizeof(memory));blocked.clear();g_player_cameras={};g_third_person_view={};g_first_person_body={};
 g_third_person_reticles={};g_shoulder_blends={};g_death_views={};preferences={};collision=false;fraction=.5f;aim_plane=40;sweeps=dirty=aim_queries=hands_updates=0;
 audit_body_callbacks=false;body_calls={};body_admitted={};body_targets={};
 for(auto& side:g_shoulder_left)side.store(0);
 WF(0x47A0F8,.5f);WF(0x418CC4,1);WF(0x47A098,0);WF(0x47A138,.017453292519943295f);
 W(0x4ACA3C,0x450000);W(0x45000C,0x451000);W(0x4510C4,0x452000);W(0x4B4A24,0xAABBCCDD);
 for(unsigned p=0;p<2;++p){Select(p);WF(rw+0x80,.3f);WF(rw+0x84,5000.f);V(actor+0x20,{0,1,0});W(actor+0x60,6);W(actor+0x64,actor+0x9000);
  W(actor+0x9004,component);W(actor+0x900C,actor+0x2000);W(actor+0x9014,actor+0xB000);
  W(component,0x416444);W(component+0xC,actor);W(component+0x70,personal);W(component+0x80,owner);W(component+0x4C,follow);
  W(actor+0x2000,0x4227A4);W(actor+0x200C,actor);
  W(actor+0xB000,0x422D2C);W(actor+0xB00C,actor);W(actor+0xB0B4,targeter);
  W(targeter,0x422D60);W(targeter+0x74,actor+0xB000);V(targeter+4,{10,2,30});
  V(targeter+0x4C,{10,2,40});memory[targeter+0x64]=1;WF(targeter+0x70,10);
  const auto inventory=actor+0xD000,weapon=actor+0xE000,wcomp=actor+0xF000;
  W(actor+0x901C,inventory);W(inventory,0x41F29C);W(inventory+0xC,actor);
  W(inventory+0x78,1);W(inventory+0x7C,inventory+0x200);W(inventory+0x200,0);
  W(inventory+0x88,1);W(inventory+0x8C,inventory+0x100);W(inventory+0x100,inventory+0x300);
  W(inventory+0x300,0x41F570);W(inventory+0x308,inventory);W(inventory+0x30C,weapon);
  W(weapon+0x60,1);W(weapon+0x64,weapon+0x100);W(weapon+0x104,wcomp);
  W(wcomp,0x418390);W(wcomp+0xC,weapon);W(wcomp+0x58,actor);WF(wcomp+0x194,300);
  const auto control=actor+0x30000;W(actor+0x9024,control);W(control,0x41F878);W(control+0xC,actor);
  V(control+0x170,{0,0,1});V(control+0x1A8,{10,2,30});
  const auto animation=actor+0x18000,wrapper=actor+0x19000,rig=actor+0x19100,collection=actor+0x1A000,bodies=actor+0x1A100;
  W(actor+0x902C,animation);W(animation,0x41D258);W(animation+0xC,actor);W(animation+0x84,8);W(animation+0x90,wrapper);
  W(wrapper,0x41D4AC);W(wrapper+4,rig);W(rig+0x12C,actor);W(rig+4,collection);W(rig+0x10,2);W(rig+0x30,1);
  W(collection+8,bodies);W(collection+12,2);W(bodies,actor+0x1A200);W(bodies+4,actor+0x1A400);
  W(actor+0x1A23C,actor+0x1B200);W(actor+0x1A43C,actor+0x1B000);
  V(actor+0x1B0B0,{10,1,30});V(actor+0x1B2B0,{999,999,999});
  W(personal,0x423990);W(personal+0x18C,actor);WF(personal+0x16C,70);
  W(follow,0x423D64);W(follow+0xDC,actor);V(follow+0xA8,{123,456,789});V(follow+0xB4,{321,654,987});
  W(owner+4,1);W(owner+8,actor+0xA000);W(actor+0xA000,personal);W(owner+12,camera);
  W(camera,0x43F97C);W(camera+0x34,rw);WF(camera+0x40,16.f/9.f);WF(camera+0x44,70);WF(camera+0x48,1);
  W(rw+4,frame);WF(rw+0x68,1);WF(rw+0x6C,.6f);
  V(frame+0x10,{1,0,0});V(frame+0x20,{0,1,0});V(frame+0x30,{0,0,1});V(frame+0x40,{10,2,30});
  g_player_cameras[p]={memory,owner,camera,rw,p,1,1,4.f/3.f,{}};
 }Select(0);query_weapon=actor+0xE000;query_actor=0x123456;
}
static void End(X86Context& c){W(c.esp,0x1E8A0D);auto old=c;DarkwatchEndThirdPersonRender(c,memory,personal);
 CHECK(!std::memcmp(&c,&old,sizeof(c)));}
static void Update(unsigned p,float dt){Select(p);auto c=Context();c.esi=owner;WF(c.ebp+8,dt);
 const float ratio=(16.f/9.f)/(4.f/3.f);WF(camera+0x40,(4.f/3.f)*ratio);WF(camera+0x48,ratio);auto old=c;
 DarkwatchUpdateCameraView(c,memory);CHECK(!std::memcmp(&c,&old,sizeof(c)));}
static float RenderSide(unsigned p){Select(p);auto c=Context();CHECK(DarkwatchBeginThirdPersonRender(c,memory,personal));
 CHECK(DarkwatchThirdPersonRenderActive(memory,camera));const float side=F(frame+0x40)-10;End(c);return side;}
static void SplitSetup(bool vertical){
 Setup();for(unsigned p=0;p<2;++p){Select(p);const auto rect=darkwatch::viewport::Split(vertical,p);
  std::memcpy(memory+camera+0x58,rect.data(),sizeof(rect));g_player_cameras[p].viewport=rect;}
 Select(0);audit_body_callbacks=true;
}
static void ObserverCases(){
 unsigned count=0;
 // The owner can use first-person while the other local view sees the body.
 // Its native eye/direction is authoritative; no third-person camera/shot
 // target, reticle or hand-render override may leak into that owner's view.
 for(bool vertical:{false,true})for(unsigned p=0;p<2;++p)
 for(unsigned mode=0;mode<3;++mode)for(unsigned other=0;other<3;++other){
  SplitSetup(vertical);Select(p);++cases;++count;query_weapon=actor+0xE000;
  preferences[p].camera_mode=darkwatch::view::CameraMode(mode);
  preferences[1-p].camera_mode=darkwatch::view::CameraMode(other);
  const Vector eye{11.f+float(p),3,29},direction{.36f,-.48f,.8f};
  V(actor+0x30000+0x1A8,eye);V(actor+0x30000+0x170,direction);
  auto c=Context(),before=c;Matrix original;std::memcpy(original.data(),memory+frame+0x10,64);
  std::array<uint8_t,16384> saved_stack;std::memcpy(saved_stack.data(),memory+stack-16384,16384);
  CHECK(DarkwatchThirdPersonPlayer(c,memory,actor,actor+0x30000));
  CHECK(!DarkwatchThirdPersonPlayer(c,memory,actor,actor+0x30004));
  Vector target{},shot{};CHECK(DarkwatchThirdPersonBodyAimTarget(c,memory,actor,target));
  CHECK(!std::memcmp(&c,&before,sizeof(c))&&!std::memcmp(saved_stack.data(),memory+stack-16384,16384));
  CHECK(DarkwatchThirdPersonAimTarget(c,memory,actor,0,shot)==(mode!=0));
  if(mode==0){for(unsigned i=0;i<3;++i)CHECK(Near(target[i],eye[i]+100.f*direction[i]));
   CHECK(!sweeps&&!aim_queries&&!hands_updates);
  }else for(unsigned i=0;i<3;++i)CHECK(Near(target[i],shot[i]));
  Update(p,1.f/60.f);CHECK(body_calls[p]==1&&body_admitted[p]==1&&!body_calls[1-p]&&!body_admitted[1-p]);
  for(unsigned i=0;i<3;++i){CHECK(Near(body_targets[p][i],target[i]));
   CHECK(Near(F(actor+0x30000+0x1A8+i*4),eye[i]));CHECK(Near(F(actor+0x30000+0x170+i*4),direction[i]));}
  CHECK(!std::memcmp(original.data(),memory+frame+0x10,64));
  CHECK(DarkwatchBeginThirdPersonRender(c,memory,personal)==(mode!=0));
  float x=123,y=123;CHECK(DarkwatchThirdPersonReticle(memory,p,x,y)==(mode!=0));
  CHECK(!DarkwatchThirdPersonReticle(memory,1-p,x,y));
  if(mode)End(c);else CHECK(!sweeps&&!aim_queries&&!hands_updates);
  CHECK(!std::memcmp(original.data(),memory+frame+0x10,64));
 }
 // Native sniper zoom and Blood Vision remain first-person presentation while
 // the other player's view still receives the same native-direction body pose.
 for(bool vertical:{false,true})for(unsigned p=0;p<2;++p)for(float fov:{17.5f,35.f,70.f}){
  SplitSetup(vertical);Select(p);++cases;++count;WF(camera+0x44,fov);memory[actor+0xF1B9]=1;
  auto c=Context();Vector target{};CHECK(DarkwatchThirdPersonPlayer(c,memory,actor,actor+0x30000));
  CHECK(DarkwatchThirdPersonBodyAimTarget(c,memory,actor,target));CHECK(Near(target[2],130));
  CHECK(!DarkwatchThirdPersonAimTarget(c,memory,actor,0,target));CHECK(!DarkwatchBeginThirdPersonRender(c,memory,personal));
  Update(p,1.f/240.f);CHECK(body_admitted[p]==1&&!body_admitted[1-p]);CHECK(F(camera+0x44)==fov);
  CHECK(!sweeps&&!aim_queries&&!hands_updates);
 }
 // Admission still belongs to the live personal camera and the original
 // on-foot owner, never a dead, mounted, scripted, recycled or invalid record.
 for(bool vertical:{false,true})for(unsigned p=0;p<2;++p)for(unsigned guard=0;guard<21;++guard){
  SplitSetup(vertical);Select(p);++cases;++count;auto c=Context();
  switch(guard){
   case 0:g_player_cameras[p]={};break;
   case 1:W(owner+12,camera+4);break;
   case 2:W(personal,0x423D64);break;
   case 3:memory[personal+0x188]=1;break;
   case 4:W(actor+0x90,2);break;
   case 5:W(actor+0x2000,0);break;
   case 6:W(actor+0xA000,follow);break;
   case 7:W(follow,0);break;
   case 8:W(follow+0xDC,actor+4);break;
   case 9:W(component+0x70,personal+4);break;
   case 10:W(component+0x80,0);break;
   case 11:W(actor+0x30000+0xC,actor+4);break;
   case 12:W(actor+0x60,7);W(actor+0x9034,actor+0x30000);break;
   case 13:W(camera+0x58,R(camera+0x58)^1);break;
   case 14:V(actor+0x30000+0x170,{0,0,0});break;
   case 15:V(actor+0x30000+0x1A8,{NAN,1,0});break;
   case 16:c.esp=1024;break;
   case 17:g_death_views[p].pose.player=g_player_cameras[p];g_death_views[p].pose.actor=actor;g_death_views[p].pose.personal=personal;break;
   case 18:W(personal+0x18C,actor+4);break;
   case 19:{const std::array<uint32_t,4> full{0,0,0x3F800000,0x3F800000};std::memcpy(memory+camera+0x58,full.data(),16);g_player_cameras[p].viewport=full;break;}
   case 20:W(camera+0x60,0x3F400000);g_player_cameras[p].viewport[2]=0x3F400000;break;
  }
  Vector target{};CHECK(!DarkwatchThirdPersonPlayer(c,memory,actor,actor+0x30000));
  CHECK(!DarkwatchThirdPersonBodyAimTarget(c,memory,actor,target));CHECK(!sweeps&&!aim_queries&&!hands_updates);
  if(guard!=16){Update(p,1.f/60.f);CHECK(!body_admitted[p]&&!body_admitted[1-p]);}
 }
 CHECK(count==132);std::printf("%u observer-body cases: both split layouts/owners, modes, native aim, update callback, FP isolation and guards\n",count);
}
int main(){
 for(unsigned p=0;p<2;++p)for(unsigned mode=0;mode<3;++mode)for(unsigned hit=0;hit<2;++hit)
 for(unsigned obstruction=0;obstruction<4;++obstruction){Setup();Select(p);++cases;
  preferences[p].camera_mode=darkwatch::view::CameraMode(mode);memory[targeter+0x64]=uint8_t(hit);
  collision=obstruction!=0;fraction=obstruction==3?0.f:obstruction==2?.05f:.5f;auto c=Context(),old=c;
  std::array<uint8_t,16384> saved_stack;std::memcpy(saved_stack.data(),memory+stack-16384,16384);
  std::array<uint8_t,24> saved_follow;std::memcpy(saved_follow.data(),memory+follow+0xA8,24);
  CHECK(DarkwatchThirdPersonPlayer(c,memory,actor,actor+0x30000)==(mode!=0));
  CHECK(!DarkwatchThirdPersonPlayer(c,memory,actor,actor+0x30004));
  CHECK(sweeps==0&&aim_queries==0&&hands_updates==0);
  const bool visible=DarkwatchBeginThirdPersonRender(c,memory,personal);
  CHECK(visible==(mode!=0));CHECK(!std::memcmp(&c,&old,sizeof(c)));
  CHECK(!std::memcmp(saved_stack.data(),memory+stack-16384,16384));CHECK(!std::memcmp(saved_follow.data(),memory+follow+0xA8,24));
  CHECK(R(0x4B4A24)==0xAABBCCDD&&aim_queries==0);
  CHECK(R(component+0x70)==personal&&R(actor+0xA000)==personal&&R(owner+12)==camera);
  CHECK(sweeps==unsigned(mode!=0)&&hands_updates==unsigned(mode!=0));float x,y;CHECK(DarkwatchThirdPersonReticle(memory,p,x,y)==visible);
  CHECK(!DarkwatchThirdPersonReticle(memory,1-p,x,y));
  if(visible){float amount=obstruction?fraction:1,side=mode==2?.7f:0,up=mode==2?.2f:.35f,back=mode==2?2.5f:3.5f;
   CHECK(Near(F(frame+0x40),10+side*amount)&&Near(F(frame+0x44),2+up*amount)&&Near(F(frame+0x48),30-back*amount));
   CHECK(DarkwatchThirdPersonRenderActive(memory,camera));CHECK(DarkwatchThirdPersonReticle(memory,p,x,y));
   CHECK(Near(x,0));
   CHECK(Near(y,0));
   auto nested=c;nested.ebp-=128;nested.esp-=128;W(nested.esp,0x1E89D2);
   CHECK(!DarkwatchBeginThirdPersonRender(nested,memory,personal));W(nested.esp,0x1E8A0D);
   DarkwatchEndThirdPersonRender(nested,memory,personal);CHECK(DarkwatchThirdPersonRenderActive(memory,camera));
   End(c);CHECK(!DarkwatchThirdPersonRenderActive(memory,camera));CHECK(dirty==2);
   CHECK(Near(F(frame+0x40),10)&&Near(F(frame+0x44),2)&&Near(F(frame+0x48),30));
  }else CHECK(dirty==0);
 }
 // Native elapsed time, not draw count, controls the shoulder slide at every FPS.
 for(unsigned fps:{30u,60u,80u,120u,240u,360u}){Setup();++cases;
  preferences[0].camera_mode=darkwatch::view::CameraMode::Shoulder;Update(0,0);
  CHECK(DarkwatchSwapShoulder(memory,actor));CHECK(Near(RenderSide(0),.7f));
  for(unsigned tick=0;tick<fps/10;++tick){Update(0,1.f/fps);const float side=RenderSide(0);
   CHECK(side>=-.7f&&side<=.7f);CHECK(Near(RenderSide(0),side));}
  CHECK(Near(RenderSide(0),-.7f+1.4f*std::exp(-.1f/.08f)));
  const float before=RenderSide(0);CHECK(DarkwatchSwapShoulder(memory,actor));CHECK(Near(RenderSide(0),before));
  Update(0,1.f/fps);CHECK(RenderSide(0)>before&&RenderSide(0)<.7f);
 }
 // Paused and suspend-sized deltas cannot accumulate a catch-up jump.
 for(float dt:{0.f,-.01f,.251f,60.f,std::numeric_limits<float>::infinity(),std::numeric_limits<float>::quiet_NaN()}){
  Setup();++cases;preferences[0].camera_mode=darkwatch::view::CameraMode::Shoulder;Update(0,0);
  CHECK(DarkwatchSwapShoulder(memory,actor));for(unsigned tick=0;tick<100;++tick)Update(0,dt);
  CHECK(Near(RenderSide(0),.7f));Update(0,1.f/240.f);CHECK(RenderSide(0)<.7f&&RenderSide(0)>.6f);
 }
 // Separate owners and registration epochs prevent one player's transition
 // leaking into another view, a new level, scoped sight or an authored camera.
 Setup();++cases;for(auto& p:preferences)p.camera_mode=darkwatch::view::CameraMode::Shoulder;
 Update(0,0);Update(1,0);Select(0);CHECK(DarkwatchSwapShoulder(memory,actor));Update(0,.05f);
 const float moving=RenderSide(0);CHECK(moving<.7f&&moving>-.7f);CHECK(Near(RenderSide(1),.7f));
 Select(1);CHECK(DarkwatchSwapShoulder(memory,actor));Update(1,.01f);CHECK(RenderSide(1)>moving);
 CHECK(Near(RenderSide(0),moving));++g_player_cameras[0].epoch;Update(0,.01f);CHECK(Near(RenderSide(0),-.7f));
 for(unsigned reset=0;reset<6;++reset){Setup();++cases;preferences[0].camera_mode=darkwatch::view::CameraMode::Shoulder;
  Update(0,0);CHECK(DarkwatchSwapShoulder(memory,actor));Update(0,.01f);CHECK(RenderSide(0)>0);
  switch(reset){case 0:preferences[0].camera_mode=darkwatch::view::CameraMode::FirstPerson;break;
   case 1:preferences[0].camera_mode=darkwatch::view::CameraMode::Centered;break;
   case 2:W(actor+0xA000,follow);break;case 3:memory[personal+0x188]=1;break;
   case 4:WF(camera+0x44,30);memory[actor+0xF1B9]=1;break;case 5:W(actor+0x90,2);break;}
  Update(0,.01f);CHECK(!g_shoulder_blends[0].personal);
  preferences[0].camera_mode=darkwatch::view::CameraMode::Shoulder;W(actor+0xA000,personal);
  memory[personal+0x188]=0;WF(camera+0x44,70);W(actor+0x90,0);Update(0,.01f);
  CHECK(Near(RenderSide(0),-.7f));
 }
 // The exact death entry captures the current external pose, even if dying
 // inside a sniper scope or after the native dead flag was set. It never ticks
 // weapon actions or enables the living aim/arm path, and restores native FOV.
 for(unsigned p=0;p<2;++p)for(unsigned mode=0;mode<3;++mode)for(unsigned scoped=0;scoped<2;++scoped)
 for(unsigned dead=0;dead<2;++dead)for(unsigned obstruction=0;obstruction<2;++obstruction){
  Setup();Select(p);++cases;preferences[p].camera_mode=darkwatch::view::CameraMode(mode);
  W(actor+0x90,dead?2:0);memory[actor+0xF1B9]=uint8_t(scoped);WF(camera+0x44,scoped?17.5f:70.f);
  WF(camera+0x40,p?32.f/9.f:4.f/3.f);WF(camera+0x48,p?2.f:1.5f);
  collision=obstruction!=0;fraction=.25f;auto c=Context(),old=c;
  std::array<uint8_t,16384> stack_before;std::memcpy(stack_before.data(),memory+stack-16384,stack_before.size());
  CHECK(DarkwatchBeginThirdPersonDeath(c,memory,actor)==(mode!=0));
  CHECK(!std::memcmp(&c,&old,sizeof(c))&&!std::memcmp(stack_before.data(),memory+stack-16384,stack_before.size()));
  CHECK(sweeps==unsigned(mode!=0)&&hands_updates==0&&dirty==0);
  if(!mode)continue;
  CHECK(!DarkwatchThirdPersonPlayer(c,memory,actor,actor+0x30000));
  Vector target;CHECK(!DarkwatchThirdPersonAimTarget(c,memory,actor,0,target));
  memory[personal+0x188]=1;W(actor+0x90,2);
  // Native camera physics and the dead controller may now move independently.
  V(actor+0x30000+0x170,{0,0,0});V(actor+0x30000+0x1A8,{99,99,99});
  const auto other=1-p;CHECK(!g_death_views[other].pose.personal);
  for(unsigned render=0;render<3;++render){
   c=Context();CHECK(DarkwatchBeginThirdPersonRender(c,memory,personal));
   const float amount=obstruction?.25f:1.f,side=mode==2?.7f:0.f,up=mode==2?.2f:.35f,back=mode==2?2.5f:3.5f;
   CHECK(Near(F(frame+0x40),10+side*amount)&&Near(F(frame+0x44),2+up*amount)&&Near(F(frame+0x48),30-back*amount));
   CHECK(Near(F(camera+0x44),70));CHECK(Near(F(rw+0x68),std::tan(35.f*.017453292519943295f)*F(camera+0x48)));
   CHECK(Near(F(rw+0x6C),F(rw+0x68)/F(camera+0x40)));float x,y;CHECK(!DarkwatchThirdPersonReticle(memory,p,x,y));
   CHECK(DarkwatchThirdPersonRenderActive(memory,camera));End(c);
   CHECK(Near(F(camera+0x44),scoped?17.5f:70.f));
   CHECK(Near(F(rw+0x68),std::tan((scoped?8.75f:35.f)*.017453292519943295f)*F(camera+0x48)));
   CHECK(Near(F(rw+0x6C),F(rw+0x68)/F(camera+0x40)));
   CHECK(Near(F(frame+0x40),10)&&Near(F(frame+0x44),2)&&Near(F(frame+0x48),30));
  }
  CHECK(sweeps==4&&hands_updates==0&&aim_queries==0);
  DarkwatchEndThirdPersonDeath(memory,actor);CHECK(!g_death_views[p].pose.personal);
  c=Context();CHECK(!DarkwatchBeginThirdPersonRender(c,memory,personal));
 }
 // A recycled camera, changed viewport, replaced actor, authored camera or
 // explicit first-person preference must not reuse another death's viewpoint.
 for(unsigned guard=0;guard<13;++guard){Setup();++cases;preferences[0].camera_mode=darkwatch::view::CameraMode::Shoulder;
  auto c=Context();CHECK(DarkwatchBeginThirdPersonDeath(c,memory,actor));memory[personal+0x188]=1;
  switch(guard){case 0:++g_player_cameras[0].epoch;break;case 1:W(camera+0x58,1);break;
   case 2:W(personal+0x18C,actor+4);break;case 3:W(actor+0xA000,follow);break;
   case 4:preferences[0].camera_mode=darkwatch::view::CameraMode::FirstPerson;break;
   case 5:W(component+0x80,owner+4);break;case 6:W(rw+4,frame+4);break;
   case 7:blocked.insert(personal&~0xFFFu);break;case 8:W(component+0x4C,follow+4);break;
   case 9:W(follow,0);break;case 10:W(follow+0xDC,actor+4);break;
   case 11:blocked.insert((c.esp-4096)&~0xFFFu);break;case 12:blocked.insert(follow&~0xFFFu);break;}
  CHECK(!DarkwatchBeginThirdPersonRender(c,memory,personal));CHECK(hands_updates==0&&dirty==0);
 }
 for(unsigned guard=0;guard<4;++guard){Setup();++cases;preferences[0].camera_mode=darkwatch::view::CameraMode::Shoulder;
  auto c=Context();switch(guard){case 0:W(actor+0xA000,follow);break;case 1:WF(personal+0x16C,0);break;
   case 2:V(actor+0x30000+0x170,{0,0,0});break;case 3:W(component+0xC,actor+4);break;}
  CHECK(!DarkwatchBeginThirdPersonDeath(c,memory,actor));CHECK(!g_death_views[0].pose.personal);
 }
 // Root body index is selected by the original rig, not hard-coded to zero.
 // Follow its physical translation at the same elapsed time at 30..360 FPS,
 // preserving orientation/offset and re-sweeping against current obstructions.
 for(unsigned p=0;p<2;++p)for(unsigned fps:{30u,60u,120u,240u,360u})for(unsigned hit=0;hit<2;++hit){
  Setup();Select(p);++cases;preferences[p].camera_mode=darkwatch::view::CameraMode::Shoulder;
  auto c=Context();CHECK(DarkwatchBeginThirdPersonDeath(c,memory,actor));memory[personal+0x188]=1;
  const auto rig=actor+0x19100,motion=actor+0x1B000;V(motion+0xB0,{999,999,999});
  CHECK(DarkwatchBeginThirdPersonRender(c,memory,personal));CHECK(Near(F(frame+0x40),10.7f));End(c);
  CHECK(!g_death_views[p].root_motion); // inactive bind transform is never latched
  memory[rig+0xC1]=1;V(motion+0xB0,{10,1,30});c=Context();
  CHECK(DarkwatchBeginThirdPersonRender(c,memory,personal));End(c);
  CHECK(g_death_views[p].root_motion==motion&&g_death_views[p].rig==rig);
  collision=hit!=0;fraction=.25f;V(actor+0x40,{888,888,888});V(actor+0x30000+0x1A8,{777,777,777});
  for(unsigned tick=1;tick<=fps/2;++tick){const float t=float(tick)/fps;
   V(motion+0xB0,{10+2*t,1-2*t,30+4*t});c=Context();auto saved=c;
   std::array<uint8_t,16384> stack_before;std::memcpy(stack_before.data(),memory+stack-16384,stack_before.size());
   CHECK(DarkwatchBeginThirdPersonRender(c,memory,personal));const float amount=hit?.25f:1.f;
   CHECK(Near(F(frame+0x40),10+2*t+.7f*amount)&&Near(F(frame+0x44),2-2*t+.2f*amount)&&Near(F(frame+0x48),30+4*t-2.5f*amount));
   CHECK(Near(F(frame+0x30),0)&&Near(F(frame+0x34),0)&&Near(F(frame+0x38),1));
   CHECK(!std::memcmp(&c,&saved,sizeof(c))&&!std::memcmp(stack_before.data(),memory+stack-16384,stack_before.size()));
   End(c);
  }
  CHECK(hands_updates==0&&aim_queries==0);DarkwatchEndThirdPersonDeath(memory,actor);
 }
 for(unsigned invalid=0;invalid<8;++invalid){Setup();++cases;preferences[0].camera_mode=darkwatch::view::CameraMode::Shoulder;
  auto c=Context();CHECK(DarkwatchBeginThirdPersonDeath(c,memory,actor));memory[personal+0x188]=1;
  const auto rig=actor+0x19100,motion=actor+0x1B000;memory[rig+0xC1]=1;
  CHECK(DarkwatchBeginThirdPersonRender(c,memory,personal));End(c);c=Context();const auto before=sweeps;
  switch(invalid){case 0:W(rig+0x12C,actor+4);break;case 1:W(rig+0x30,2);break;case 2:W(rig+0x10,1);break;
   case 3:WF(motion+0xB0,std::numeric_limits<float>::quiet_NaN());break;
   case 4:W(actor+0x1A43C,motion+4);break;case 5:memory[rig+0xC1]=0;break;
   case 6:W(actor+0x19000,0);break;case 7:W(actor+0x1A00C,65);break;}
  CHECK(!DarkwatchBeginThirdPersonRender(c,memory,personal));CHECK(sweeps==before&&hands_updates==0);
 }
 // Concurrent co-op deaths and one player's respawn retain independent anchors.
 Setup();++cases;for(unsigned p=0;p<2;++p){Select(p);preferences[p].camera_mode=darkwatch::view::CameraMode::Shoulder;
  auto c=Context();CHECK(DarkwatchBeginThirdPersonDeath(c,memory,actor));memory[personal+0x188]=1;
  memory[actor+0x191C1]=1;CHECK(DarkwatchBeginThirdPersonRender(c,memory,personal));End(c);}
 Select(0);DarkwatchEndThirdPersonDeath(memory,actor);CHECK(!g_death_views[0].pose.personal&&g_death_views[1].pose.personal);
 Select(1);V(actor+0x1B0B0,{11,0,32});{auto c=Context();CHECK(DarkwatchBeginThirdPersonRender(c,memory,personal));
  CHECK(Near(F(frame+0x40),11.7f)&&Near(F(frame+0x44),1.2f)&&Near(F(frame+0x48),29.5f));End(c);}
 // First-person death follows the owned animated head's translation AND rotation,
 // keeps the body visible, suppresses hands and restores the normal camera after draw.
 for(unsigned p=0;p<4;++p)for(unsigned bones:{22u,51u}) {
  Setup();Select(p%2);++cases;preferences[p].camera_mode=darkwatch::view::CameraMode::FirstPerson;
  if(p>=2){g_player_cameras[p]=g_player_cameras[p%2];g_player_cameras[p].player=p;g_player_cameras[p%2]={};}
  const auto animator=actor+0x20000,pose=actor+0x21000,hierarchy=actor+0x22000,matrices=actor+0x23000,parents=actor+0x24000;
  W(actor+0x18060,animator);W(animator+0x58,pose);W(pose+0x10,hierarchy);W(pose+8,parents);
  W(hierarchy+4,bones);W(hierarchy+8,matrices);W(parents+40,9);
  W(parents+44,10);W(parents+(bones-1)*4,11);
  const auto head=matrices+640;
  V(head,{1,0,0});V(head+16,{0,1,0});V(head+32,{0,0,1});V(head+48,{10,1.9f,30});
  auto c=Context();CHECK(DarkwatchBeginThirdPersonDeath(c,memory,actor));CHECK(sweeps==0);
  memory[personal+0x188]=1;W(actor+0x90,2);memory[actor+0x191C1]=1;
  V(head,{0,1,0});V(head+16,{-1,0,0});V(head+48,{11,1,32});
  CHECK(!DarkwatchDeathHeadMask(memory,hierarchy));
  CHECK(DarkwatchBeginThirdPersonRender(c,memory,personal));
  CHECK(DarkwatchDeathHeadMask(memory,hierarchy)==((uint64_t(1)<<10)|(uint64_t(1)<<11)|(uint64_t(1)<<(bones-1))));
  CHECK(Near(F(rw+0x80),.02f)&&Near(F(rw+0x84),5000.f));
  CHECK(!DarkwatchDeathHeadMask(memory,hierarchy+4));
  W(parents+48,12);CHECK(!DarkwatchDeathHeadMask(memory,hierarchy));W(parents+48,0);
  CHECK(Near(F(frame+0x40),10.91f)&&Near(F(frame+0x44),1.12f)&&Near(F(frame+0x48),32));
  CHECK(Near(F(frame+0x18),1)&&Near(F(frame+0x24),1)&&Near(F(frame+0x30),-1));
  CHECK(DarkwatchThirdPersonRenderActive(memory,camera));CHECK(!hands_updates&&!sweeps&&!aim_queries);
  End(c);CHECK(Near(F(frame+0x40),10)&&Near(F(frame+0x44),2)&&Near(F(frame+0x48),30));
  CHECK(Near(F(rw+0x80),.3f));
  for(float invalid:{0.f,-1.f,NAN,INFINITY,5000.f}){
   WF(rw+0x80,invalid);c=Context();CHECK(!DarkwatchBeginThirdPersonRender(c,memory,personal));
   CHECK(!g_third_person_view.personal);
  }
  WF(rw+0x80,.01f);c=Context();CHECK(DarkwatchBeginThirdPersonRender(c,memory,personal));
  CHECK(Near(F(rw+0x80),.01f));End(c);CHECK(Near(F(rw+0x80),.01f));WF(rw+0x80,.3f);
  CHECK(!DarkwatchDeathHeadMask(memory,hierarchy));
  // Face-forward and eye offset remain anatomical through a backward fall and
  // a full head roll, independent of the aim vector captured before death.
  if(p==0 && bones==22)for(unsigned i=0;i<150;++i){
   c=Context();CHECK(DarkwatchBeginThirdPersonRender(c,memory,personal));
   CHECK(Near(F(frame+0x40),10.91f));End(c);CHECK(Near(F(frame+0x40),10));
  }
  for(const auto& axes:std::array<std::array<Vector,3>,3>{{
      {{{1,0,0},{0,1,0},{0,0,1}}},
      {{{0,-1,0},{0,0,1},{-1,0,0}}},
      {{{0,0,-1},{-1,0,0},{0,1,0}}}}}){
   for(unsigned axis=0;axis<3;++axis)V(head+axis*16,axes[axis]);
   c=Context();CHECK(DarkwatchBeginThirdPersonRender(c,memory,personal));
   for(unsigned axis=0;axis<3;++axis){
    CHECK(Near(F(frame+0x10+axis*4),axes[2][axis]));
    CHECK(Near(F(frame+0x20+axis*4),axes[0][axis]));
    CHECK(Near(F(frame+0x30+axis*4),axes[1][axis]));
    CHECK(Near(F(frame+0x40+axis*4),F(head+48+axis*4)+.12f*axes[0][axis]+.09f*axes[1][axis]));
   }
   End(c);
  }
  c=Context();blocked.insert((c.esp-4096)&~0xFFFu);CHECK(!DarkwatchBeginThirdPersonRender(c,memory,personal));blocked.clear();
  V(head,{2,0,0});c=Context();CHECK(!DarkwatchBeginThirdPersonRender(c,memory,personal));
  CHECK(!g_death_views[p].pose.personal);
 }
 // Authored states, scopes, malformed ownership, projection and uncommitted memory
 // must retain the original first-person draw without a collision query.
 for(unsigned guard=0;guard<13;++guard){Setup();++cases;preferences[0].camera_mode=darkwatch::view::CameraMode::Shoulder;auto c=Context();
  switch(guard){case 0:W(actor+0xA000,follow);break;case 1:memory[personal+0x188]=1;break;case 2:WF(camera+0x44,30);memory[actor+0xF1B9]=1;break;
   case 3:W(follow+0xDC,actor+4);break;case 4:W(component+0xC,actor+4);break;case 5:W(actor+0x90,2);break;
   case 6:W(camera+0x58,1);break;case 7:W(personal,0);break;case 8:WF(rw+0x68,0);break;
   case 9:V(actor+0x20,{0,0,0});break;case 10:blocked.insert(personal&~0xFFFu);break;
   case 11:W(c.esp,0x111111);break;case 12:blocked.insert((c.esp-4096)&~0xFFFu);break;}
  CHECK(!DarkwatchBeginThirdPersonRender(c,memory,personal));CHECK(sweeps==0&&dirty==0&&hands_updates==0);
 }
 Setup();++cases;preferences[0].camera_mode=darkwatch::view::CameraMode::Shoulder;auto c=Context();
 V(targeter+4,{100,2,30});CHECK(DarkwatchBeginThirdPersonRender(c,memory,personal));float x,y;
 CHECK(DarkwatchThirdPersonReticle(memory,0,x,y)&&Near(x,0));End(c);
 // A wall hit exactly at the eye with a fully collapsed boom must not bring
 // back first-person hands; its undefined reticle projection stays centered.
 Setup();++cases;preferences[0].camera_mode=darkwatch::view::CameraMode::Shoulder;
 collision=true;fraction=0;aim_plane=30;c=Context();CHECK(DarkwatchBeginThirdPersonRender(c,memory,personal));
 CHECK(DarkwatchThirdPersonRenderActive(memory,camera));CHECK(DarkwatchThirdPersonReticle(memory,0,x,y)&&Near(x,0)&&Near(y,0));End(c);
 // Shoulder side belongs to the registered view, independently for both players.
 for(unsigned p=0;p<2;++p){Setup();Select(p);++cases;preferences[p].camera_mode=darkwatch::view::CameraMode::Shoulder;
  CHECK(DarkwatchSwapShoulder(memory,actor));CHECK(g_shoulder_left[p].load()==1&&!g_shoulder_left[1-p].load());
  auto s=Context();CHECK(DarkwatchBeginThirdPersonRender(s,memory,personal));CHECK(Near(F(frame+0x40),9.3f));
  CHECK(DarkwatchThirdPersonReticle(memory,p,x,y)&&Near(x,0));End(s);
  CHECK(DarkwatchSwapShoulder(memory,actor));s=Context();CHECK(DarkwatchBeginThirdPersonRender(s,memory,personal));
  CHECK(Near(F(frame+0x40),10.7f));End(s);
  g_shoulder_left[p].store(1);preferences[p].camera_mode=darkwatch::view::CameraMode::Centered;
  CHECK(!DarkwatchSwapShoulder(memory,actor)&&g_shoulder_left[p].load()==1);
  s=Context();CHECK(DarkwatchBeginThirdPersonRender(s,memory,personal));CHECK(Near(F(frame+0x40),10));End(s);
  preferences[p].camera_mode=darkwatch::view::CameraMode::FirstPerson;CHECK(!DarkwatchSwapShoulder(memory,actor));
  preferences[p].camera_mode=darkwatch::view::CameraMode::Shoulder;W(actor+0xA000,follow);
  CHECK(!DarkwatchSwapShoulder(memory,actor));
 }

 // One fresh target routine serves both firing components and body aim. It
 // never evaluates hands, changes the camera, or reuses an old reticle target.
 for(unsigned p=0;p<2;++p)for(unsigned mode=1;mode<3;++mode)for(unsigned left=0;left<2;++left)
 for(unsigned obstruction=0;obstruction<3;++obstruction)for(unsigned hit=0;hit<2;++hit){
  Setup();Select(p);++cases;query_weapon=actor+0xE000;preferences[p].camera_mode=darkwatch::view::CameraMode(mode);
  g_shoulder_left[p].store(left);collision=obstruction!=0;fraction=obstruction==2?0.f:.05f;
  memory[targeter+0x64]=hit;aim_plane=31;auto s=Context(),before=s;
  std::array<uint8_t,16384> saved;std::memcpy(saved.data(),memory+stack-16384,saved.size());
  Vector target;uint32_t target_actor=99;CHECK(DarkwatchThirdPersonAimTarget(s,memory,actor,0,target,&target_actor));
  const float amount=obstruction?fraction:1,side=mode==2?(left?-.7f:.7f):0,up=mode==2?.2f:.35f,back=mode==2?2.5f:3.5f;
  CHECK(Near(query_origin[0],10+side*amount)&&Near(query_origin[1],2+up*amount)&&Near(query_origin[2],30-back*amount));
  CHECK(Near(target[0],query_origin[0])&&Near(target[1],query_origin[1])&&Near(target[2],hit?aim_plane:query_origin[2]+300));
  CHECK(target_actor==(hit?query_actor:0)&&aim_queries==1&&hands_updates==0&&dirty==0);
  CHECK(!std::memcmp(&s,&before,sizeof(s))&&!std::memcmp(saved.data(),memory+stack-16384,saved.size()));
  CHECK(R(0x4B4A24)==0xAABBCCDD&&Near(F(follow+0xA8),123)&&Near(F(follow+0xB4),321));
  CHECK(Near(F(frame+0x40),10)&&Near(F(frame+0x44),2)&&Near(F(frame+0x48),30));
  const auto initial=target;CHECK(DarkwatchBeginThirdPersonRender(s,memory,personal));
  CHECK(DarkwatchThirdPersonAimTarget(s,memory,actor,actor+0xF000,target));
  for(unsigned i=0;i<3;++i)CHECK(Near(target[i],initial[i]));
  CHECK(hands_updates==1&&dirty==1);float rx,ry;CHECK(DarkwatchThirdPersonReticle(memory,p,rx,ry)&&Near(rx,0)&&Near(ry,0));
  End(s);CHECK(hands_updates==1&&dirty==2);
  // A new camera pose must take effect without an intervening render/cache.
  V(actor+0x30000+0x1A8,{12,3,28});V(actor+0x30000+0x170,{.6f,0,.8f});
  // Deliberately leave the previous native RW pose untouched.
  CHECK(Near(F(frame+0x40),10)&&Near(F(frame+0x30),0));
  CHECK(DarkwatchThirdPersonAimTarget(s,memory,actor,0,target));
  CHECK(Near(query_direction[0],.6f)&&Near(query_direction[2],.8f));
  CHECK(Near(query_origin[0],12-.6f*back*amount+.8f*side*amount)&&Near(query_origin[2],28-.8f*back*amount-.6f*side*amount));
  CHECK(hands_updates==1&&dirty==2);
 }
 // The left dual pistol need not be the primary category actor.
 Setup();++cases;preferences[0].camera_mode=darkwatch::view::CameraMode::Shoulder;
 const auto offhand=actor+0x10000,offcomponent=actor+0x11000;
 W(offhand+0x60,1);W(offhand+0x64,offhand+0x100);W(offhand+0x104,offcomponent);
 W(offcomponent,0x418390);W(offcomponent+0xC,offhand);W(offcomponent+0x58,actor);WF(offcomponent+0x194,300);
 query_weapon=offhand;c=Context();Vector target;CHECK(DarkwatchThirdPersonAimTarget(c,memory,actor,offcomponent,target));
 CHECK(aim_queries==1&&hands_updates==0&&dirty==0);
 // Invalid prerequisites fail closed, rather than supplying a fabricated far target.
 for(unsigned guard=0;guard<15;++guard){Setup();++cases;preferences[0].camera_mode=darkwatch::view::CameraMode::Shoulder;c=Context();
  switch(guard){case 0:preferences[0].camera_mode=darkwatch::view::CameraMode::FirstPerson;break;
   case 1:W(actor+0xA000,follow);break;case 2:memory[personal+0x188]=1;break;
   case 3:WF(camera+0x44,30);memory[actor+0xF1B9]=1;break;case 4:W(actor+0x90,2);break;
   case 5:W(actor+0xF058,actor+4);break;case 6:W(actor+0xF000,0x1234);break;
   case 7:W(actor+0xE104,actor+0xF004);break;case 8:W(0x4ACA3C,0);break;
   case 9:blocked.insert((stack-12288)&~0xFFFu);break;case 10:WF(actor+0xF194,std::numeric_limits<float>::infinity());break;
   case 11:W(component+0xC,actor+4);break;case 12:W(camera+0x58,1);break;
   case 13:W(actor+0xD308,actor+4);break;case 14:V(actor+0x30000+0x170,{0,0,0});break;}
  if(guard<5||guard==11||guard==12||guard==14)
   CHECK(!DarkwatchThirdPersonPlayer(c,memory,actor,actor+0x30000));
  uint32_t target_actor=99;CHECK(!DarkwatchThirdPersonAimTarget(c,memory,actor,0,target,&target_actor));
  CHECK(!target_actor&&aim_queries==0&&hands_updates==0&&dirty==0);
 }

 // The render basis follows the same current native control pose as firing,
 // even before the RW camera catches up. Original D3 supplies its up vector.
 for(unsigned p=0;p<2;++p)for(unsigned turn=0;turn<8;++turn){Setup();Select(p);++cases;
  preferences[p].camera_mode=darkwatch::view::CameraMode::Shoulder;query_weapon=actor+0xE000;
  const float angle=(float(turn)-3.5f)*.15f,pitch=(float(turn)-2.f)*.07f;
  const Vector forward{std::sin(angle)*std::cos(pitch),std::sin(pitch),std::cos(angle)*std::cos(pitch)};
  V(actor+0x30000+0x170,forward);V(actor+0x30000+0x1A8,{11,3,29});
  const auto message=actor+0x34000;auto s=Context();s.ecx=actor+0x30000;W(s.esp+4,message);
  __imp__sub_0009B54B(s,memory);Vector native_up;std::memcpy(native_up.data(),memory+message+0x14,12);
  W(frame+0x1C,0x20003);Matrix original;std::memcpy(original.data(),memory+frame+0x10,64);
  s=Context();CHECK(DarkwatchThirdPersonAimTarget(s,memory,actor,0,target));
  const auto expected_origin=query_origin;CHECK(DarkwatchBeginThirdPersonRender(s,memory,personal));CHECK(R(frame+0x1C)==0);
  for(unsigned i=0;i<3;++i){CHECK(Near(F(frame+0x30+i*4),forward[i]));
   CHECK(Near(F(frame+0x20+i*4),native_up[i]));CHECK(Near(F(frame+0x40+i*4),expected_origin[i]));}
  End(s);CHECK(!std::memcmp(original.data(),memory+frame+0x10,64));
 }
 // Native sight interpolation must not switch to first-person hands for Blood
 // Vision, reset shoulder smoothing, or disable the matching shot target. The
 // scope decision comes from the original OnSniperRifleZoom condition, not the
 // weapon name or the active Blood Vision effect. Both players/modes use it.
 for(unsigned p=0;p<2;++p)for(unsigned mode=0;mode<3;++mode)for(unsigned scoped=0;scoped<2;++scoped)
 for(uint32_t type:{0x418390u,0x417E90u,0x417F78u,0x418098u,0x418150u,0x418208u})
 for(float goal:{17.5f,35.f,52.5f})for(float dt:{1.f/60.f,1.f/240.f}){
  Setup();Select(p);++cases;preferences[p].camera_mode=darkwatch::view::CameraMode(mode);query_weapon=actor+0xE000;
  W(actor+0xF000,type);memory[actor+0xF1B9]=uint8_t(scoped);
  const auto condition=actor+0x31000,node=actor+0x32000;W(condition+0x3C,actor+0x30000);
  auto native=Context();native.ecx=condition;__imp__sub_0009EDE7(native,memory);CHECK((native.eax&0xFF)==scoped);
  WF(0x42398C,.9998999834060669f);WF(personal+0x170,70);
  if(mode==2){Update(p,0);CHECK(DarkwatchSwapShoulder(memory,actor));}
  unsigned ticks=0;
  for(float target_fov:{goal,70.f}){
   W(personal+0x194,node);WF(node,0);WF(node+4,.1f);WF(node+8,target_fov);W(node+12,0);
   for(unsigned tick=0;tick<32;++tick){
    native=Context();native.top=0;WF(native.esp+4,dt);W(native.esp+8,camera);__imp__sub_000BD091(native,memory);
    CHECK(native.esp==stack+12&&native.top==0);const float angle=F(camera+0x44);CHECK(angle>0&&angle<=70);
    const bool visible=mode!=0&&(!scoped||std::abs(angle-70)<=.01f);Update(p,dt);++ticks;
    if(mode==2&&!scoped)CHECK(Near(ShoulderSide(g_player_cameras[p],personal,actor),-.7f+1.4f*std::exp(-float(ticks)*dt/.08f)));
    auto view=Context();Vector point{};CHECK(DarkwatchThirdPersonAimTarget(view,memory,actor,0,point)==visible);
    CHECK(DarkwatchThirdPersonPlayer(view,memory,actor,actor+0x30000)==visible);
    CHECK(DarkwatchBeginThirdPersonRender(view,memory,personal)==visible);
    CHECK(F(camera+0x44)==angle);float rx=1,ry=1;
    CHECK(DarkwatchThirdPersonReticle(memory,p,rx,ry)==visible);
    if(visible){CHECK(rx==0&&ry==0);CHECK(Near(F(frame+0x48),30-(mode==2?2.5f:3.5f)));End(view);}
    CHECK(F(camera+0x44)==angle&&Near(F(frame+0x48),30));
   }
   CHECK(Near(F(camera+0x44),target_fov));
  }
 }
 // Invalid/expanding projections and unresolved equipped weapons still fail
 // closed while zoomed, rather than weakening the authored camera guards.
 for(float invalid:{0.f,-1.f,180.f,71.f,std::numeric_limits<float>::infinity(),std::numeric_limits<float>::quiet_NaN()}){
  Setup();++cases;preferences[0].camera_mode=darkwatch::view::CameraMode::Shoulder;WF(camera+0x44,invalid);
  auto view=Context();CHECK(!DarkwatchBeginThirdPersonRender(view,memory,personal));CHECK(!sweeps);
 }
 for(unsigned bad=0;bad<3;++bad){Setup();++cases;preferences[0].camera_mode=darkwatch::view::CameraMode::Shoulder;WF(camera+0x44,35);
  if(bad==0)W(actor+0xF058,actor+4);else if(bad==1)W(actor+0xD000,0);else blocked.insert((actor+0xF000)&~0xFFFu);
  auto view=Context();CHECK(!DarkwatchBeginThirdPersonRender(view,memory,personal));CHECK(!sweeps);
 }
 std::printf("%u third-person native sweep and scoped-camera cases passed\n",cases);

 for(unsigned p=0;p<4;++p)for(unsigned bones:{22u,51u})for(unsigned invalid=0;invalid<8;++invalid){
  Setup();Select(p%2);++cases;preferences[p].camera_mode=darkwatch::view::CameraMode::FirstPerson;
  if(p>=2){g_player_cameras[p]=g_player_cameras[p%2];g_player_cameras[p].player=p;g_player_cameras[p%2]={};}
  const auto model=actor+0x32000,render=actor+0x33000,animator=actor+0x34000,pose=actor+0x35000,hier=actor+0x36000,mats=actor+0x37000,parents=actor+0x38000;
  W(actor+0x60,8);W(actor+0x9034,model);W(actor+0x903C,render);
  W(model,0x422970);W(model+0xC,actor);W(model+0x38,0xABCDEF);
  W(render,0x41E25C);W(render+0xC,actor);W(render+0x6C,1);
  W(actor+0x18060,animator);W(animator+0x58,pose);W(pose+0x10,hier);W(pose+8,parents);
  W(hier+4,bones);W(hier+8,mats);const uint32_t ps[]{0xFFFFFFFF,0,1,2,0,4,5,0,7,8,9,10,8,12,13,14,15,8,17,18,19,20};std::memcpy(memory+parents,ps,sizeof(ps));
  V(mats+10*64,{0,1,0});V(mats+10*64+16,{0,0,1});V(mats+10*64+48,{10,1.7f,30});
  auto c=Context();const auto before=c;
  if(invalid==1)W(model+0xC,actor+4);
  if(invalid==2)W(hier,2);
  if(invalid==3)W(parents+4,3);
  if(invalid==4)preferences[p].camera_mode=darkwatch::view::CameraMode::Shoulder;
  if(invalid==5)W(owner+8,0);
  if(invalid==6)W(actor+0x90,2);
  if(invalid==7)preferences[p].first_person_body=false;
  std::array<uint8_t,64> native_eye;std::memcpy(native_eye.data(),memory+frame+0x10,64);
  const float native_fov=F(camera+0x44),native_scale=F(camera+0x48);
  DarkwatchBeginFirstPersonBody(c,memory,personal);
  CHECK(!std::memcmp(&c,&before,sizeof(c)));
  CHECK(!std::memcmp(native_eye.data(),memory+frame+0x10,64));
  CHECK(F(camera+0x44)==native_fov&&F(camera+0x48)==native_scale);
  if(invalid){CHECK(!DarkwatchFirstPersonBodyHierarchy(memory));CHECK(R(model+0x38)==0xABCDEF&&R(render+0x6C)==1);}
  else{
   CHECK(DarkwatchFirstPersonBodyHierarchy(memory)==hier&&R(model+0x38)==0xABCDEF&&R(render+0x6C)==0);
   const uint64_t upper=(((uint64_t(1)<<22)-1)&~((uint64_t(1)<<13)-1))&~(uint64_t(1)<<17);
   CHECK(DarkwatchFirstPersonHiddenBones(memory)==upper);
   DarkwatchFirstPersonFrame body{};CHECK(DarkwatchFirstPersonBodyFrame(memory,hier,body));
   CHECK(Near(body.eye[0],10)&&Near(body.eye[1],2)&&Near(body.eye[2],30));
   CHECK(Near(body.up[1],1)&&Near(body.forward[2],1));
   CHECK(body.head==(uint64_t(3)<<10));
   CHECK(!DarkwatchFirstPersonBodyFrame(memory,hier+4,body));
   if(bones==51){
    W(parents+22*4,8);W(parents+23*4,8);W(parents+24*4,0);W(parents+25*4,24);
    CHECK(DarkwatchFirstPersonHiddenBones(memory)==upper); // chest and hips retained
    W(parents+50*4,50);CHECK(!DarkwatchFirstPersonHiddenBones(memory));W(parents+50*4,0);
   }
   CHECK(Near(F(rw+0x80),.02f));
   CHECK(!DarkwatchThirdPersonRenderActive(memory,camera)); // native POV hands still draw
   W(c.esp,0x1E8A0D);DarkwatchEndFirstPersonBody(c,memory,personal);
   CHECK(!DarkwatchFirstPersonBodyHierarchy(memory)&&R(model+0x38)==0xABCDEF&&R(render+0x6C)==1);
   CHECK(Near(F(rw+0x80),.3f));
   CHECK(!DarkwatchFirstPersonBodyFrame(memory,hier,body));
   for(float bad:{100.f,NAN}){
    V(mats+10*64+48,{bad,1.7f,30});c=Context();
    DarkwatchBeginFirstPersonBody(c,memory,personal);
    CHECK(DarkwatchFirstPersonBodyFrame(memory,hier,body));
    CHECK(Near(body.eye[0],10)&&Near(body.eye[1],2)&&Near(body.eye[2],30));
    W(c.esp,0x1E8A0D);DarkwatchEndFirstPersonBody(c,memory,personal);
   }
  }
 }
 // Walking amplitude must reach zero with deceleration without changing camera pose or CPU state.
 for(unsigned p=0;p<2;++p)for(unsigned mode=0;mode<3;++mode){
  Setup();Select(p);preferences[p].camera_mode=static_cast<darkwatch::view::CameraMode>(mode);
  auto c=Context();c.esi=personal+0xD4;c.ebp=stack+32;W(c.ebp+4,0xBD3AE);
  WF(c.esi,10);WF(c.esi+0x28,.075f);WF(c.esi+0x2C,.075f);WF(c.ebp-8,.1f);WF(c.ebp-4,.2f);
  auto saved=c;DarkwatchLimitMovementBob(c,memory);
  CHECK(!std::memcmp(&saved,&c,sizeof(c)));
  CHECK(Near(F(c.esi+0x28),mode==0?.01f:.075f));CHECK(Near(F(c.esi+0x2C),mode==0?.02f:.075f));
  WF(c.ebp-8,0);WF(c.ebp-4,0);DarkwatchLimitMovementBob(c,memory);
  CHECK(Near(F(c.esi+0x28),mode==0?0:.075f));
  WF(c.esi+0x28,.05f);W(c.ebp+4,0);DarkwatchLimitMovementBob(c,memory);CHECK(Near(F(c.esi+0x28),.05f));
 }
 // Only the named owner-bound barrel puff disappears during native scope zoom.
 for(unsigned p=0;p<4;++p)for(unsigned invalid=0;invalid<13;++invalid){
  Setup();Select(p%2);
  if(p>=2){g_player_cameras[p]=g_player_cameras[p%2];g_player_cameras[p].player=p;g_player_cameras[p%2]={};}
  const auto effect=0x460000;auto c=Context();c.ecx=effect;W(stack+4,rw);W(stack+8,0);
  W(effect+0x50,0x0153B466);W(effect+0x40,2);W(effect+0x58,1);W(effect+0x68,rw);
  memory[actor+0xF1B9]=1;WF(camera+0x44,30);
  switch(invalid){
   case 1:WF(camera+0x44,70);break;case 2:W(effect+0x50,0x27dcfd05);break;
   case 3:W(effect+0x68,rw+4);break;case 4:W(effect+0x68,0);break;
   case 5:W(stack+4,rw+4);break;case 6:memory[actor+0xF1B9]=0;break;
   case 7:W(component+0x80,owner+4);break;case 8:W(actor+0xA000,follow);break;
   case 9:W(actor+0x90,2);break;case 10:WF(camera+0x44,NAN);break;
   case 11:W(effect+0x40,3);break;case 12:blocked.insert(effect&~0xFFFu);break;
  }
  auto saved=c;CHECK(DarkwatchHideScopedSniperSmoke(c,memory)==(invalid==0));
  CHECK(!std::memcmp(&saved,&c,sizeof(c)));
 }
 ObserverCases();
 const bool diagnostic=std::getenv("DARKWATCH_CAPTURE_DEATH")!=nullptr && diag::CaptureEnabled();
 CHECK(death_records==(diagnostic?120u:0u));CHECK(gpu::g_capture.load()==diagnostic);
}
'''
        with tempfile.TemporaryDirectory(prefix="third-person-camera-", dir=ROOT / "build") as folder:
            cpp, exe = Path(folder) / "test.cpp", Path(folder) / "test.exe"
            cpp.write_text(source)
            result = subprocess.run([compiler, "-std=c++20", "-march=x86-64-v2", "-O1", "-fuse-ld=lld",
                                     "-I", str(SDK), "-I", str(ROOT / "xbexbe/src/common"), str(cpp), "-o", str(exe)],
                                    capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            result = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("707 third-person native sweep", result.stdout)
            diagnostic_env=dict(os.environ,DARKWATCH_CAPTURE_DEATH='1',XBE_CAPTURE_DIR=folder)
            result = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30,env=diagnostic_env)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertIn("132 observer-body cases", result.stdout)


if __name__ == "__main__":
    unittest.main()

