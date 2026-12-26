"""Execute real renderer sizing/rect/copy/filter helpers without a GPU.

COM allocation and command submission are recorders. Shader compilation and
constant-buffer reflection use the real D3D compiler. This is not a pixel test.
"""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from test_xbexbe_io_apc import function

ROOT = Path(__file__).resolve().parents[1]
SDK = ROOT / "third_party/XboxXBERecomp/runtime"


class RenderResolutionTests(unittest.TestCase):
    def test_actual_allocations_rectangles_copies_filters_and_shader_layout(self):
        compiler = shutil.which("clang++")
        if not compiler:
            self.skipTest("clang++ required")
        source = (SDK / "gpu/d3d12.cpp").read_text()
        structs = "\n".join(source[source.index("struct " + name + " {"):source.index("\n};", source.index("struct " + name + " {")) + 4]
                            for name in ("BlitOptions", "DrawTextures", "GuestExtent"))
        helpers = "\n".join(function(source, s) for s in (
            "float Bits(", "void Color(", "D3D12_COMPARISON_FUNC Cmp(", "uint32_t SimpleState(",
            "D3D12_RESOURCE_DESC Texture2DDesc(", "uint8_t ShadowDepthKind(", "D3D12_RECT ScaledRect(",
            "void FillSurfaceConstants("))
        rects = source[source.index("constexpr uint32_t kGuestRectBytes"):source.index("// one Blit per rect")]
        methods = "\n".join(function(source, s) for s in (
            "void D3D12Backend::LoadSettings(", "void D3D12Backend::ApplySettings(",
            "bool D3D12Backend::CreateTargetResource(", "void D3D12Backend::SetViewportScissor(",
            "void D3D12Backend::FillPointConstants(", "void D3D12Backend::FillTexelConstants(",
            "ID3D12Resource* D3D12Backend::BindTargetTexture(",
            "void D3D12Backend::CopyByDraw(", "void D3D12Backend::CopyByRegion(", "void D3D12Backend::Copy("))
        alpha = next(s for s in source.splitlines() if s.startswith("constexpr float kAlphaTestAlways"))
        fixture = PREAMBLE + structs + alpha + helpers + rects + BACKEND + methods + DRIVER
        with tempfile.TemporaryDirectory(prefix="xbexbe-resolution-", dir=ROOT / "build") as temporary:
            folder = Path(temporary)
            src, exe = folder / "test.cpp", folder / "test.exe"
            src.write_text(fixture)
            r = subprocess.run([compiler, "-std=c++20", "-O1", "-fuse-ld=lld", "-I", str(SDK), str(src),
                                str(SDK / "gpu/shaders.cpp"), "-o", str(exe)], capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("resolution helpers passed", r.stdout)
            print(r.stdout.strip())


PREAMBLE = r'''
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <initguid.h>
#include <d3dcompiler.h>
#include <d3d11shader.h>
#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <cstddef>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <limits>
#include <unordered_map>
#include "app/app.h"
#include "gpu/ext.h"
#include "gpu/vertex.h"
// Isolate the extension boundary recorder from the SDK's actual global instance.
#define g_extension test_extension
#define CHECK(x) do { if(!(x)){std::fprintf(stderr,"line %d: %s\n",__LINE__,#x);std::exit(90);} } while(0)
#define LOG_FIRST(...) ((void)0)
using namespace gpu;
constexpr DXGI_FORMAT kBgra=DXGI_FORMAT_B8G8R8A8_UNORM;
constexpr uint32_t kFmtD16=0x2C,kFmtLinD16=0x30;
constexpr float kGlowBoxTexels=3,kUpscaledMin=1.01f;
static app::Mode requested{2560,1440};
app::Mode app::RenderSize(){return requested;}
app::Settings app::Snapshot(){return {};}
float app::RenderAspect(){return float(requested.width)/requested.height;}
static std::atomic<uint32_t> g_msaa_samples{1};
namespace diag {bool Perf(){return false;}}
static uint32_t guest[128];
namespace kernel { uint32_t R32(uint32_t p){CHECK(p%4==0&&p<sizeof(guest));return guest[p/4];} }
bool LatchCpuWrite(Target&){return false;}
bool gpu::CopySurfaceMemory(const Surface&,const Surface&,uint32_t,uint32_t,uint32_t){return false;}
struct {double copy=0;unsigned settings_changes=0;} g_perf;
struct PerfScope{double& x;};
// COM storage is a boundary recorder; the separate MSAA GPU test validates pixels.
struct Resource final : ID3D12Resource {
    D3D12_RESOURCE_DESC desc;ULONG refs=1;
    explicit Resource(D3D12_RESOURCE_DESC d):desc(d){}
    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID,void**)override{return E_NOINTERFACE;}
    ULONG STDMETHODCALLTYPE AddRef()override{return ++refs;}
    ULONG STDMETHODCALLTYPE Release()override{auto n=--refs;if(!n)delete this;return n;}
    HRESULT STDMETHODCALLTYPE GetPrivateData(REFGUID,UINT*,void*)override{return E_NOTIMPL;}
    HRESULT STDMETHODCALLTYPE SetPrivateData(REFGUID,UINT,const void*)override{return E_NOTIMPL;}
    HRESULT STDMETHODCALLTYPE SetPrivateDataInterface(REFGUID,const IUnknown*)override{return E_NOTIMPL;}
    HRESULT STDMETHODCALLTYPE SetName(LPCWSTR)override{return E_NOTIMPL;}
    HRESULT STDMETHODCALLTYPE GetDevice(REFIID,void**)override{return E_NOTIMPL;}
    HRESULT STDMETHODCALLTYPE Map(UINT,const D3D12_RANGE*,void**)override{return E_NOTIMPL;}
    void STDMETHODCALLTYPE Unmap(UINT,const D3D12_RANGE*)override{CHECK(false);}
#ifdef WIDL_EXPLICIT_AGGREGATE_RETURNS
    D3D12_RESOURCE_DESC* STDMETHODCALLTYPE GetDesc(D3D12_RESOURCE_DESC* out)override{*out=desc;return out;}
#else
    D3D12_RESOURCE_DESC STDMETHODCALLTYPE GetDesc()override{return desc;}
#endif
    D3D12_GPU_VIRTUAL_ADDRESS STDMETHODCALLTYPE GetGPUVirtualAddress()override{return 0;}
    HRESULT STDMETHODCALLTYPE WriteToSubresource(UINT,const D3D12_BOX*,const void*,UINT,UINT)override{return E_NOTIMPL;}
    HRESULT STDMETHODCALLTYPE ReadFromSubresource(void*,UINT,UINT,UINT,const D3D12_BOX*)override{return E_NOTIMPL;}
    HRESULT STDMETHODCALLTYPE GetHeapProperties(D3D12_HEAP_PROPERTIES*,D3D12_HEAP_FLAGS*)override{return E_NOTIMPL;}
};
struct Device {
    std::vector<D3D12_RESOURCE_DESC> allocations;
    HRESULT CreateCommittedResource(const D3D12_HEAP_PROPERTIES*,D3D12_HEAP_FLAGS,const D3D12_RESOURCE_DESC* d,
                                    D3D12_RESOURCE_STATES,const D3D12_CLEAR_VALUE*,REFIID,void** out){
        CHECK(d->Width&&d->Height);allocations.push_back(*d);*out=new Resource(*d);return S_OK;
    }
};
struct Commands {
    std::vector<D3D12_VIEWPORT> viewports;std::vector<D3D12_RECT> scissors;
    struct Region{UINT x,y;D3D12_BOX box;};std::vector<Region> regions;
    void RSSetViewports(unsigned n,const D3D12_VIEWPORT* v){CHECK(n==1);viewports.push_back(*v);}
    void RSSetScissorRects(unsigned n,const D3D12_RECT* r){CHECK(n==1);scissors.push_back(*r);}
    void OMSetRenderTargets(unsigned,const D3D12_CPU_DESCRIPTOR_HANDLE*,BOOL,const void*){}
    void CopyTextureRegion(const D3D12_TEXTURE_COPY_LOCATION*,UINT x,UINT y,UINT z,const D3D12_TEXTURE_COPY_LOCATION*,const D3D12_BOX* b){CHECK(!z);regions.push_back({x,y,*b});}
};
struct TestExtension {
    bool remake=false;float scale_factor=1,last_scale=0;unsigned resets=0;
    bool Settings(){return remake;}
    template<class B>void Reset(B& b){++resets;CHECK(b.targets_.empty());}
    void MakeTarget(const Surface&,bool,uint32_t,uint32_t,float& scale,DXGI_FORMAT&){last_scale=scale;scale*=scale_factor;}
    void Sampled(const TextureDesc&,const Target*,uint8_t,TexInfo&){}
};
static std::unique_ptr<TestExtension> g_extension;
'''

BACKEND = r'''
struct D3D12Backend {
    uint32_t guest_w_=640,guest_h_=480;float scale_=1,scale_x_=1;TestExtension* ext_=nullptr;
    uint32_t msaa_requested_=1,msaa_samples_=1;
    bool gtao_active_=false;struct {void Reset(){}} gtao_;
    uint32_t SelectSamples(uint32_t request){CHECK(request==1);return 1;}
    Device device;Device* dev_=&device;Commands commands;Commands* cl_=&commands;
    Target* bound_rt_=nullptr;Target* bound_ds_=nullptr;Target* draw_rt_=nullptr;Target* draw_ds_=nullptr;
    std::unordered_map<uint64_t,Target> targets_;std::vector<uint32_t> free_dsv_,free_rtv_;
    unsigned flushes=0;FILE* cap_=nullptr;unsigned cap_i_=0;
    struct {void* Get(){return nullptr;}} rtv_heap_;uint32_t rtv_inc_=1;
    struct CopyList{uint32_t count,src_rects,dst_points;};
    struct Draw {D3D12_VIEWPORT viewport;std::array<float,4> uv;BlitOptions options;};std::vector<Draw> blits;
    void LoadSettings();void ApplySettings();bool CreateTargetResource(Target&,const Surface&);
    void SetViewportScissor(const State&,uint32_t);void FillPointConstants(DrawConstants&)const;
    void FillTexelConstants(int,const TextureDesc&,const DrawTextures&,DrawConstants&);
    ID3D12Resource* BindTargetTexture(const State&,int,const TextureDesc&,Target&,bool,DrawTextures&);
    void CopyByDraw(const Target&,ID3D12Resource*,D3D12_RESOURCE_STATES&,Target&,const CopyList&);
    void CopyByRegion(const Target&,ID3D12Resource*,D3D12_RESOURCE_STATES&,Target&,const CopyList&);
    void Copy(const Surface&,const Surface&,uint32_t,uint32_t,uint32_t);
    void Flush(){++flushes;CHECK(!targets_.empty());}
    void Transition(ID3D12Resource*,D3D12_RESOURCE_STATES& s,D3D12_RESOURCE_STATES next){s=next;}
    D3D12_CPU_DESCRIPTOR_HANDLE Cpu(void*,uint32_t,uint32_t){return {};}
    void UploadTarget(Target&,const Surface&) {CHECK(false);}
    ID3D12Resource* Feedback(Target&){CHECK(false);return nullptr;}
    Target* FindTarget(const Surface& s,bool){auto it=targets_.find(s.data);return it==targets_.end()?nullptr:&it->second;}
    Target* EnsureTarget(const Surface& s,bool d){return FindTarget(s,d);}
    void Resolve(Target&){}
    struct TargetRead {ID3D12Resource* res;D3D12_RESOURCE_STATES* state;DXGI_FORMAT fmt;};
    TargetRead ReadTarget(Target& t){CHECK(t.res->GetDesc().SampleDesc.Count==1);return {t.res.Get(),&t.state,t.fmt};}
    void CapSave(Target&,const char*){CHECK(false);}
    void Blit(ID3D12Resource*,DXGI_FORMAT,const float* uv,const BlitOptions& o){
        Draw d{commands.viewports.back(),{},o};std::copy(uv,uv+4,d.uv.begin());blits.push_back(d);
    }
};
'''

DRIVER = r'''
static void Near(float a,float b){CHECK(std::fabs(a-b)<1e-6f);}
static void Rect(const D3D12_RECT& r,LONG x0,LONG y0,LONG x1,LONG y1){CHECK(r.left==x0&&r.top==y0&&r.right==x1&&r.bottom==y1);}
static Target Make(uint32_t gw,uint32_t gh,uint32_t w,uint32_t h){
    Target t;t.gw=gw;t.gh=gh;t.w=w;t.h=h;t.drawn=true;
    t.res.Attach(new Resource(Texture2DDesc(kBgra,w,h)));return t;
}
static void Compile(const std::string& text,const char* profile,bool reflect){
    static HMODULE dll=LoadLibraryA("d3dcompiler_47.dll");CHECK(dll);
    auto compile=reinterpret_cast<decltype(&D3DCompile)>(GetProcAddress(dll,"D3DCompile"));CHECK(compile);
    ID3DBlob *code=nullptr,*errors=nullptr;
    auto hr=compile(text.data(),text.size(),"resolution",nullptr,nullptr,"main",profile,D3DCOMPILE_ENABLE_STRICTNESS,0,&code,&errors);
    if(FAILED(hr)&&errors)std::fprintf(stderr,"%s\n",static_cast<const char*>(errors->GetBufferPointer()));CHECK(SUCCEEDED(hr)&&code);
    if(reflect){
        auto reflection=reinterpret_cast<decltype(&D3DReflect)>(GetProcAddress(dll,"D3DReflect"));CHECK(reflection);
        ID3D11ShaderReflection* r=nullptr;CHECK(SUCCEEDED(reflection(code->GetBufferPointer(),code->GetBufferSize(),IID_ID3D11ShaderReflection,reinterpret_cast<void**>(&r))));
        auto buffer=r->GetConstantBufferByName("DC");D3D11_SHADER_BUFFER_DESC desc{};CHECK(SUCCEEDED(buffer->GetDesc(&desc)));CHECK(desc.Size==sizeof(DrawConstants));
        D3D11_SHADER_VARIABLE_DESC v{};CHECK(SUCCEEDED(buffer->GetVariableByName("hostscale")->GetDesc(&v)));
        CHECK(v.StartOffset==offsetof(DrawConstants,hostscale)&&v.Size==16);r->Release();
    }
    if(errors)errors->Release();code->Release();
}
int main(){
    D3D12Backend b;b.LoadSettings();Near(b.scale_x_,4);Near(b.scale_,3);
    Target t=Make(640,480,0,0);CHECK(b.CreateTargetResource(t,{}));CHECK(t.w==2560&&t.h==1440);
    Target depth=Make(640,480,0,0);depth.depth=true;CHECK(b.CreateTargetResource(depth,{}));CHECK(depth.w==t.w&&depth.h==t.h);
    CHECK(b.device.allocations[0].Flags==D3D12_RESOURCE_FLAG_ALLOW_RENDER_TARGET);
    CHECK(b.device.allocations[1].Flags==D3D12_RESOURCE_FLAG_ALLOW_DEPTH_STENCIL);
    auto off=Make(320,240,0,0);CHECK(b.CreateTargetResource(off,{}));CHECK(off.w==1280&&off.h==720);
    g_extension=std::make_unique<TestExtension>();b.LoadSettings();g_extension->scale_factor=.5f;
    CHECK(b.CreateTargetResource(t,{}));CHECK(g_extension->last_scale==3&&t.w==1280&&t.h==720);
    g_extension->scale_factor=1;CHECK(b.CreateTargetResource(t,{}));
    // A width-only aspect change must discard resources, even though vertical scale stays3.
    b.targets_.emplace(1,Make(640,480,2560,1440));b.targets_.emplace(2,Make(640,480,2560,1440));b.targets_[2].depth=true;
    requested={1920,1440};b.ApplySettings();CHECK(b.flushes==1&&b.targets_.empty()&&b.free_rtv_.size()==1&&b.free_dsv_.size()==1);
    CHECK(b.scale_x_==3&&b.scale_==3);b.ApplySettings();CHECK(b.flushes==1);
    // Vary fitted sizes and percentages, checking allocation rounding against requested dimensions.
    for(auto size:{app::Mode{2560,1440},app::Mode{1280,720},app::Mode{640,360},app::Mode{3840,2160},app::Mode{853,480}}){
        requested=size;b.LoadSettings();CHECK(b.CreateTargetResource(t,{}));CHECK(t.w==size.width&&t.h==size.height);
    }
    // A bounded base resolution does not bound larger guest targets or extension multipliers.
    requested={16384,9216};b.LoadSettings();auto large=Make(1280,960,0,0);
    CHECK(b.CreateTargetResource(large,{}));CHECK(large.w==16384&&large.h==9216);
    auto large_depth=Make(1280,960,0,0);large_depth.depth=true;CHECK(b.CreateTargetResource(large_depth,{}));
    CHECK(large_depth.w==large.w&&large_depth.h==large.h);
    requested={2560,1440};b.LoadSettings();g_extension->scale_factor=10;
    CHECK(b.CreateTargetResource(t,{}));CHECK(t.w==16384&&t.h==9216);
    g_extension->scale_factor=1;auto tall=Make(640,8192,0,0);CHECK(b.CreateTargetResource(tall,{}));
    CHECK(tall.w==1707&&tall.h==16384); // common proportional cap, followed by pixel rounding
    for(float invalid:{0.f,-1.f,std::numeric_limits<float>::quiet_NaN(),std::numeric_limits<float>::infinity()}){
        g_extension->scale_factor=invalid;auto before=b.device.allocations.size();CHECK(!b.CreateTargetResource(t,{}));CHECK(b.device.allocations.size()==before);
    }
    g_extension->scale_factor=1;auto bad=Make(0,480,0,0);auto allocated=b.device.allocations.size();
    CHECK(!b.CreateTargetResource(bad,{}));bad.gw=640;bad.gh=0;CHECK(!b.CreateTargetResource(bad,{}));
    b.scale_x_=std::numeric_limits<float>::infinity();CHECK(!b.CreateTargetResource(t,{}));
    b.scale_x_=4;b.scale_=0;CHECK(!b.CreateTargetResource(t,{}));CHECK(b.device.allocations.size()==allocated);b.LoadSettings();
    for(const auto& allocation:b.device.allocations)CHECK(allocation.Width<=16384&&allocation.Height<=16384);
    t=Make(640,480,2560,1440);b.bound_rt_=&t;State s;s.viewport={10,20,100,200,0,1};
    b.SetViewportScissor(s,640);Rect(b.commands.scissors.back(),40,60,440,660);
    CHECK(b.commands.viewports.back().Width==2560&&b.commands.viewports.back().Height==1440);
    s.scissor_count=1;s.scissors={20,30,90,190};b.SetViewportScissor(s,640);Rect(b.commands.scissors.back(),80,90,360,570);
    Rect(ScaledRect(t,-10,20,700,500),0,60,2560,1440);
    b.bound_rt_=nullptr;b.bound_ds_=&depth;b.SetViewportScissor(s,640);Rect(b.commands.scissors.back(),80,90,360,570);
    // Guest and mode2 sample grids stay unchanged as actual pixel dimensions change.
    DrawConstants c{};s.sample_scale_x=s.sample_scale_y=.5f;s.zscale=16777215;
    FillSurfaceConstants(s,{640,480},true,c);CHECK(c.surf[0]==320&&c.surf[1]==240);
    b.FillPointConstants(c);CHECK(c.surf[3]==1&&c.hostscale[0]==8&&c.hostscale[1]==6);
    Near((1/c.surf[0])/c.hostscale[0],1/2560.0f);Near((1/c.surf[1])/c.hostscale[1],1/1440.0f);
    FillSurfaceConstants(s,{640,480},false,c);b.FillPointConstants(c);CHECK(c.hostscale[0]==4&&c.hostscale[1]==3);
    // Actual target binding produces distinct tap counts. Texel offsets remain guest-based.
    b.targets_.emplace(3,Make(320,240,1280,720));s.rt.data=3;b.draw_rt_=nullptr;b.draw_ds_=nullptr;
    TextureDesc td;td.width=640;td.height=480;DrawTextures tx{};
    b.BindTargetTexture(s,0,td,t,true,tx);CHECK(tx.info[0].flags&kTexWide);CHECK(tx.wide[0]==4&&tx.wide_y[0]==3);
    b.FillTexelConstants(0,td,tx,c);CHECK(c.texsize[0][0]==640&&c.texsize[0][1]==480);
    Near(c.texsize[0][2],-.5f/640);Near(c.texsize[0][3],-.5f/480);
    CHECK(c.spread[0][2]==6&&c.spread[0][3]==5);Near(c.spread[0][0],3.0f/(6*640));Near(c.spread[0][1],3.0f/(5*480));
    // Same-density copies preserve each axis and clamp the destination separately.
    b.targets_.clear();b.targets_.emplace(1,Make(640,480,2560,1440));b.targets_.emplace(2,Make(640,480,2560,1440));
    Surface src{},dst{};src.data=1;dst.data=2;
    guest[4]=10;guest[5]=20;guest[6]=110;guest[7]=220;guest[12]=30;guest[13]=40;
    b.Copy(src,dst,1,16,48);CHECK(b.commands.regions.size()==1&&b.blits.empty());auto r=b.commands.regions.back();
    CHECK(r.x==120&&r.y==120&&r.box.left==40&&r.box.top==60&&r.box.right==440&&r.box.bottom==660);
    guest[12]=620;guest[13]=470;b.Copy(src,dst,1,16,48);r=b.commands.regions.back();CHECK(r.box.right==120&&r.box.bottom==90);
    // Same format, different X/Y density must resample. Y-only mismatch is sufficient.
    guest[12]=30;guest[13]=40;b.targets_[2].w=1280;b.targets_[2].h=480;b.Copy(src,dst,1,16,48);
    CHECK(b.blits.size()==1&&b.commands.regions.size()==2);auto d=b.blits.back();
    CHECK(d.viewport.TopLeftX==60&&d.viewport.TopLeftY==40&&d.viewport.Width==200&&d.viewport.Height==200&&d.options.taps==3);
    Near(d.uv[0],10.0f/640);Near(d.uv[1],20.0f/480);Near(d.uv[2],100.0f/640);Near(d.uv[3],200.0f/480);
    b.targets_[2].w=2560;b.Copy(src,dst,1,16,48);CHECK(b.blits.size()==2&&b.blits.back().options.taps==3);
    b.targets_[2].h=1440;b.targets_[2].fmt=DXGI_FORMAT_R16G16B16A16_FLOAT;b.Copy(src,dst,0,0,0);
    CHECK(b.blits.size()==3&&b.blits.back().viewport.Width==2560&&b.blits.back().viewport.Height==1440);
    // The actual HLSL compiler accepts both changed paths; reflection checks exact CPU/HLSL layout.
    Compile(PointHlsl(),"gs_5_0",true);
    PixelKey key;key.tex[0]={kTex2D,1,0,kTexWide};key.ff[0][0]=4;key.ff[0][1]=2;key.ff[0][2]=0;
    auto pixel=PixelHlsl(key);CHECK(pixel.find("int2 n = max((int2)w.zw, 1)")!=std::string::npos);Compile(pixel,"ps_5_0",false);
    std::puts("resolution helpers passed: allocation/extension, live rebuild, guest/sample grids, clips, copies, tap axes, point shader layout");
}
'''


if __name__ == "__main__":
    unittest.main()
