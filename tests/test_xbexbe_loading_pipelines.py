"""Replay loading and first-draw pipeline creation with real cache files and a mock device."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from test_xbexbe_io_apc import function

ROOT = Path(__file__).resolve().parents[1]
GPU = ROOT / "third_party/XboxXBERecomp/runtime/gpu"


class LoadingPipelineTests(unittest.TestCase):
    def test_prepare_promote_and_recover(self):
        compiler = shutil.which("clang++")
        if not compiler:
            self.skipTest("clang++ required")
        src = (GPU / "d3d12.cpp").read_text()
        title = (ROOT / "xbexbe/src/common/shader_preparation.cpp").read_text()
        shaders = (GPU / "shaders.cpp").read_text()

        def block(first, after):
            i = src.index(first)
            return src[i:src.index(after, i)]

        stamp = "".join(function(title, name) for name in (
            "bool HexDigest(", "std::string Digest(", "std::string ReadFile(",
            "std::filesystem::path StampPath(", "std::string StampPrefix(", "bool ValidStamp(",
            "std::vector<gpu::LoadingPipeline> ReadLoadingPipelines(", "bool WriteStamp("))
        cache = block("using ShaderDigest =", "std::optional<ShaderDigest> ShaderCompilerIdentity(")
        cache += block("std::filesystem::path ShaderCachePath(", "ID3DBlob* D3D12Backend::Compile(")
        helpers = function(shaders, "uint64_t Hash(").replace("uint64_t Hash(", "uint64_t gpu::Hash(")
        helpers += block("constexpr DXGI_FORMAT kBgra =", "constexpr uint32_t kQueries")
        helpers += block("struct PsoKey {", "// Blit's settings")
        helpers += block("constexpr uint32_t kBlendDestColor", "// D3DTADDRESS")
        helpers += function(src, "float Bits(") + function(src, "uint32_t SimpleState(")
        fields = block("    std::unordered_map<uint64_t, ComPtr<ID3D12PipelineState>> psos_;",
                       "    std::unordered_map<uint64_t, uint32_t> samplers_;")
        present = function(src, "void D3D12Backend::Present(")
        self.assertEqual(present.count("WarmLoadingPipeline("), 1)
        warm = present[present.index("if (auto loading = g_loading_pipelines)"):present.index("// Close the current Present")]
        backend = MOCK.replace("/*fields*/", fields).replace("/*warm*/", warm)
        backend += block("uint32_t FillInputLayout(", "// a point is drawn")
        backend += block("void KeyBlend(", "// alpha test off:")
        backend += function(src, "void D3D12Backend::WarmLoadingPipeline(")
        backend += function(src, "ID3D12PipelineState* D3D12Backend::EnsurePipeline(")
        with tempfile.TemporaryDirectory(prefix="loading-pso-", dir=ROOT / "build") as temp:
            cpp, exe = Path(temp) / "fixture.cpp", Path(temp) / "fixture.exe"
            cpp.write_text(HEAD + stamp + cache + helpers + backend + REPLAY)
            for command in ([compiler, "-std=c++20", "-O2", "-fuse-ld=lld", "-I", str(GPU.parent),
                             str(cpp), "-ld3dcompiler", "-lbcrypt", "-o", str(exe)], [str(exe)]):
                result = subprocess.run(command, cwd=temp, capture_output=True, text=True, timeout=60)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("loading pipelines passed", result.stdout)
            print(result.stdout.strip())


HEAD = r'''
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <d3d12.h>
#include <d3dcompiler.h>
#include <bcrypt.h>
#include <wrl/client.h>
#pragma comment(lib,"d3dcompiler.lib")
#pragma comment(lib,"bcrypt.lib")
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <unordered_map>
#include "gpu/backend.h"
#include "gpu/shaders.h"
#include "gpu/vertex.h"
using namespace gpu;
using Microsoft::WRL::ComPtr;
#define CHECK(x) do{if(!(x)){std::fprintf(stderr,"line %d: %s\n",__LINE__,#x);std::exit(90);}}while(0)
#define LOGE(...) ((void)0)
namespace diag {bool Perf(){return false;}}
struct PerfScope {int n;bool measure;};
struct {int psos,cache_read,cache_write;} g_perf;
namespace app {std::filesystem::path ExeDir(){return std::filesystem::current_path();}}
constexpr size_t kTotal=4514;
constexpr char kShaderPreparationBuild[]="fixture";
std::string g_compiler(64,'a');
std::string gpu::ShaderCompilerCacheIdentity(){return g_compiler;}
'''

MOCK = r'''
// Use a distinct reference-counted object as each mock PSO, without a GPU.
#define ID3D12PipelineState ID3DBlob
struct Device {
    unsigned calls=0, samples=1;
    bool fail=false;
    Device* Get(){return this;}
};
HRESULT CreateMeasuredPipeline(Device* device,const D3D12_GRAPHICS_PIPELINE_STATE_DESC& d,
                               ComPtr<ID3D12PipelineState>& out){
    ++device->calls;
    CHECK(d.SampleDesc.Count==device->samples && d.RasterizerState.MultisampleEnable==(device->samples>1));
    CHECK(d.VS.BytecodeLength && d.PS.BytecodeLength && d.PrimitiveTopologyType==D3D12_PRIMITIVE_TOPOLOGY_TYPE_TRIANGLE);
    CHECK(d.InputLayout.NumElements==6 || d.InputLayout.NumElements==7);
    for(unsigned i=0;i<d.InputLayout.NumElements;++i){
        auto& e=d.InputLayout.pInputElementDescs[i];
        CHECK(e.Format==DXGI_FORMAT_R32G32B32A32_FLOAT && e.AlignedByteOffset==16*i && e.SemanticIndex==i);
    }
    return device->fail ? E_FAIL : D3DCreateBlob(4,&out);
}
struct Target {
    DXGI_FORMAT fmt=kBgra;
    unsigned w=640,h=480,gw=640,gh=480,samples=1;
    Target* res=this;
    D3D12_RESOURCE_DESC GetDesc(){D3D12_RESOURCE_DESC d{};d.SampleDesc.Count=samples;return d;}
};
struct D3D12Backend {
    /*fields*/
    Device dev_;
    ComPtr<ID3D12RootSignature> root_;
    Target target;
    Target *bound_rt_=&target,*bound_ds_=&target;
    unsigned msaa_samples_=1;
    void KeyDepthStencil(const State&,const Assembled&,PsoKey&);
    void BuildPipelineKey(const State&,const Assembled&,uint64_t,uint64_t,PsoKey&);
    void FillPipelineDesc(const PsoKey&,ID3DBlob*,ID3DBlob*,D3D12_GRAPHICS_PIPELINE_STATE_DESC&) const;
    void ExpandPoints(D3D12_GRAPHICS_PIPELINE_STATE_DESC&){CHECK(false);}
    void WarmLoadingPipeline(LoadingPipelines) noexcept;
    ID3D12PipelineState* EnsurePipeline(const PsoKey&,ID3DBlob*,ID3DBlob*);
    void Present(){/*warm*/}
};
'''

REPLAY = r'''
static std::vector<LoadingPipeline> recipes;
void Frame(D3D12Backend& b){
    g_loading_pipelines=[]()->const std::vector<LoadingPipeline>&{return recipes;};
    const auto count=b.dev_.calls;
    b.Present();
    CHECK(!g_loading_pipelines && b.dev_.calls<=count+1);
    const auto after=b.dev_.calls;
    b.Present(); // No loading request on a normal frame.
    CHECK(b.dev_.calls==after);
}
PsoKey DrawKey(D3D12Backend& b,unsigned index){
    State s{}; Assembled a{};
    s.rs[kRsFillMode]=0x1b02;
    s.rs[kRsCullMode]=index==0?0x900:0;
    s.rs[kRsZEnable]=s.rs[kRsStencilEnable]=1;
    s.rs[kRsStencilFail]=s.simple[kMStencilZFail/4]=0x1e00;
    s.simple[kMZWriteEnable/4]=1;
    s.simple[kMZFunc/4]=0x203;
    s.simple[kMStencilFunc/4]=0x207;
    s.simple[kMStencilMask/4]=s.simple[kMStencilWriteMask/4]=255;
    s.simple[kMColorWriteEnable/4]=0x01010101;
    for(unsigned i=0;i<(index==0?6:7);++i){
        a.regs|=1<<i;
        a.elements[i]={DXGI_FORMAT_R32G32B32A32_FLOAT,0,uint16_t(16*i)};
    }
    PsoKey k;
    b.BuildPipelineKey(s,a,recipes[index].vs,recipes[index].ps,k);
    return k;
}
int main(){
    const unsigned jobs[]={2593,3495,2591,4485,4483};
    const uint64_t expected[]={0x5300a4042a6011b7ull,0x78ff7c62f101b10eull,0x0990fa4d989f186cull};
    std::vector<std::string> keys(kTotal,std::string(64,'0'));
    ComPtr<ID3DBlob> shaders[5]; ShaderDigest ids[5]{};
    for(unsigned i=0;i<5;++i){
        const char* src=i<3?"float4 main(float4 p:ATTR0):SV_Position{return p;}":"float4 main():SV_Target{return 1;}";
        CHECK(SUCCEEDED(D3DCompile(src,strlen(src),nullptr,nullptr,nullptr,"main",i<3?"vs_5_0":"ps_5_0",0,0,&shaders[i],nullptr)));
        ids[i].fill(uint8_t(0x11*(i+1)));
        keys[jobs[i]]=std::string(64,char('1'+i));
        CHECK(WriteShaderCache(ids[i],shaders[i].Get()));
    }
    CHECK(WriteStamp(keys));
    recipes=ReadLoadingPipelines();
    CHECK(recipes.size()==3);
    D3D12Backend b;
    for(unsigned samples:{1,2,4,8,1}){
        b.msaa_samples_=b.dev_.samples=b.target.samples=samples;
        for(unsigned i=0;i<3;++i){
            auto k=DrawKey(b,i);
            auto h=Hash(&k,sizeof(k));
            if(samples==1)CHECK(h==expected[i]);else CHECK(h!=expected[i]);
            unsigned pixel=i==1?4:3;
            CHECK(recipes[i].vertex_key==keys[jobs[i]] && recipes[i].pixel_key==keys[jobs[pixel]]);
            auto real=[&]{return b.EnsurePipeline(k,shaders[i].Get(),shaders[pixel].Get());};
            auto before=b.dev_.calls;
            Frame(b);
            if(b.psos_.contains(h)){
                CHECK(samples==1 && before==12 && b.dev_.calls==before);
                continue;
            }
            CHECK(b.prepared_.size()==1 && b.prepared_.contains(h) && b.dev_.calls==before+1);
            auto* prepared=b.prepared_.at(h).state.Get();
            CHECK(real()==prepared && b.prepared_.empty() && b.psos_.contains(h));
            CHECK(real()==prepared && b.dev_.calls==before+1);
        }
        Frame(b);
        CHECK(b.prepared_.empty());
    }
    CHECK(b.psos_.size()==12 && b.dev_.calls==12);
    auto fallback=[&](unsigned calls){
        D3D12Backend t;
        t.dev_.fail=calls!=0;
        Frame(t);
        CHECK(t.dev_.calls==calls && t.prepared_.empty() && t.psos_.empty());
        t.dev_.fail=false;
        CHECK(t.EnsurePipeline(DrawKey(t,0),shaders[0].Get(),shaders[3].Get()));
        CHECK(t.dev_.calls==calls+1);
        Frame(t);
        CHECK(t.prepared_.size()==1);
    };
    fallback(1);
    recipes[0].vertex_key[1]='z';fallback(0);recipes[0].vertex_key=keys[jobs[0]];
    std::ofstream(ShaderCachePath(ids[3]),std::ios::binary)<<"short";
    fallback(0);
    CHECK(WriteShaderCache(ids[3],shaders[3].Get()));
    for(unsigned i:{0,3}){
        D3D12Backend t;
        Frame(t);
        CHECK(t.prepared_.size()==1);
        auto keep=t.prepared_.begin()->second.state;
        auto* data=static_cast<uint8_t*>(shaders[i]->GetBufferPointer());
        data[shaders[i]->GetBufferSize()-1]^=1;
        auto real=t.EnsurePipeline(DrawKey(t,0),shaders[0].Get(),shaders[3].Get());
        data[shaders[i]->GetBufferSize()-1]^=1;
        CHECK(real && real!=keep.Get() && t.dev_.calls==2 && t.prepared_.empty());
    }
    std::ofstream(StampPath(),std::ios::app)<<"bad";
    CHECK(ReadLoadingPipelines().empty());
    std::puts("loading pipelines passed: 3 recorded hashes, 1/2/4/8x, frame budget, promotion, stale VS/PS, cache and PSO recovery");
}
'''
