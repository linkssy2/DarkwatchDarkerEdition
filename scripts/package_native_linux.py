"""Stage the native Linux packages from a trusted local Release build."""
import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "launcher"))
from native_linux import payload


PROGRAMS = ("Darkwatch.sh", "AppRun")
GAME = ("darkwatch_xbe", "darkwatch_hd_ui_builder", "darkwatch_launcher")
AUDIO = {"libFAudio.so.0": "libfaudio0", "libstb.so.0": "libstb0", "libSDL2-2.0.so.0": "libsdl2-2.0-0"}
VERSION = "0.9.4"
ARCHIVE = f"Darkwatch-Darker-Edition-{VERSION}-Linux-x64.tar.gz"
IMAGE = "Darkwatch-Linux-x64.AppImage"
# AppImage/type2-runtime, continuous build fedfad51acc2860b2916a1eef32ba4a500ff31ef.
RUNTIME_SHA = "617aa77314d57c8b8e4fae9c3f0b35af7b30d5529cb69e98f64f92510ed98a46"
LICENSE_SHA = "aa154fc9070614bbe7921f89db11efd1dba7a1f3a41685958110e2230f9c0ca1"
DESKTOP = """[Desktop Entry]
Type=Application
Name=Darkwatch Darker Edition
Icon=darkwatch
Exec=Darkwatch.sh
Categories=Game;ActionGame;
Terminal=false
"""
PORTUGUESE = """Darkwatch Portuguese (Brazil) fan translation
Original PS2 translation by HNNEWGAMES, version 1.1.
https://hnnewgamesofficial.blogspot.com/2018/02/darkwatch-portugues-ps2.html
https://joao13traducoes.com/2018/02/ps2-darkwatch-hnnewgames/

Darkwatch: Darker Edition adapted the text, filled missing dialogue,
corrected inconsistent terms and translated the PC menus.
This optional translation includes text only.
"""
README = f"""Darkwatch Darker Edition | Native Linux {VERSION}

Online multiplayer is early and experimental. Player Two hits, enemy deaths,
ragdolls, events and cutscenes can fall out of sync. Back up your saves.
Authenticated Xbox Live, invitations and internet play remain unverified.

Open the AppImage or extract the entire archive into a new directory and open
Darkwatch.sh. Select an Xbox disc or extracted folder and choose Prepare.
RecompLauncher handles its own setup. For a terminal install use one of these
commands from the extracted folder with your supported original Xbox files.

    ./Darkwatch.sh --prepare --game "/path/to/Darkwatch.iso"
    ./Darkwatch.sh --prepare --game "/path/to/extracted/folder"

For a previous standalone Proton installation, close the old game and choose
Import previous install before preparing the native game. You can also run

    ./Darkwatch.sh --prepare --migrate-from "/path/to/old/Darkwatch"

If the old installation played directly from an ISO, also supply --game PATH.
This copies saves, settings and the character choice into an empty native data
folder and leaves the original installation intact. RecompLauncher keeps its
own data in place. Use its normal Update action for a managed install.

The --game path also accepts an XISO.
Add --enhanced to the first preparation for expanded characters. For optional
HD gameplay textures, add --install-hd-textures "/path/to/textures.zip" (or
point at the first .zip.001 part). Setup stores data in
$XDG_DATA_HOME/darkwatch-darker-edition (default ~/.local/share/darkwatch-darker-edition)
or in RecompLauncher's data folder.

Steam Deck and removable storage

Choose Install location in the standalone launcher, then Browse to the card.
Check the full path shown. For a fresh game, choose Use for new install and
prepare normally. From the Play screen, Copy game and saves copies your data
to an empty folder and keeps the original as a backup. If you already moved
the whole folder, choose Use existing game. An intact copy needs no ISO.
The launcher remembers the folder after a successful setup or verification.
Check your saves in the game before removing the old copy. If the card is
missing, reconnect it and choose Use existing game. No symlink is needed.
Leave the card mounted while playing. Moving the AppImage alone does not move
the data. For a managed install, use RecompLauncher's library location.

After preparation, start normally or skip the startup movies.

    ./Darkwatch.sh --play
    ./Darkwatch.sh --play --skip-intro

Close the game before changing languages. Brazilian Portuguese text is included.
For Russian, select Download and install in the standalone launcher or choose
Install from file to use the official Russian ZIP or its extracted language_text.bin
offline. You can also drop either file on the Play screen. The launcher
verifies the file before selecting Russian.

    ./Darkwatch.sh --install-russian
    ./Darkwatch.sh --install-russian "/path/to/Russian-Translation.zip"
    ./Darkwatch.sh --install-russian "/path/to/language_text.bin"
    ./Darkwatch.sh --install-portuguese

To import a language from your own supported European PS2 disc image, choose
one code from es (Spanish), fr (French), it (Italian) or de (German).

    ./Darkwatch.sh --install-disc-language es "/path/to/PAL.iso"

To switch languages, use en for English or an installed code from ru, pt-BR,
es, fr, it and de.

    ./Darkwatch.sh --set-language en

Requires an x86-64 Linux desktop with Vulkan, Python 3.9+, libcurl.so.4,
libcrypto.so.3, libpng16.so.16, zlib and the Ubuntu 22.04 C/C++ runtime or
compatible versions.

For standalone updates, choose Check for updates or run
./Darkwatch-Linux-x64.AppImage --check-updates. If a newer version is
available, open the release on GitHub or GitLab and download Darkwatch-Linux-x64.AppImage.
Check it against SHA256SUMS.txt, close the game, replace the old AppImage
and make the new file executable. Your saves and settings stay in the
separate data folder. RecompLauncher manages its own updates.

Built with XboxXBERecomp by TGP482 and the Linux Vulkan backend from
https://github.com/digitalpigskin/XboxXBERecomp
See licenses/ for engine, interface, art and dependency notices.
The bundled FAudio library uses a package-relative search path.
"""


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def json_notice():
    path = ROOT / "xbexbe/src/common/online_guide/xbe_online_json.h"
    notice, separator, _ = path.read_text(encoding="utf-8").partition("*/")
    if not notice.startswith("/*") or not separator or "Niels Lohmann" not in notice or "MIT License" not in notice:
        raise ValueError("Review the JSON library license before packaging")
    return notice[2:].strip("\n") + "\n"


def sources(build):
    cache = dict(re.findall(r"^([A-Z_]+):\w+=(.+)$", (build / "CMakeCache.txt").read_text(), re.M))
    if cache["CMAKE_BUILD_TYPE"] != "Release" or Path(cache["CMAKE_HOME_DIRECTORY"]).resolve() != ROOT / "xbexbe/linux":
        raise ValueError("Expected this project's native Linux Release build")
    deps, sdk = Path(cache["DW_DEPS"]), Path(cache["DEP_SOURCES"])
    guide = ROOT / "xbexbe/src/common/online_guide/rexliveless"
    notices = {
        "XboxXBERecomp.txt": ROOT / "third_party/XboxXBERecomp/LICENSE",
        "XboxXBERecompLinux.txt": ROOT / "third_party/XboxXBERecompLinux/LICENSE",
        "KawaiiPhysics.txt": ROOT / "licenses/KawaiiPhysics.txt",
        "RexLiveless-Guide.md": guide / "README.md",
        "Selawik-OFL.txt": guide / "OFL.txt",
        "ARTWORK-SOURCES.md": ROOT / "launcher/assets/SOURCES.md",
        "SDL3.txt": sdk / "sdl3-src/LICENSE.txt",
        "HIDAPI-license.txt": sdk / "sdl3-src/src/hidapi/LICENSE.txt",
        "HIDAPI-BSD.txt": sdk / "sdl3-src/src/hidapi/LICENSE-bsd.txt",
        "tomlplusplus.txt": sdk / "tomlplusplus-src/LICENSE",
        "ImGui.txt": deps / "imgui/LICENSE.txt",
        "glslang.txt": deps / "glslang/LICENSE.txt",
        "stb.txt": deps / "stb/LICENSE",
    }
    files = payload.sources()
    files["support/cover.png"] = ROOT / "launcher/assets/cover-darker-edition.png"
    files["AppRun"] = files["Darkwatch.sh"]
    for name in GAME:
        files["game/" + name] = build / name
    for name, package in AUDIO.items():
        library = Path("/usr/lib/x86_64-linux-gnu") / name
        notice = Path("/usr/share/doc") / package / "copyright"
        # The local SDL2 build loads desktop drivers on demand.
        if name == "libSDL2-2.0.so.0" and (Path("/usr/local/lib") / name).exists():
            library = Path("/usr/local/lib") / name
            notice = Path("/usr/local/share/licenses/SDL2/LICENSE.txt")
        files["game/" + name] = library.resolve(strict=True)
        notices[package + ".txt"] = notice
    files.update({"licenses/" + name: path for name, path in notices.items()})
    return files


def validate_file(name, data, disc_hashes):
    path = PurePosixPath(name)
    if (not path.name or path.is_absolute() or path.as_posix() != name or ".." in path.parts
            or "\\" in name or ":" in name or not name.isprintable()):
        raise ValueError(f"Unsafe package path {name!r}")
    if (data.startswith((b"MZ", b"XBEH")) or hashlib.sha256(data).hexdigest() in disc_hashes
            or path.suffix.lower() in {".exe", ".dll", ".pdb", ".pck", ".xbe", ".iso", ".xiso", ".pack", ".sav"}):
        raise ValueError(f"Unexpected game or Windows file {name}")
    if name.startswith("game/"):
        if (path.parent != PurePosixPath("game") or path.name not in (*GAME, *AUDIO)
                or len(data) < 64 or data[:6] != b"\x7fELF\x02\x01"
                or data[16:18] not in (b"\x02\x00", b"\x03\x00") or data[18:20] != b"\x3e\x00"):
            raise ValueError(f"Expected x86-64 Linux ELF {name}")
    elif data.startswith(b"\x7fELF"):
        raise ValueError(f"Unexpected executable {name}")
    if name == "support/portuguese-text.zip":
        language = json.loads((ROOT / "launcher/portuguese-catalog.json").read_text())
        expected = language["files"]["language_text.bin"]
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if (archive.namelist() != ["language_text.bin"]
                    or archive.getinfo("language_text.bin").file_size != expected["size"]
                    or hashlib.sha256(archive.read("language_text.bin")).hexdigest() != expected["sha256"]):
                raise ValueError("Portuguese translation differs from the approved text")
    elif path.suffix.lower() == ".zip" or data.startswith(b"PK\x03\x04"):
        raise ValueError(f"Unexpected ZIP payload {name}")


def check_runtime(folder):
    manifest = json.loads((folder / "recomplauncher.json").read_text())
    for key in ("prepare", "start"):
        if manifest[key]["program"] != [IMAGE, "Darkwatch.sh"]:
            raise ValueError(f"Invalid {key} entry points")
    env = {"PATH": "/usr/bin:/bin", "LC_ALL": "C", "HOME": str(folder)}
    for exe in GAME:
        linked = subprocess.check_output(["ldd", folder / "game" / exe], env=env, text=True)
        if re.search(r"not found|^\s*(?:lib)?(?:wine|proton)|\.dll\b", linked, re.I | re.M):
            raise ValueError(f"Unresolved or non-native dependency in {exe}\n{linked}")
        if exe == "darkwatch_xbe":
            for library in AUDIO:
                if f"{library} => {folder}/game/{library} (" not in linked:
                    raise ValueError(f"Game did not resolve its local {library}\n{linked}")
    for exe in PROGRAMS:
        result = subprocess.check_output([folder / exe, "--help"], env=env, cwd="/", text=True, timeout=20)
        if not all(option in result for option in ("--prepare", "--play", "--check-updates", "--migrate-from", "--install-russian",
                "--install-portuguese", "--install-disc-language", "--set-language", "--install-hd-textures")):
            raise ValueError(f"Invalid setup entry point {exe}")


def make_image(folder, image, runtime, expected):
    squash = folder.parent.parent / "payload.squashfs"
    subprocess.run(["mksquashfs", folder, squash, "-noappend", "-all-root", "-no-xattrs",
                    "-all-time", "0", "-mkfs-time", "0", "-processors", "3", "-no-progress",
                    "-comp", "zstd", "-Xcompression-level", "8"], check=True)
    with image.open("xb") as out, squash.open("rb") as payload_file:
        out.write(runtime)
        shutil.copyfileobj(payload_file, out)
    image.chmod(0o755)
    # Exercise the real type-2 runtime, then the unpacked RecompLauncher entry point.
    with tempfile.TemporaryDirectory(dir=image.parent, prefix="appimage-check-") as test:
        offset = subprocess.check_output([image, "--appimage-offset"], cwd=test, timeout=15)
        if int(offset) != len(runtime):
            raise ValueError("Invalid AppImage filesystem offset")
        subprocess.run([image, "--appimage-extract"], cwd=test, stdout=subprocess.DEVNULL,
                       check=True, timeout=120)
        root = Path(test) / "squashfs-root"
        actual = {p.relative_to(root).as_posix(): sha(p) for p in root.rglob("*") if p.is_file()}
        if actual != expected:
            raise ValueError("AppImage payload does not match the verified native package")
        check_runtime(root)


def pack(build, output, appimage_deps=None):
    if output.exists() or output.is_symlink():
        raise ValueError("Choose a new output directory")
    output.parent.mkdir(parents=True, exist_ok=True)
    originals = json.loads((ROOT / "launcher/supported-disc.json").read_text())["files"]
    forbidden = {row["sha256"] for row in originals}
    with tempfile.TemporaryDirectory(dir=output.parent, prefix="native-stage-") as stage:
        release = Path(stage) / "private"
        folder = release / "Native Linux"
        folder.mkdir(parents=True)
        files = sources(build)
        if appimage_deps:
            runtime = (appimage_deps / "runtime-x86_64").read_bytes()
            notice = appimage_deps / "appimage-license.txt"
            if hashlib.sha256(runtime).hexdigest() != RUNTIME_SHA or sha(notice) != LICENSE_SHA:
                raise ValueError("Unrecognized AppImage runtime or license")
            files["licenses/AppImage.txt"] = notice
            files[".DirIcon"] = files["darkwatch.png"] = ROOT / "launcher/assets/insignia.png"
        if len(set(name.casefold() for name in files)) != len(files):
            raise ValueError("Case-colliding package paths")
        for name, source in files.items():
            if source.is_symlink() or not source.is_file():
                raise ValueError(f"Invalid package source {source}")
            data = source.read_bytes()
            validate_file(name, data, forbidden)
            dest = folder / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data.replace(b"\r\n", b"\n") if name in PROGRAMS else data)
            dest.chmod(0o755 if name in PROGRAMS or name.startswith("game/") else 0o644)
        subprocess.run(["patchelf", "--set-rpath", "$ORIGIN", folder / "game/libFAudio.so.0"], check=True)
        generated = {"README.txt": README, "licenses/nlohmann-json.txt": json_notice(),
                     "licenses/PORTUGUESE-TRANSLATION.txt": PORTUGUESE}
        if appimage_deps:
            generated["darkwatch.desktop"] = DESKTOP
        for name, content in generated.items():
            with (folder / name).open("x", encoding="utf-8") as stream:
                stream.write(content)
            (folder / name).chmod(0o644)
        expected = {name: sha(folder / name) for name in [*files, *generated]}
        archive = release / ARCHIVE
        with archive.open("wb") as raw, gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as gz:
            with tarfile.open(mode="w", fileobj=gz, format=tarfile.USTAR_FORMAT) as tar:
                for name in sorted(expected):
                    item = tar.gettarinfo(str(folder / name), name)
                    item.mtime = item.uid = item.gid = 0
                    item.uname = item.gname = ""
                    with (folder / name).open("rb") as src:
                        tar.addfile(item, src)
        # Re-open the archive and test the exact unpacked payload from a different cwd.
        unpack = Path(stage) / "Extracted package"
        with tarfile.open(archive, "r:gz") as tar:
            for item in tar:
                if not item.isfile() or item.name not in expected:
                    raise ValueError(f"Unexpected archive entry {item.name}")
                dest = unpack / item.name
                dest.parent.mkdir(parents=True, exist_ok=True)
                with dest.open("xb") as stream:
                    shutil.copyfileobj(tar.extractfile(item), stream)
                dest.chmod(item.mode)
        if any(sha(unpack / name) != digest for name, digest in expected.items()):
            raise ValueError("Extracted archive differs from the staged files")
        check_runtime(unpack)
        receipt = {"archive": ARCHIVE, "sha256": sha(archive), "files": expected}
        if appimage_deps:
            make_image(folder, release / IMAGE, runtime, expected)
            receipt["appimage"] = {"name": IMAGE, "sha256": sha(release / IMAGE), "runtime": RUNTIME_SHA}
        (release / "audit.json").write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
        release.rename(output)
    print(f"Native Linux archive verified with {len(expected)} entries at {output / ARCHIVE}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", type=Path, default=Path.home() / "darkwatch-native/build")
    parser.add_argument("--destination", required=True, type=Path)
    parser.add_argument("--appimage-deps", type=Path, help="Directory with the pinned runtime and license")
    args = parser.parse_args()
    pack(args.build.resolve(), args.destination.absolute(), args.appimage_deps)
