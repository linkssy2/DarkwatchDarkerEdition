"""Replay the production DX12 constant and view builders against immutable upload recorders."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from test_xbexbe_io_apc import function

ROOT = Path(__file__).resolve().parents[1]
SDK = ROOT / "third_party/XboxXBERecomp/runtime"


class DrawUploadTests(unittest.TestCase):
    def test_reserve_before_binding(self):
        src = (SDK / "gpu/d3d12.cpp").read_text()
        draw = function(src, "void D3D12Backend::Draw(")
        guard = "if (CurrentFrame().srv + 64 > kSrvCount / kFrames) Submit(true);"
        self.assertLess(draw.index(guard), draw.index("DepthCopy(s)"))
        self.assertLess(draw.index(guard), draw.index("BindTargets(s)"))

    def test_fresh_constants_and_views_per_draw(self):
        compiler = shutil.which("clang++")
        if not compiler:
            self.skipTest("clang++ required")
        src = (SDK / "gpu/d3d12.cpp").read_text()
        structs = ""
        for name in ("PsoKey", "DrawTextures", "DrawShaders", "GuestExtent"):
            begin = src.index("struct " + name + " {")
            structs += src[begin:src.index("\n};", begin) + 4]
        helpers = "".join(function(src, n) for n in (
            "float Bits(", "void Color(", "D3D12_COMPARISON_FUNC Cmp(", "uint32_t SimpleState(",
            "D3D12_SRV_DIMENSION NullViewDimension("))
        builders = src[src.index("constexpr float kAlphaTestAlways"):src.index("void D3D12Backend::UploadConstants(")]
        builders += function(src, "void D3D12Backend::UploadConstants(")
        methods = "".join(function(src, n) for n in (
            "void D3D12Backend::FillPointConstants(", "uint32_t D3D12Backend::AllocSrvSlots(",
            "void D3D12Backend::SetTextureViewsAndSamplers("))
        fixture = HEAD + structs + helpers + RECORDER + builders + methods + REPLAY
        with tempfile.TemporaryDirectory(prefix="draw-uploads-", dir=ROOT / "build") as temp:
            path, exe = Path(temp) / "fixture.cpp", Path(temp) / "fixture.exe"
            path.write_text(fixture)
            for cmd in ([compiler, "-std=c++20", "-O2", "-fuse-ld=lld", "-I", str(SDK), str(path), "-o", str(exe)],
                        [str(exe)]):
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("draw uploads passed", r.stdout)
            print(r.stdout.strip())


HEAD = r'''
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include "gpu/ext.h"
#include "gpu/vertex.h"
#include "gpu/texture.h"
using namespace gpu;
#define CHECK(x) do{if(!(x)){std::fprintf(stderr,"line %d: %s\n",__LINE__,#x);std::exit(90);}}while(0)
#define LOG_FIRST(...) ((void)0)
constexpr uint32_t kFrames=3,kSrvCount=3*128;
bool gpu::Describe(uint32_t header,TextureDesc& out){out.width=header;out.height=64;return true;}
bool UnitTexcoords(const Assembled&){return false;}
'''

RECORDER = r'''
struct Heap{void* Get(){return nullptr;}};
struct Frame{uint32_t srv=0;};
struct D3D12Backend {
    Target *bound_rt_=nullptr,*bound_ds_=nullptr;
    Extension* ext_=nullptr;
    Frame frame;uint64_t frame_=0;
    Frame& CurrentFrame(){return frame;}
    uint32_t AllocSrvSlots(uint32_t n);
    struct Alloc{uint8_t* cpu;uint64_t gpu;};
    std::vector<std::vector<uint8_t>> uploads;
    uint64_t regs[4]{};
    unsigned binds=0,views=0,samplers=0;
    Heap srv_heap_,smp_heap_;
    uint32_t srv_inc_=1,smp_inc_=1;
    D3D12Backend *cl_=this,*dev_=this;
    Alloc Upload(size_t n,unsigned align){
        CHECK(align==256);
        uploads.emplace_back(n);return {uploads.back().data(),uploads.size()*4096};
    }
    void SetGraphicsRootConstantBufferView(unsigned r,uint64_t addr){CHECK(r<2);regs[r]=addr;++binds;}
    uint64_t Cpu(void*,unsigned slot,unsigned){return slot;}
    uint64_t Gpu(void*,unsigned slot,unsigned){return slot;}
    void SetGraphicsRootDescriptorTable(unsigned r,uint64_t slot){CHECK(r==2||r==3);regs[r]=slot;++binds;}
    struct Descriptor {ID3D12Resource* res;D3D12_SHADER_RESOURCE_VIEW_DESC desc;} descriptors[kSrvCount]{};
    void CreateShaderResourceView(ID3D12Resource* res,const D3D12_SHADER_RESOURCE_VIEW_DESC* d,uint64_t slot){
        CHECK(slot<kSrvCount);++views;descriptors[slot].res=res;std::memcpy(&descriptors[slot].desc,d,sizeof(*d));
    }
    unsigned EnsureStageSamplers(const State&,const DrawTextures&,bool){return ++samplers;}
    void FillPointConstants(DrawConstants&)const;
    void FillTexelConstants(int,const TextureDesc&,const DrawTextures&,DrawConstants&);
    void FillTextureConstants(const State&,const DrawTextures&,DrawConstants&);
    void UploadConstants(const State&,const DrawShaders&,const PsoKey&,const DrawTextures&,GuestExtent,DrawConstants&);
    void SetTextureViewsAndSamplers(const State&,const Assembled&,DrawTextures&);
};
struct Edit : Extension {
    float x=0,y=0;
    void Constants(float (*v)[4],float* extra,const Target*,uint32_t) override{v[191][3]+=x;extra[1]=y;}
};
'''

REPLAY = r'''
int main(){
    D3D12Backend b; State s{}; DrawTextures stages{}; DrawShaders sh{}; PsoKey k{};
    k.topo=uint32_t(Topology::Triangles);sh.prog=true;
    s.zscale=16777215;s.sample_scale_x=s.sample_scale_y=1;
    s.viewport.w=640;s.viewport.h=480;s.viewport.max_z=1;s.textures[0]=128;
    Edit edit; b.ext_=&edit;
    unsigned draws=0;
    auto run=[&](){
        unsigned slot=(b.frame_%kFrames)*(kSrvCount/kFrames)+b.frame.srv;
        auto count=b.uploads.size();
        auto original=s.vsc,expected=original;
        DrawConstants ref{},out{};
        GuestExtent size{640,480};
        FillSurfaceConstants(s,size,sh.prog,ref);
        FillFogConstants(s,sh.prog,ref);
        FillCombinerConstants(s,ref);
        if(b.ext_){expected[191][3]+=edit.x;ref.ext[1]=edit.y;}
        b.FillTextureConstants(s,stages,ref);
        if(sh.fixed_transform){FillTransformConstants(s,size,ref);FillLightConstants(s,sh.fk,ref);}
        b.UploadConstants(s,sh,k,stages,size,out);
        b.SetTextureViewsAndSamplers(s,Assembled{},stages);++draws;
        CHECK(!std::memcmp(&original,&s.vsc,sizeof(original)));
        CHECK(!std::memcmp(&ref,&out,sizeof(ref)));
        CHECK(b.uploads.size()==count+2);
        CHECK(b.regs[0]==(count+1)*4096&&b.regs[1]==(count+2)*4096);
        CHECK(!std::memcmp(b.uploads.at(b.regs[0]/4096-1).data(),&expected,sizeof(expected)));
        CHECK(!std::memcmp(b.uploads.at(b.regs[1]/4096-1).data(),&ref,sizeof(ref)));
        CHECK(b.regs[2]==slot&&b.views==4*draws&&b.binds==4*draws&&b.regs[3]==draws);
        for(unsigned i=0;i<4;++i){
            const auto& d=b.descriptors[b.regs[2]+i];
            CHECK(d.res==stages.res[i]&&!std::memcmp(&d.desc,&stages.sv[i],sizeof(d.desc)));
        }
    };
    run(); auto original=b.uploads;
    run();edit.x=2;run();edit.y=7;run();
    edit.x=edit.y=0;run();
    b.ext_=nullptr;s.vsc[191][3]=-0.f;run();
    s.vsc[191][3]=0;run();
    s.rs[kRsShadowFunc]=0x203;run();
    s.sample_scale_x=s.sample_scale_y=.5f;run();
    stages.rt[0]=true;stages.wide[0]=2;run();
    sh.fixed_transform=true;sh.prog=false;run();
    s.transforms[kTsTexture0+3][15]=1;run();
    stages.info[3].kind=kTexCube;run();
    stages.res[3]=reinterpret_cast<ID3D12Resource*>(uintptr_t(0x1000));run();
    stages.sv[3].TextureCube.MipLevels=3;run();
    stages.res[3]=reinterpret_cast<ID3D12Resource*>(uintptr_t(0x2000));run();
    run();
    CHECK(original[0]==b.uploads[0]&&original[1]==b.uploads[1]);
    b.frame.srv=kSrvCount/kFrames-4;run();
    b.frame.srv=0;++b.frame_;run();run();
    std::printf("draw uploads passed: %u draws, %zu/%u uploads, %u/%u views, %u binds\n",
                draws,b.uploads.size(),2*draws,b.views,4*draws,b.binds);
}
'''
