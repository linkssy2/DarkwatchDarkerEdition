"""Run actual sampler/target capture and final-image extent selection without a GPU."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from test_xbexbe_io_apc import function

ROOT = Path(__file__).resolve().parents[1]
SDK = ROOT / "third_party/XboxXBERecomp/runtime"


class CaptureMetadataTests(unittest.TestCase):
    def test_cache_hits_raw_effective_state_and_both_final_extents(self):
        compiler = shutil.which("clang++")
        if not compiler:
            self.skipTest("clang++ required for native capture fixture")
        source = (SDK / "gpu/d3d12.cpp").read_text()
        shader = (SDK / "gpu/shaders.cpp").read_text()
        helpers = "\n".join(function(source, s) for s in (
            "float Bits(", "void Color(", "D3D12_COMPARISON_FUNC Cmp(", "D3D12_TEXTURE_ADDRESS_MODE Address(",
            "uint32_t SimpleState("))
        begin = source.index("// D3DTEXF: 1 point")
        samplers = source[begin:source.index("uint32_t SimpleState(", begin)]
        finish = function(source, "void D3D12Backend::FinishCapture(")
        guest_image = function(source, "void D3D12Backend::CapSave(Target&")
        capture_inputs = function(source, "void D3D12Backend::CaptureInputs(")
        raw_inputs = function(source, "void D3D12Backend::CaptureRawInputs(")
        target_metadata = function(source, "bool D3D12Backend::CaptureTargetMetadata(")
        end_draw = function(source, "void D3D12Backend::EndDrawCapture(")
        begin = source.index("struct DrawTextures {")
        textures = source[begin:source.index("\n};", begin) + 4]
        # The only resource operation in this capture path is read-only GetDesc.
        # Supply that boundary without implementing a real COM GPU resource.
        textures = textures.replace("ID3D12Resource*", "CaptureResource*")
        fixture = r'''
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <algorithm>
#include <fstream>
#include <iterator>
#include <unordered_map>
#include "app/app.h"
#include "gpu/ext.h"
#include "gpu/vertex.h"
#include "gpu/sampler_policy.h"
#define CHECK(x) do { if (!(x)) { std::fprintf(stderr,"line %d: %s\n",__LINE__,#x);std::exit(90); } } while(0)
#define LOGI(...) ((void)0)
app::Settings& app::Get() { static Settings s;return s; }
app::Settings app::Snapshot() { return Get(); }
using namespace gpu;
using Microsoft::WRL::ComPtr;
struct CaptureResource {
    D3D12_RESOURCE_DESC desc{};unsigned queries=0;
    D3D12_RESOURCE_DESC GetDesc(){++queries;return desc;}
};
static std::unordered_map<uint32_t,TextureDesc> texture_descriptions;
bool gpu::Describe(uint32_t header,TextureDesc& out) {
    auto it=texture_descriptions.find(header);if(it==texture_descriptions.end())return false;
    out=it->second;return true;
}
''' + function(shader, "uint64_t Hash(").replace("uint64_t Hash(", "uint64_t gpu::Hash(") + helpers + textures + r'''
constexpr uint32_t kSamplerCount=2048;
constexpr uint32_t kQuadVertices=6;
constexpr int kVsConstants=192,kVsConstantBias=96;
struct Device {
    std::vector<D3D12_SAMPLER_DESC> made;
    void CreateSampler(const D3D12_SAMPLER_DESC* d,D3D12_CPU_DESCRIPTOR_HANDLE) { made.push_back(*d); }
};
struct Heap { void* Get(){return nullptr;} };
struct D3D12Backend {
    Device device;Device* dev_=&device;Heap smp_heap_;uint32_t smp_inc_=1,smp_used_=0;
    std::unordered_map<uint64_t,uint32_t> samplers_;FILE* cap_=nullptr;
    struct CapImage { ID3D12Resource* res;D3D12_RESOURCE_STATES* state;DXGI_FORMAT fmt;uint32_t w,h;float mul=1; };
    struct Saved { std::string name;CapImage image; };
    std::vector<Saved> saved;
    struct CapTex { ComPtr<ID3D12Resource> res;DXGI_FORMAT fmt;uint32_t data,w,h; };
    std::vector<CapTex> cap_tex_;std::filesystem::path cap_dir_="fixture";
    uint32_t bb_w_=2560,bb_h_=1440;Target target;Target* found=&target;unsigned steps=0;
    Target* bound_rt_=nullptr;Target* bound_ds_=nullptr;
    // Resource resolution is a controlled boundary here; the offscreen MSAA
    // fixture owns GPU resolves. Keep testing both capture extents and metadata.
    struct TargetRead { ID3D12Resource* res;D3D12_RESOURCE_STATES* state;DXGI_FORMAT fmt; };
    TargetRead ReadTarget(Target& t){return {t.res.Get(),&t.state,t.fmt};}
    D3D12_CPU_DESCRIPTOR_HANDLE Cpu(void*,uint32_t,uint32_t) { return {}; }
    uint32_t EnsureStageSamplers(const State&,const DrawTextures&,bool);
    bool CaptureTargetMetadata(const State&,const DrawTextures&,const DrawConstants&);
    void CaptureRawInputs(const Assembled&,uint32_t=4);
    void CaptureInputs(const State&,const Assembled&,const DrawConstants&,bool,uint32_t=4);
    void EndDrawCapture(const State&,const Assembled&,uint32_t,const DrawConstants&,const DrawTextures&);
    void FinishCapture(const Surface&);
    void CapSave(Target&,const char*);
    void CapSave(const CapImage& image,const char* name) { saved.push_back({name,image}); }
    void CapStep(const Surface&) { ++steps; }
    Target* FindTarget(const Surface&,bool) { return found; }
};
''' + samplers + guest_image + finish + target_metadata + raw_inputs + capture_inputs + end_draw + r'''
static std::string Read(FILE* f) {
    std::fflush(f);std::rewind(f);std::string s;char b[1024];
    while(size_t n=std::fread(b,1,sizeof(b),f))s.append(b,n);return s;
}
int main() {
    State s;DrawTextures textures{};
    auto& t=s.tss[0];t[kTssMinFilter]=2;t[kTssMagFilter]=1;t[kTssMipFilter]=0;
    t[kTssAddressU]=1;t[kTssAddressV]=2;t[kTssAddressW]=4;t[kTssMaxMipLevel]=2;t[kTssMaxAnisotropy]=8;
    float bias=-1.25f;std::memcpy(&t[kTssMipLodBias],&bias,4);
    auto& u=s.tss[1];u[kTssMinFilter]=u[kTssMagFilter]=u[kTssMipFilter]=2;
    u[kTssAddressU]=u[kTssAddressV]=u[kTssAddressW]=1;textures.sv[1].Texture2D.MipLevels=4;
    CaptureResource asset;textures.res[1]=&asset;textures.info[1].kind=kTex2D;
    textures.sv[1].ViewDimension=D3D12_SRV_DIMENSION_TEXTURE2D;
    app::Get().aniso=4;auto before=s.tss;D3D12Backend backend;
    CHECK(backend.EnsureStageSamplers(s,textures,true)==0&&backend.device.made.size()==4);
    auto descriptors=backend.device.made; // capture disabled creates the baseline descriptors
    FILE* log=std::tmpfile();CHECK(log);backend.cap_=log;
    CHECK(backend.EnsureStageSamplers(s,textures,true)==0&&backend.device.made.size()==4);
    std::string text=Read(log);
    CHECK(text.find("sampler0 raw min 2 mag 1 mip 0 address 1 2 4 lod_bias BFA00000 -1.25 max_mip 2 max_aniso 8")!=std::string::npos);
    CHECK(text.find("effective filter 10 min 1 mag 0 mip 0 address 3 2 4 lod_bias -1.25 min_lod 2 max_lod 2")!=std::string::npos);
    CHECK(text.find("effective filter 55 min 1 mag 1 mip 1 address 3 3 1")!=std::string::npos);
    CHECK(text.find("max_aniso 4 comparison 0 unit_uv_clamp 1 forced_aniso 4")!=std::string::npos);
    CHECK(s.tss==before&&!std::memcmp(descriptors.data(),backend.device.made.data(),4*sizeof(descriptors[0])));
    std::fclose(log);backend.cap_=nullptr;
    // Capture disabled still returns the same cached sampler without any diagnostic stream.
    CHECK(backend.EnsureStageSamplers(s,textures,true)==0&&backend.device.made.size()==4);
    backend.target.gw=640;backend.target.gh=480;backend.target.w=2560;backend.target.h=1440;
    // A successful resolve supplies a non-null source. This sentinel is only
    // recorded by CapSave and never dereferenced or owned as a COM resource.
    backend.target.res.Attach(reinterpret_cast<ID3D12Resource*>(uintptr_t(1)));
    backend.target.range=2;backend.cap_=std::fopen("capture.txt","w");CHECK(backend.cap_);
    backend.FinishCapture({});CHECK(!backend.cap_&&backend.steps==1&&backend.saved.size()==2);
    CHECK(backend.saved[0].name=="final"&&backend.saved[0].image.w==640&&backend.saved[0].image.h==480);
    CHECK(backend.saved[1].name=="final-render"&&backend.saved[1].image.w==2560&&backend.saved[1].image.h==1440);
    CHECK(backend.saved[0].image.mul==2&&backend.saved[1].image.mul==2);
    CHECK(backend.saved[0].image.state==&backend.target.state&&backend.saved[1].image.state==&backend.target.state);
    backend.target.res.Detach();
    std::ifstream in("capture.txt");text=std::string(std::istreambuf_iterator<char>(in),{});
    CHECK(text.find("final guest 640x480 render 2560x1440 window 2560x1440")!=std::string::npos);
    CHECK(text.find("before presentation aspect/gamma/UI")!=std::string::npos);
    backend.saved.clear();backend.found=nullptr;backend.cap_=std::tmpfile();CHECK(backend.cap_);
    backend.FinishCapture({});CHECK(backend.saved.empty()&&!backend.cap_);
    // A large target-sampling draw logs actual dimensions and every constant,
    // while the same large asset-only draw retains the old concise capture.
    State target_state;target_state.viewport={7,11,640,480,0.25f,0.75f};
    target_state.rs[kRsMultiSampleMode]=2;target_state.rs[kRsMultiSampleRenderTargetMode]=1;
    target_state.rs[kRsMultiSampleAntiAlias]=1;target_state.sample_scale_x=target_state.sample_scale_y=0.5f;
    target_state.textures[0]=0x100;target_state.textures[1]=0x200;
    target_state.textures[2]=0x300;target_state.textures[3]=0x400;
    TextureDesc td;td.data=0x83EC4000;td.width=640;td.height=480;td.pitch=2560;td.format=0x12;td.linear=true;
    texture_descriptions[0x100]=td;texture_descriptions[0x200]=td;texture_descriptions[0x300]=td;
    CaptureResource resource;resource.desc.Width=2560;resource.desc.Height=1440;
    resource.desc.Format=DXGI_FORMAT_B8G8R8A8_UNORM;
    DrawTextures target_textures{};target_textures.rt[0]=true;target_textures.rt[2]=true;
    target_textures.res[0]=target_textures.res[1]=&resource;target_textures.k[0]=3;
    target_textures.wide[0]=4;target_textures.wide_y[0]=3; // stage2 unbound, stage3 invalid description
    DrawConstants constants{};constants.surf[0]=640;constants.surf[1]=480;constants.surf[2]=0.5f;
    constants.texsize[0][0]=640;constants.texsize[0][1]=480;
    constants.texsize[0][2]=-0.25f;constants.texsize[0][3]=-0.125f;
    constants.spread[0][0]=0.25f;constants.spread[0][1]=0.5f;constants.spread[0][2]=3;
    target_state.vsc[0]={1,2,3,4};target_state.vsc[191]={5,6,7,8};
    Assembled assembled;assembled.regs=1;assembled.vertices={1,2,3,4,5,6,7,8};
    auto saved_constants=constants;auto saved_vsc=target_state.vsc;auto saved_viewport=target_state.viewport;
    auto saved_renderstates=target_state.rs;
    auto saved_textures=target_state.textures;auto saved_stages=target_textures;auto saved_resource=resource.desc;
    log=std::tmpfile();CHECK(log);backend.cap_=log;
    backend.EndDrawCapture(target_state,assembled,120,constants,target_textures);text=Read(log);
    CHECK(text.find("target_sample viewport 7 11 640 480 z 0.25 0.75 surface 640 480 0.5 0")!=std::string::npos);
    CHECK(text.find("multisample 2 target_mode 1 aa 1 effective_scale 0.5 0.5")!=std::string::npos);
    CHECK(text.find("stage 0 header 00000100 data 83EC4000 target 1 bound 1 guest 640x480 pitch 2560 format 12 linear 1 resource 2560x1440")!=std::string::npos);
    CHECK(text.find("scale 3 wide 4 3 texsize 640 480 -0.25 -0.125 spread 0.25 0.5 3 0")!=std::string::npos);
    CHECK(text.find("stage 1 header 00000200 data 83EC4000 target 0 bound 1")!=std::string::npos);
    CHECK(text.find("stage 2 header 00000300 data 83EC4000 target 1 bound 0")!=std::string::npos);
    CHECK(text.find("resource 0x0 resource_format 0")!=std::string::npos&&text.find("stage 3")==std::string::npos);
    CHECK(text.find("verts [ 1 2 3 4 ] [ 5 6 7 8 ]")!=std::string::npos);
    CHECK(text.find("c-96 1 2 3 4")!=std::string::npos&&text.find("c95 5 6 7 8")!=std::string::npos);
    unsigned constant_rows=0;size_t at=0;while((at=text.find("\n     c",at))!=std::string::npos){++constant_rows;++at;}
    CHECK(constant_rows==192&&text.find("c16 0 0 0 0")!=std::string::npos&&resource.queries==2);
    CHECK(!std::memcmp(&constants,&saved_constants,sizeof(constants))&&target_state.vsc==saved_vsc);
    CHECK(target_state.rs==saved_renderstates&&target_state.sample_scale_x==.5f&&target_state.sample_scale_y==.5f);
    CHECK(!std::memcmp(&target_state.viewport,&saved_viewport,sizeof(saved_viewport))&&target_state.textures==saved_textures);
    CHECK(!std::memcmp(&target_textures,&saved_stages,sizeof(saved_stages))&&!std::memcmp(&resource.desc,&saved_resource,sizeof(saved_resource)));
    std::fclose(log);target_textures.rt[0]=target_textures.rt[2]=false;
    log=std::tmpfile();CHECK(log);backend.cap_=log;
    backend.EndDrawCapture(target_state,assembled,120,constants,target_textures);text=Read(log);
    CHECK(text.find("target_sample")==std::string::npos&&text.find("\n     c")==std::string::npos&&resource.queries==2);
    std::fclose(log);log=std::tmpfile();CHECK(log);backend.cap_=log;
    backend.EndDrawCapture(target_state,assembled,4,constants,target_textures);text=Read(log);
    CHECK(text.find("c-96 1 2 3 4")!=std::string::npos&&text.find("c95 5 6 7 8")!=std::string::npos);
    CHECK(text.find("c16 0 0 0 0")==std::string::npos&&text.find("target_sample")==std::string::npos);
    std::fclose(log);backend.cap_=nullptr;
    // Raw target draws expose bounded source records rather than silently
    // printing no vertices. Truncated/oversized/zero/null spans are not read.
    assembled.vertices.clear();assembled.regs=0xB;assembled.decode=0x6000;assembled.vertex_count=20;
    assembled.buffer_count=6;assembled.elements[0]={2,0,0};assembled.elements[1]={3,0,12};assembled.elements[3]={16,0,24};
    std::array<uint8_t,168> raw{};for(unsigned i=0;i<raw.size();++i)raw[i]=uint8_t(i);auto raw_before=raw;
    assembled.buffers[0]={raw.data(),144,36}; // exactly four complete records
    assembled.buffers[1]={raw.data()+144,5,3}; // one3-byte record, incomplete second
    assembled.buffers[2]={reinterpret_cast<const uint8_t*>(1),1000,257};
    assembled.buffers[3]={reinterpret_cast<const uint8_t*>(1),1000,0};
    assembled.buffers[4]={nullptr,1000,4};assembled.buffers[5]={reinterpret_cast<const uint8_t*>(1),2,4};
    uint16_t ix16[14];for(unsigned i=0;i<14;++i)ix16[i]=uint16_t(100+i);
    assembled.index_src=ix16;assembled.index_count=14;assembled.index16=true;assembled.base_vertex=-100;
    target_textures.rt[0]=true;log=std::tmpfile();CHECK(log);backend.cap_=log;
    backend.EndDrawCapture(target_state,assembled,120,constants,target_textures);text=Read(log);
    CHECK(text.find("raw_layout regs 000B decode 0000000000006000 vertices 20 buffers 6 indices 14 index16 1 base_vertex -100")!=std::string::npos);
    CHECK(text.find("raw_element v3 format 16 buffer 0 offset 24")!=std::string::npos);
    CHECK(text.find("raw_buffer 0 stride 36 bytes 144 sampled 4")!=std::string::npos);
    CHECK(text.find("raw_vertex buffer 0 vertex 0 dwords 03020100 07060504")!=std::string::npos);
    CHECK(text.find("raw_vertex buffer 0 vertex 4")==std::string::npos);
    CHECK(text.find("raw_vertex buffer 1 vertex 0 dwords tail 90 91 92")!=std::string::npos);
    CHECK(text.find("raw_vertex buffer 1 vertex 1")==std::string::npos);
    for(unsigned i=2;i<6;++i)CHECK(text.find("raw_vertex buffer "+std::to_string(i))==std::string::npos);
    CHECK(text.find("raw_indices 100 101 102 103 104 105 106 107 108 109 110 111")!=std::string::npos);
    CHECK(text.find("110 111 112")==std::string::npos&&raw==raw_before);
    std::fclose(log);uint32_t ix32[]={0x12345678u,0xFFFFFFFFu};
    assembled.index_src=ix32;assembled.index_count=2;assembled.index16=false;assembled.buffer_count=0;
    log=std::tmpfile();CHECK(log);backend.cap_=log;backend.CaptureRawInputs(assembled);text=Read(log);
    CHECK(text.find("raw_indices 305419896 4294967295")!=std::string::npos);
    std::fclose(log);backend.cap_=nullptr;
    // A pair of additive, depth-tested world sprites is twelve vertices. Both
    // centers and the complete shader projection must survive capture. The
    // original four-vertex summary silently omitted the second sprite.
    target_textures.rt[0]=false;
    target_state.rs[kRsZEnable]=1;
    target_state.simple[kMBlendEnable>>2]=1;
    target_state.simple[kMDestBlend>>2]=1;
    assembled=Assembled{};assembled.regs=1;assembled.vertex_count=100;assembled.buffer_count=1;
    std::array<uint32_t,100> batch{};for(unsigned i=0;i<batch.size();++i)batch[i]=i;
    assembled.buffers[0]={reinterpret_cast<const uint8_t*>(batch.data()),uint32_t(sizeof(batch)),4};
    assembled.index_src=batch.data();assembled.index_count=100;assembled.index16=false;
    auto capture=[&](uint32_t count) {
        FILE* f=std::tmpfile();CHECK(f);backend.cap_=f;
        backend.EndDrawCapture(target_state,assembled,count,constants,target_textures);
        auto result=Read(f);std::fclose(f);backend.cap_=nullptr;return result;
    };
    saved_renderstates=target_state.rs;auto saved_simple=target_state.simple;
    text=capture(12);
    CHECK(text.find("additive_world_sample viewport 7 11 640 480 z 0.25 0.75 surface 640 480 0.5 0 effective_scale 0.5 0.5 vertex_limit 12")!=std::string::npos);
    CHECK(text.find("raw_buffer 0 stride 4 bytes 400 sampled 12")!=std::string::npos);
    CHECK(text.find("raw_vertex buffer 0 vertex 11 dwords 0000000B")!=std::string::npos);
    CHECK(text.find("raw_vertex buffer 0 vertex 12")==std::string::npos);
    CHECK(text.find("c16 0 0 0 0")!=std::string::npos);
    text=capture(96);
    CHECK(text.find("raw_vertex buffer 0 vertex 95 dwords 0000005F")!=std::string::npos);
    CHECK(text.find("raw_vertex buffer 0 vertex 96")==std::string::npos);
    CHECK(text.find(" 93 94 95")!=std::string::npos&&text.find(" 94 95 96")==std::string::npos);
    for(unsigned count:{0u,97u,120u})CHECK(capture(count).find("additive_world_sample")==std::string::npos);
    // Past the additive cutoff the independent fixed-alpha path still captures through 1024.
    text=capture(97);
    CHECK(text.find("fixed_world_sample")!=std::string::npos);
    CHECK(text.find("raw_buffer 0 stride 4 bytes 400 sampled 97")!=std::string::npos);
    CHECK(capture(1025).find("raw_vertex")==std::string::npos);
    assembled.pretransformed=true;
    CHECK(capture(97).find("raw_vertex")==std::string::npos);
    assembled.pretransformed=false;
    target_state.rs[kRsZEnable]=0;CHECK(capture(12).find("additive_world_sample")==std::string::npos);
    target_state.rs[kRsZEnable]=1;target_state.simple[kMBlendEnable>>2]=0;
    CHECK(capture(12).find("additive_world_sample")==std::string::npos);
    target_state.simple[kMBlendEnable>>2]=1;target_state.simple[kMDestBlend>>2]=0x303;
    CHECK(capture(12).find("additive_world_sample")==std::string::npos);
    target_state.simple[kMDestBlend>>2]=1;target_textures.res[0]=target_textures.res[1]=nullptr;
    CHECK(capture(12).find("additive_world_sample")==std::string::npos);
    target_textures.res[0]=target_textures.res[1]=&resource;
    // Truncated spans still bound the sample even when the batch qualifies.
    assembled.buffers[0].bytes=9;text=capture(12);
    CHECK(text.find("sampled 2")!=std::string::npos&&text.find("raw_vertex buffer 0 vertex 2")==std::string::npos);
    assembled.buffers[0].bytes=sizeof(batch);assembled.vertices.resize(400);
    for(unsigned i=0;i<400;++i)assembled.vertices[i]=float(i);
    text=capture(12);
    CHECK(text.find("[ 44 45 46 47 ]")!=std::string::npos&&text.find("[ 48 49 50 51 ]")==std::string::npos);
    CHECK(text.find("raw_vertex")==std::string::npos);
    CHECK(target_state.rs==saved_renderstates&&target_state.simple==saved_simple&&target_state.vsc==saved_vsc);
    CHECK(!std::memcmp(&constants,&saved_constants,sizeof(constants))&&target_state.textures==saved_textures);
    CHECK(!std::memcmp(&target_state.viewport,&saved_viewport,sizeof(saved_viewport)));
    for(unsigned i=0;i<batch.size();++i)CHECK(batch[i]==i);
    std::puts("capture metadata preserves sampler state/cache and both final extents");
}
'''
        with tempfile.TemporaryDirectory(prefix="xbexbe-capture-", dir=ROOT / "build") as temporary:
            folder = Path(temporary)
            src, exe = folder / "test.cpp", folder / "test.exe"
            src.write_text(fixture)
            result = subprocess.run([compiler, "-std=c++20", "-O1", "-fuse-ld=lld", "-I", str(SDK),
                                     str(src), "-o", str(exe)], capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            result = subprocess.run([str(exe)], cwd=folder, capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("capture metadata preserves", result.stdout)


if __name__ == "__main__":
    unittest.main()
