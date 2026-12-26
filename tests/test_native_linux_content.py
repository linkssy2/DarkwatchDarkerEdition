"""Exercise Linux archive admission and shader setup hooks without booting the game."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(sys.platform == "linux" and shutil.which("g++"), "Native Linux C++ toolchain")
class NativeContentTests(unittest.TestCase):
    def test_archive_hashes_locks_and_shader_hooks(self):
        with tempfile.TemporaryDirectory(prefix="native-content-") as directory:
            work = Path(directory)
            archive = work / "packfile.pck"
            payload = b"validated fixture" * 9001
            archive.write_bytes(payload)
            fixture = work / "check.cpp"
            fixture.write_text(r'''
#include "common/character_content.cpp"
#include "common/shader_preparation.h"
#include <cassert>
bool first_person_only = false;
void darkwatch::view::SetFirstPersonOnly(bool enabled) { first_person_only = enabled; }
std::string kernel::ResolvePath(const std::string& path, uint32_t root) {
    assert(!root);
    return path.substr(3);
}
int main(int argc, char** argv) {
    X86Context ctx{};
    DarkwatchPrepareShaders(ctx, nullptr);
    darkwatch::LoadingFrame();
    assert(darkwatch::PrepareShaders() < 0);
    if (argc == 2) {
        bool original = std::string_view(argv[1]) == "original";
        DarkwatchCharacterInitialize(ctx, nullptr);
        assert(DarkwatchOriginalContentReady() == original);
        assert(DarkwatchCharacterContentReady() != original);
        assert(first_person_only == original);
        return 0;
    }
    ArchivePin pin{kCharacterArchives[0].guest_path, ''' + str(len(payload)) + ', "' +
                               hashlib.sha256(payload).hexdigest() + r'''"};
    const int other = open("packfile.pck", O_RDONLY);
    assert(other != -1);
    {
        CharacterArchiveSet verified({pin, pin, pin});
        assert(verified.ready);
        assert(flock(other, LOCK_EX | LOCK_NB) != 0);
    }
    assert(flock(other, LOCK_EX | LOCK_NB) == 0);
    assert(OpenCharacterArchive(pin) == kInvalidArchive);
    close(other);
    auto bad = pin;
    bad.sha256 = kCharacterArchives[0].sha256;
    CharacterArchiveSet denied({pin, bad, pin});
    assert(!denied.ready);
    for (auto fd : denied.handles) assert(fd == kInvalidArchive);
    pin.size--;
    assert(OpenCharacterArchive(pin) == kInvalidArchive);
}
''')
            executable = work / "check"
            subprocess.run(["g++", "-std=c++20", "-march=x86-64-v2", "-DDARKWATCH_NATIVE_LINUX",
                            "-DXBE_RELEASE", "-Ixbexbe/src", "-Ithird_party/XboxXBERecomp/runtime",
                            fixture, "xbexbe/src/common/shader_preparation.cpp", "-lcrypto", "-o", executable],
                           cwd=ROOT, check=True, timeout=90)
            subprocess.run([executable], cwd=work, check=True, timeout=15)
            for profile in ("original", "enhanced"):
                assets = os.environ.get(f"DARKWATCH_NATIVE_TEST_{profile.upper()}")
                if assets:
                    with self.subTest(profile=profile):
                        subprocess.run([executable, profile], cwd=assets, check=True, timeout=120)


if __name__ == "__main__":
    unittest.main()
