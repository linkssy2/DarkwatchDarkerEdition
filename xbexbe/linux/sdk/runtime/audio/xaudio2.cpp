// Linux mixer output through FAudio, following the pinned XAudio2 worker.
#include <FAudio.h>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <thread>
#include <vector>

#include "audio/audio.h"
#include "core/log.h"

namespace audio {

// Only the mixer thread may tear down and rebuild a failed voice chain.
struct DeviceWatch : FAudioEngineCallback {
    std::atomic<bool> lost{false};
    DeviceWatch() {
        OnCriticalError = [](FAudioEngineCallback* callback, uint32_t) {
            static_cast<DeviceWatch*>(callback)->lost = true;
        };
        OnProcessingPassStart = OnProcessingPassEnd = [](FAudioEngineCallback*) {};
    }
};

static constexpr uint32_t kFrames = kRate / 100;

static void PumpDevice(const std::function<void(float*, uint32_t)>& render, bool& report) {
    DeviceWatch watch;
    bool registered = false;
    FAudio* xa = nullptr;
    FAudioMasteringVoice* master = nullptr;
    FAudioSourceVoice* voice = nullptr;
    auto stop = [&] {
        SetOutputChannels(2);
        if (voice) FAudioVoice_DestroyVoice(voice);  // release queued references before their storage
        if (master) FAudioVoice_DestroyVoice(master);
        if (registered) FAudio_UnregisterForCallbacks(xa, &watch);
        if (xa) FAudio_Release(xa);
        report = false;
    };
    uint32_t hr = FAudioCreate(&xa, 0, FAUDIO_DEFAULT_PROCESSOR);
    if (!hr && xa) {
        registered = !FAudio_RegisterForCallbacks(xa, &watch);
        hr = FAudio_CreateMasteringVoice(xa, &master, FAUDIO_DEFAULT_CHANNELS,
                                        FAUDIO_DEFAULT_SAMPLERATE, 0, 0, nullptr);
    }
    if (hr || !master || watch.lost) {
        if (report) LOGE("audio: FAudio unavailable %08X; processed=%u submitted=0 played=0, retrying", hr, SampleCounter());
        stop();
        return;
    }
    uint32_t mask = 0;
    const bool surround = !FAudioMasteringVoice_GetChannelMask(master, &mask) && (mask & 0xF) == 0xF &&
                          ((mask & 0x30) == 0x30 || (mask & 0x600) == 0x600);
    // Keep side and back speakers distinct on a full 7.1 surround layout.
    // Legacy 7.1 wide (0xFF) has extra front speakers instead and stays 5.1.
    uint32_t channels = surround ? ((mask & 0x63F) == 0x63F ? 8 : 6) : 2;
    const bool diagnostics = logx::SessionEnabled();
    if (diagnostics) {
        FAudioVoiceDetails details{};
        FAudioVoice_GetVoiceDetails(master, &details);
        LOGI("audio: FAudio mastering channels=%u rate=%u mixer_rate=%u", details.InputChannels, details.InputSampleRate, kRate);
    }
    auto create = [&] {
        FAudioWaveFormatExtensible wf{};
        wf.Format.wFormatTag = channels > 2 ? FAUDIO_FORMAT_EXTENSIBLE : FAUDIO_FORMAT_IEEE_FLOAT;
        wf.Format.nChannels = uint16_t(channels);
        wf.Format.nSamplesPerSec = kRate;
        wf.Format.wBitsPerSample = 32;
        wf.Format.nBlockAlign = uint16_t(channels * sizeof(float));
        wf.Format.nAvgBytesPerSec = kRate * wf.Format.nBlockAlign;
        if (channels > 2) {
            wf.Format.cbSize = 22;
            wf.Samples.wValidBitsPerSample = 32;
            // FL, FR, centre, LFE, back left/right, then (7.1) side left/right.
            wf.dwChannelMask = channels == 8 ? 0x63F : 0x3F;
            wf.SubFormat = DATAFORMAT_SUBTYPE_IEEE_FLOAT;
        }
        return FAudio_CreateSourceVoice(xa, &voice, &wf.Format, 0, FAUDIO_DEFAULT_FREQ_RATIO,
                                        nullptr, nullptr, nullptr);
    };
    hr = create();
    while (hr && channels > 2) {
        channels = channels == 8 ? 6 : 2;
        hr = create();
    }
    if (hr || !voice || watch.lost) {
        if (report) LOGE("audio: Source voice unavailable %08X; processed=%u submitted=0 played=0, retrying", unsigned(hr), SampleCounter());
        stop();
        return;
    }
    // Keep the frame width fixed while Stereo/5.1/7.1 changes the mixer routing live.
    SetOutputChannels(channels);
    hr = FAudioSourceVoice_Start(voice, 0, FAUDIO_COMMIT_NOW);
    if (hr) {
        if (report) LOGE("audio: Start failed %08X; processed=%u submitted=0 played=0, retrying", unsigned(hr), SampleCounter());
        stop();
        return;
    }
    constexpr uint32_t kSlots = 4;
    std::vector<float> bufs(kSlots * kFrames * channels);
    uint64_t submitted = 0;
    using Clock = std::chrono::steady_clock;
    auto last_render = Clock::time_point{}, report_at = Clock::now();
    double max_gap_ms = 0, max_render_ms = 0;
    float peak = 0;
    uint64_t clipped = 0, empty_queues = 0;
    uint32_t min_queue = kSlots;
    auto last_submit = Clock::now();
    for (uint32_t n = 0;;) {
        if (watch.lost || Clock::now() - last_submit >= std::chrono::seconds(1)) {
            if (report) LOGE("audio: output device lost or stalled; processed=%u, retrying", SampleCounter());
            stop();
            return;
        }
        FAudioVoiceState st{};
        FAudioSourceVoice_GetState(voice, &st, FAUDIO_VOICE_NOSAMPLESPLAYED);
        if (st.BuffersQueued >= 3) {
            std::this_thread::sleep_for(std::chrono::milliseconds(2));
            continue;
        }
        float* b = &bufs[(n % kSlots) * kFrames * channels];
        auto begin = diagnostics ? Clock::now() : Clock::time_point{};
        if (diagnostics) {
            if (last_render != Clock::time_point{}) max_gap_ms = std::max(max_gap_ms, std::chrono::duration<double, std::milli>(begin - last_render).count());
            last_render = begin;
            min_queue = std::min(min_queue, st.BuffersQueued);
            if (n > 3 && !st.BuffersQueued) ++empty_queues;
        }
        render(b, kFrames);
        if (diagnostics) {
            max_render_ms = std::max(max_render_ms, std::chrono::duration<double, std::milli>(Clock::now() - begin).count());
            for (uint32_t i = 0; i < kFrames * channels; ++i) {
                peak = std::max(peak, std::abs(b[i]));
                if (std::abs(b[i]) >= 1.f) ++clipped;
            }
        }
        FAudioBuffer xb{};
        xb.AudioBytes = kFrames * channels * sizeof(float);
        xb.pAudioData = reinterpret_cast<const uint8_t*>(b);
        hr = FAudioSourceVoice_SubmitSourceBuffer(voice, &xb, nullptr);
        if (hr) {
            FAudioSourceVoice_GetState(voice, &st, 0);
            if (report) LOGE("audio: Submit failed %08X; processed=%u submitted=%llu played=%llu, retrying",
                 unsigned(hr), SampleCounter(), (unsigned long long)submitted, (unsigned long long)st.SamplesPlayed);
            stop();
            return;
        }
        submitted += kFrames;
        last_submit = Clock::now();
        report = true;
        if (diagnostics && Clock::now() - report_at >= std::chrono::seconds(1)) {
            FAudioPerformanceData perf{};
            FAudio_GetPerformanceData(xa, &perf);
            FAudioSourceVoice_GetState(voice, &st, 0);
            LOGI("audio session: processed=%u submitted=%llu played=%llu queued=%u min_queue=%u empty_queues=%llu glitches=%u max_gap_ms=%.3f max_render_ms=%.3f peak=%.6f samples_at_limit=%llu channels=%u mask=%08X requested=%u active=%u",
                 SampleCounter(), (unsigned long long)submitted, (unsigned long long)st.SamplesPlayed, st.BuffersQueued, min_queue,
                 (unsigned long long)empty_queues, perf.GlitchesSinceEngineStarted, max_gap_ms, max_render_ms, peak,
                 (unsigned long long)clipped, channels, unsigned(mask), unsigned(GetSoundOutput()), unsigned(ActiveSoundOutput()));
            report_at = Clock::now();max_gap_ms = max_render_ms = 0;peak = 0;clipped = 0;min_queue = kSlots;
        }
#ifndef XBE_RELEASE
        if (n < 3) {
            FAudioSourceVoice_GetState(voice, &st, 0);
            LOGI("audio: processed=%u submitted=%llu played=%llu queued=%u channels=%u master_mask=%08X (processed counter wraps at 32 bits)",
                 SampleCounter(), (unsigned long long)submitted, (unsigned long long)st.SamplesPlayed, st.BuffersQueued,
                 channels, unsigned(mask));
        }
#endif
        n++;  // only a submitted buffer takes a slot, FAudio still reads the queued ones
    }
}

static void RenderUnheard(const std::function<void(float*, uint32_t)>& render) {
    // Keep guest APU time, packet completions and envelopes advancing without
    // a device. PumpDevice has released the queue and restored stereo width.
    float scratch[2 * kFrames];
    auto next = std::chrono::steady_clock::now();
    for (uint32_t frames = 0; frames < kRate; frames += kFrames) {
        render(scratch, kFrames);
        next += std::chrono::milliseconds(10);
        std::this_thread::sleep_until(next);
    }
}

void StartOutput(std::function<void(float*, uint32_t)> render) {
    std::thread([render] {
        bool report = true;
        for (;;) {
            PumpDevice(render, report);
            RenderUnheard(render);
        }
    }).detach();
}

}  // namespace audio
