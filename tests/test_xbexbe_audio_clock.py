"""Execute the shared mixer clock and actual XAudio2 worker with controlled devices.

The device fixture measures processing/submission/playback separately; it does
not contact an audio device or run the game. Source sampling is controlled so
this verifies frame accounting, not codec or audible-output correctness.
"""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SDK = ROOT / "third_party/XboxXBERecomp/runtime"


def function(source, start):
    begin = source.index(start)
    return source[begin:source.index("\n}\n", begin) + 3]


class AudioClockTests(unittest.TestCase):
    def test_real_mixer_clock_and_output_worker(self):
        compiler = shutil.which("clang++")
        if not compiler:
            self.skipTest("clang++ required for native SDK check")
        mixer = (SDK / "xdk/dsound.cpp").read_text()
        backend = (SDK / "audio/xaudio2.cpp").read_text()
        # Namespace functions now contain their own column-zero closing braces;
        # retain the complete namespace, not just its first multi-line setter.
        clock = mixer[mixer.index("namespace audio {"):mixer.index("// configs written before")]
        records = mixer[mixer.index("struct Packet {"):mixer.index("struct Done {")]
        render = function(mixer, "void Render(")
        fixture = r'''
#include <algorithm>
#include <array>
#include <atomic>
#include <bit>
#include <chrono>
#include <cmath>
#include <condition_variable>
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <map>
#include <mutex>
#include <optional>
#include <string>
#include <thread>
#include <vector>
#include "audio/audio.h"
#define CHECK(x) do { if (!(x)) { std::fprintf(stderr,"line %d: %s\n",__LINE__,#x); std::exit(90); } } while(0)
''' + clock + records + r'''
static std::recursive_mutex g_lock;
static std::map<uint32_t, Voice> g_voices;
static unsigned completed;
static void Levels(Voice&, float (&g)[2][2]) { g[0][0]=g[1][1]=1; g[0][1]=g[1][0]=0; }
static void SurroundLevels(Voice&, float (&g)[8][8]) { std::fill_n(&g[0][0],64,0.f); }
// Spatial mixing is covered by the actual-mixer fixtures; this clock fixture
// intentionally controls the sample/level boundary and never creates a route.
static void OutputLevels(Voice& v, audio::SoundOutput, float (&g)[8][8]) { CHECK(!v.output); SurroundLevels(v,g); }
static float Sample(Voice&, uint32_t data, uint32_t, int) { return float(data)/100; }
static void Complete(Voice&, const Packet&, uint32_t) { completed++; }
// This fixture never opts into a voice watch. Keep actual diagnostic helpers,
// and fail if ordinary mixer/output work unexpectedly emits a diagnostic.
static void TraceLog(const char*,...) { CHECK(false); }
#define LOGW(...) TraceLog(__VA_ARGS__)
''' + function(mixer, "uint32_t FramesOf(") + function(mixer, "void Deactivate(") + function(mixer, "float Amplitude(") + function(mixer, "void TraceState(") + function(mixer, "void FinishTrace(") + render + r'''
// Native device doubles execute the production output worker, including its thread and stop path.
using HRESULT = int32_t;
using BYTE = uint8_t;
using WORD = uint16_t;
using DWORD = uint32_t;
constexpr HRESULT ok=0, failed=int32_t(0x80004005);
#define FAILED(v) ((v)<0)
#define SUCCEEDED(v) ((v)>=0)
constexpr int COINIT_MULTITHREADED=0, XAUDIO2_DEFAULT_PROCESSOR=0, WAVE_FORMAT_IEEE_FLOAT=3;
constexpr int WAVE_FORMAT_EXTENSIBLE=0xFFFE;
constexpr unsigned XAUDIO2_VOICE_NOSAMPLESPLAYED=1;
struct WAVEFORMATEX { uint16_t wFormatTag,nChannels; uint32_t nSamplesPerSec,nAvgBytesPerSec; uint16_t nBlockAlign,wBitsPerSample,cbSize; };
struct Guid { uint32_t a;uint16_t b,c;uint8_t d[8]; };
struct WAVEFORMATEXTENSIBLE { WAVEFORMATEX Format; union { WORD wValidBitsPerSample; } Samples; DWORD dwChannelMask; Guid SubFormat; };
struct XAUDIO2_VOICE_STATE { void* pCurrentBufferContext=nullptr; uint32_t BuffersQueued=0; uint64_t SamplesPlayed=0; };
struct XAUDIO2_BUFFER { uint32_t AudioBytes=0; const BYTE* pAudioData=nullptr; };
static std::string mode, order;
static std::vector<std::string> info, errors;
static unsigned engine_calls, master_calls, source_calls, start_calls, submit_calls, accepted, sleeps, polls;
static std::vector<unsigned> attempted_channels;
static uint64_t played;
static std::deque<const BYTE*> queued;
static unsigned fail_after;
static unsigned format_channels=2;
static audio::SoundOutput requested_mode=audio::SoundOutput::Surround71;
static void Log(bool error,const char* fmt,...) {
    char text[512]; va_list ap; va_start(ap,fmt); std::vsnprintf(text,sizeof(text),fmt,ap); va_end(ap);
    (error ? errors : info).emplace_back(text);
}
#define LOGE(...) Log(true,__VA_ARGS__)
#define LOGI(...) Log(false,__VA_ARGS__)
namespace logx { bool SessionEnabled(){return false;} }
struct XAUDIO2_PERFORMANCE_DATA { unsigned GlitchesSinceEngineStarted; };
#define STDMETHODCALLTYPE
struct IXAudio2EngineCallback {
    virtual void OnProcessingPassStart()=0;
    virtual void OnProcessingPassEnd()=0;
    virtual void OnCriticalError(HRESULT)=0;
};
static IXAudio2EngineCallback* watch;
static uint32_t counter_start;
static HRESULT CoInitializeEx(void*,int) { order+='I'; return ok; }
static void CoUninitialize() { order+='U'; }
static void Sleep(unsigned ms) {
    CHECK(ms==2); sleeps++;
    if(mode=="stall")std::this_thread::sleep_for(std::chrono::milliseconds(ms));
}
struct IXAudio2SourceVoice {
    HRESULT Start() {
        start_calls++;
        CHECK(audio::OutputChannels()==format_channels);
        CHECK(audio::SurroundAvailable()==(format_channels>2));
        CHECK(audio::GetSoundOutput()==audio::SoundOutput::Surround71);
        CHECK(audio::ActiveSoundOutput()==(format_channels==8?audio::SoundOutput::Surround71:
            format_channels==6?audio::SoundOutput::Surround51:audio::SoundOutput::Stereo));
        return mode=="start" ? failed : ok;
    }
    void GetState(XAUDIO2_VOICE_STATE* st,unsigned flags) {
        CHECK(flags==0 || flags==XAUDIO2_VOICE_NOSAMPLESPLAYED);
        // Backpressure must not render or advance the clock, even if repeatedly polled.
        if (flags && (mode=="stall"||polls++<2)) { CHECK(audio::SampleCounter()==counter_start); st->BuffersQueued=3; return; }
        if (queued.size()>=3 && flags && sleeps>=3) {
            CHECK(*reinterpret_cast<const float*>(queued.front())==0); queued.pop_front(); played+=480;
        }
        st->BuffersQueued=uint32_t(queued.size());
        if (!flags) st->SamplesPlayed=played;
    }
    HRESULT SubmitSourceBuffer(const XAUDIO2_BUFFER* b) {
        submit_calls++; CHECK(b->AudioBytes==480*format_channels*sizeof(float)); CHECK(b->pAudioData);
        // Menu mode changes must not replace the fixed source or its queued
        // buffers. This executes all choices while the real worker is active.
        const audio::SoundOutput choices[]{audio::SoundOutput::Stereo,audio::SoundOutput::Surround51,audio::SoundOutput::Surround71};
        requested_mode=choices[submit_calls%3];audio::SetSoundOutput(requested_mode);
        CHECK(audio::OutputChannels()==format_channels);
        CHECK(std::find(queued.begin(),queued.end(),b->pAudioData)==queued.end());
        auto* samples=reinterpret_cast<const float*>(b->pAudioData);
        for(unsigned i=0;i<480*format_channels;i++) CHECK(samples[i]==0);
        if (accepted==fail_after) return failed;
        if (mode=="lost"&&accepted==1) { CHECK(watch);watch->OnCriticalError(failed); }
        accepted++; queued.push_back(b->pAudioData); return ok;
    }
    void DestroyVoice() {
        // Queued storage must still be alive when the production worker destroys this voice.
        for(auto* b:queued) CHECK(*reinterpret_cast<const float*>(b)==0);
        queued.clear(); order+='S';
    }
};
struct IXAudio2MasteringVoice {
    HRESULT GetChannelMask(DWORD* out) {
        *out=mode=="surround51"||mode=="fallback" ? 0x3F :
             mode=="surround71"||mode=="fallback71to51"||mode=="fallback71to2"||mode=="source71" ? 0x63F :
             mode=="surroundwide" ? 0xFF : mode=="surroundside" ? 0x60F : mode=="quad" ? 0x33 : 3;
        return mode=="maskfailure" ? failed : ok;
    }
    void DestroyVoice() { order+='M'; }
};
static IXAudio2SourceVoice source;
static IXAudio2MasteringVoice master;
struct IXAudio2 {
    HRESULT RegisterForCallbacks(IXAudio2EngineCallback* w) { CHECK(w&&!watch);if(mode=="stall")return failed;watch=w;return ok; }
    void UnregisterForCallbacks(IXAudio2EngineCallback* w) { CHECK(watch==w);watch=nullptr; }
    void GetPerformanceData(XAUDIO2_PERFORMANCE_DATA*) { CHECK(false); }
    HRESULT CreateMasteringVoice(IXAudio2MasteringVoice** out) {
        if(mode=="nullmaster")return ok;
        master_calls++; if(mode=="master")return failed; *out=&master; return ok;
    }
    HRESULT CreateSourceVoice(IXAudio2SourceVoice** out,const WAVEFORMATEX* wf) {
        source_calls++; attempted_channels.push_back(wf->nChannels); CHECK(wf->nSamplesPerSec==48000);
        CHECK(wf->wBitsPerSample==32&&wf->nBlockAlign==wf->nChannels*4&&wf->nAvgBytesPerSec==48000*wf->nBlockAlign);
        if(wf->nChannels==6||wf->nChannels==8) {
            CHECK(wf->wFormatTag==0xFFFE&&wf->cbSize==22);
            auto* ex=reinterpret_cast<const WAVEFORMATEXTENSIBLE*>(wf);
            CHECK(ex->Samples.wValidBitsPerSample==32&&ex->dwChannelMask==(wf->nChannels==8?0x63Fu:0x3Fu));
            CHECK(ex->SubFormat.a==3&&ex->SubFormat.c==0x10&&ex->SubFormat.d[0]==0x80&&ex->SubFormat.d[7]==0x71);
            if(mode=="fallback"||mode=="fallback71to2"||(mode=="fallback71to51"&&wf->nChannels==8))return failed;
        } else CHECK(wf->wFormatTag==3&&wf->nChannels==2);
        format_channels=wf->nChannels;
        if(mode=="source"||mode=="source71")return failed; *out=&source; return ok;
    }
    void Release() { CHECK(!watch);order+='A'; }
};
static IXAudio2 engine;
static HRESULT XAudio2Create(IXAudio2** out,unsigned flags,int processor) {
    CHECK(flags==0&&processor==XAUDIO2_DEFAULT_PROCESSOR); engine_calls++;
    if(mode=="engine")return failed; *out=&engine; return ok;
}
namespace audio {
static void LogOutputDevice(IXAudio2MasteringVoice*) { CHECK(false); }
''' + backend[backend.index("struct DeviceWatch"):backend.index("}  // namespace audio")] + r'''
}
static void MixerCases() {
    CHECK(audio::SampleCounter()==0);
    float guarded[20]; std::fill(std::begin(guarded),std::end(guarded),42);
    Render(guarded+2,8); CHECK(audio::SampleCounter()==8);
    for(unsigned i=2;i<18;i++)CHECK(guarded[i]==0);
    CHECK(guarded[0]==42&&guarded[1]==42&&guarded[18]==42&&guarded[19]==42);
    for(unsigned i=0;i<10000;i++)CHECK(audio::SampleCounter()==8);
    Voice one; one.playing=true; one.data=25; one.play_len=200;
    g_voices[1]=one; g_voices[2]=one;
    Render(guarded+2,8); CHECK(audio::SampleCounter()==16);
    for(unsigned i=2;i<18;i++)CHECK(guarded[i]==0.5f);
    CHECK(g_voices[1].pos==8&&g_voices[2].pos==8);
    g_voices[1].paused=true; g_voices[2].sync=true;
    Render(guarded+2,8); CHECK(audio::SampleCounter()==24);
    for(unsigned i=2;i<18;i++)CHECK(guarded[i]==0);
    CHECK(g_voices[1].pos==8&&g_voices[2].pos==8);
    Render(guarded+2,0); CHECK(audio::SampleCounter()==24);
    g_voices.clear(); Render(guarded+2,8); CHECK(audio::SampleCounter()==32); // no voice-release reset
    // Seed only private test storage near wrap; the production interface has no reset API.
    audio::g_processed_frames.store(0xFFFFFFFCu);
    Render(guarded+2,8); CHECK(audio::SampleCounter()==4);
    CHECK(guarded[0]==42&&guarded[1]==42&&guarded[18]==42&&guarded[19]==42);
    for(unsigned channels:{6u,8u}) {
        audio::SetOutputChannels(channels); CHECK(audio::OutputChannels()==channels);
        std::vector<float> wide(8*channels+4,42);
        const unsigned before=audio::SampleCounter();
        Render(wide.data()+2,8); CHECK(audio::SampleCounter()==before+8);
        CHECK(wide[0]==42&&wide[1]==42&&wide[wide.size()-2]==42&&wide.back()==42);
        for(unsigned i=2;i<wide.size()-2;i++)CHECK(wide[i]==0);
    }
    audio::SetOutputChannels(2);
    CHECK(completed==0);
}
int main(int argc,char** argv) {
    CHECK(argc==2); mode=argv[1];
    if(mode=="mixer") { MixerCases(); std::puts("mixer silence/voices/read stability/bounds/lifetime/wrap passed"); return 0; }
    CHECK(audio::SampleCounter()==0); fail_after=mode=="submit0" ? 0 : 5;
    audio::SetSoundOutput(requested_mode);
    bool report=true;
    auto pump=[&]{counter_start=audio::SampleCounter();std::thread([&]{audio::PumpDevice(Render,report);}).join();};
    pump();
    if(mode=="stall") {
        CHECK(!watch&&order=="ISMAU"&&errors.size()==1&&errors[0].find("stalled")!=std::string::npos);
        CHECK(!submit_calls&&!audio::SampleCounter()&&sleeps>0);return 0;
    }
    if(mode=="lost") {
        CHECK(errors.size()==1&&errors[0].find("device lost")!=std::string::npos);
        CHECK(accepted==2&&queued.empty()&&!watch&&!report&&audio::OutputChannels()==2);
        mode="nullmaster";pump();CHECK(errors.size()==1&&!watch);
        const auto start=std::chrono::steady_clock::now();
        Voice stream;stream.stream=stream.active=stream.ending=true;
        stream.packets.push_back(Packet{25,960,0,0,0});
        g_voices[1]=stream;
        audio::RenderUnheard(Render);
        CHECK(std::chrono::steady_clock::now()-start>=std::chrono::milliseconds(990));
        CHECK(audio::SampleCounter()==2*480+48000&&completed==1&&!g_voices[1].active);
        mode="surround71";requested_mode=audio::SoundOutput::Surround71;audio::SetSoundOutput(requested_mode);
        pump();
        CHECK(engine_calls==3&&accepted==5&&format_channels==8&&queued.empty()&&!watch);
        CHECK(audio::SampleCounter()==counter_start+4*480&&errors.size()==2);
        CHECK(order=="ISMAUIAUISMAU");return 0;
    }
    CHECK(engine_calls==1&&errors.size()==1&&queued.empty());
    if(mode=="submit0"||mode=="submit5"||mode=="surround51"||mode=="surround71"||mode=="surroundside"||mode=="surroundwide"||
       mode=="fallback"||mode=="fallback71to51"||mode=="fallback71to2"||mode=="quad"||mode=="maskfailure") {
        CHECK(submit_calls==fail_after+1&&accepted==fail_after);
        CHECK(audio::SampleCounter()==480*(fail_after+1));
        CHECK(info.size()==std::min(fail_after,3u)); CHECK(sleeps>=2);
        for(const auto& line:info) {
            CHECK(line.find("channels="+std::to_string(format_channels))!=std::string::npos);
            if(mode=="surround71"||mode=="fallback71to51"||mode=="fallback71to2")
                CHECK(line.find("master_mask=0000063F")!=std::string::npos);
        }
        CHECK(order=="ISMAU");
        CHECK(errors[0].find("processed="+std::to_string(480*(fail_after+1)))!=std::string::npos);
        CHECK(errors[0].find("submitted="+std::to_string(480*fail_after))!=std::string::npos);
        CHECK(errors[0].find("played="+std::to_string(played))!=std::string::npos);
        CHECK(played<=480*accepted);
        if(mode=="submit5") CHECK(played>0&&played<480*accepted);
    } else {
        CHECK(audio::SampleCounter()==0&&submit_calls==0&&info.empty()&&sleeps==0);
        CHECK(order==(mode=="engine" ? "IU" : mode=="master"||mode=="nullmaster" ? "IAU" : (mode=="source"||mode=="source71") ? "IMAU" : "ISMAU"));
        CHECK(errors[0].find("processed=0 submitted=0 played=0")!=std::string::npos);
    }
    CHECK(format_channels==(mode=="surround71" ? 8u :
        (mode=="surround51"||mode=="surroundside"||mode=="surroundwide"||mode=="fallback71to51") ? 6u : 2u));
    CHECK(!audio::SurroundAvailable()); // The stopped worker revokes the device capability.
    CHECK(audio::GetSoundOutput()==requested_mode && audio::ActiveSoundOutput()==audio::SoundOutput::Stereo);
    if(mode=="fallback")CHECK((attempted_channels==std::vector<unsigned>{6,2}));
    if(mode=="fallback71to51")CHECK((attempted_channels==std::vector<unsigned>{8,6}));
    if(mode=="fallback71to2"||mode=="source71")CHECK((attempted_channels==std::vector<unsigned>{8,6,2}));
    if(mode=="surround71")CHECK((attempted_channels==std::vector<unsigned>{8}));
    if(mode=="surroundwide")CHECK((attempted_channels==std::vector<unsigned>{6}));
    uint32_t stopped=audio::SampleCounter();
    for(unsigned i=0;i<10000;i++)CHECK(audio::SampleCounter()==stopped);
    CHECK(errors[0].find("retrying")!=std::string::npos&&!report&&!watch);
    std::puts(errors[0].c_str());
}
'''
        with tempfile.TemporaryDirectory(prefix="xbexbe-audio-clock-", dir=ROOT / "build") as temp:
            folder = Path(temp)
            path, exe = folder / "test.cpp", folder / "test.exe"
            path.write_text(fixture)
            command = [compiler, "-std=c++20", "-march=x86-64-v2", "-O1", "-fuse-ld=lld",
                       "-I", str(SDK), str(path), "-o", str(exe)]
            result = subprocess.run(command, capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            for scenario in ["mixer", "engine", "master", "nullmaster", "source", "start", "submit0", "submit5", "lost", "stall",
                             "surround51", "surround71", "surroundside", "surroundwide", "fallback",
                             "fallback71to51", "fallback71to2", "source71", "quad", "maskfailure"]:
                with self.subTest(scenario=scenario):
                    result = subprocess.run([str(exe), scenario], capture_output=True, text=True, timeout=10)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            # Previous behavior: mixer work never publishes a hardware sample counter.
            update = "    audio::g_processed_frames.fetch_add(frames, std::memory_order_relaxed);"
            self.assertEqual(fixture.count(update), 1)
            path.write_text(fixture.replace(update, ""))
            result = subprocess.run(command, capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            result = subprocess.run([str(exe), "mixer"], capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 90, result.stdout + result.stderr)
            self.assertIn("audio::SampleCounter()==8", result.stderr)


if __name__ == "__main__":
    unittest.main()
