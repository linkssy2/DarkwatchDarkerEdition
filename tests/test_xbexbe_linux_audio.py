"""Run the Linux output worker into SDL's disk driver and exercise device failure."""
from pathlib import Path
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SDK = ROOT / "third_party/XboxXBERecomp/runtime"


@unittest.skipUnless(sys.platform == "linux", "native Linux FAudio check")
class LinuxAudioTests(unittest.TestCase):
    def test_output_and_missing_device(self):
        compiler = os.environ.get("CXX") or shutil.which("clang++") or shutil.which("g++")
        if not compiler or not shutil.which("pkg-config") or subprocess.run(
                ["pkg-config", "--exists", "FAudio"]).returncode:
            self.skipTest("C++20 compiler and FAudio development package required")
        mixer = (SDK / "xdk/dsound.cpp").read_text()
        clock = mixer[mixer.index("namespace audio {"):mixer.index("// configs written before")]
        fixture = r'''
#include "audio/audio.h"
#include "core/log.h"
#include <chrono>
#include <cstdio>
#include <thread>
''' + clock + r'''
void logx::Write(Level, const char* fmt, ...) {
    va_list ap;
    va_start(ap,fmt);
    std::vfprintf(stderr,fmt,ap);
    std::fputc('\n',stderr);
    va_end(ap);
}
int main() {
    audio::StartOutput([](float* out, uint32_t frames) {
        if (frames != 480 || audio::OutputChannels() != 2) std::_Exit(2);
        for (unsigned i=0; i<frames; ++i) {
            *out++ = .25f;
            *out++ = -.5f;
        }
        audio::g_processed_frames += frames;
    });
    while (audio::SampleCounter() < 60000)
        std::this_thread::sleep_for(std::chrono::milliseconds(10));
    std::_Exit(0); // The production output thread runs for the life of the process.
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            src, exe, raw = path / "clock.cpp", path / "audio", path / "output.raw"
            src.write_text(fixture)
            flags = subprocess.check_output(["pkg-config", "--cflags", "--libs", "FAudio"], text=True)
            subprocess.run([compiler, "-std=c++20", "-pthread", "-DXBE_RELEASE", "-I", SDK, src,
                            ROOT / "xbexbe/linux/sdk/runtime/audio/xaudio2.cpp", "-o", exe,
                            *flags.split()], check=True)
            for driver in ["disk", "no-such-device"]:
                env = dict(os.environ, XBE_SESSION_LOG="1", SDL_AUDIODRIVER=driver,
                           SDL_DISKAUDIOFILE=str(raw), SDL_DISKAUDIODELAY="10")
                result = subprocess.run([exe], env=env, cwd=path, stderr=subprocess.PIPE,
                                        text=True, timeout=6)
                self.assertEqual(result.returncode, 0, result.stderr)
                if driver == "disk":
                    match = re.search(r"processed=(\d+) submitted=(\d+) played=(\d+) queued=(\d+)",
                                      result.stderr)
                    self.assertIsNotNone(match, result.stderr)
                    processed, submitted, played, queued = map(int, match.groups())
                    self.assertEqual(processed, submitted)
                    self.assertTrue(0 < played <= submitted and queued <= 3, result.stderr)
                    self.assertIn(struct.pack("<ff", .25, -.5) * 480, raw.read_bytes())
                else:
                    self.assertIn("unavailable", result.stderr)
                    self.assertNotIn("audio session:", result.stderr)
