"""Verify the shared translation, then build and test the native Linux runtime."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile

from build_manifest import ROOT, checked_file, git_bytes, read_json

HOME = Path.home() / "darkwatch-native"
SDK_DEPS = ROOT / "build/xbexbe/_deps"
SDK = ROOT / "third_party/XboxXBERecomp"
STB_FILES = ("stb_image.h", "stb_image_write.h", "LICENSE")


def digest(path):
    return hashlib.sha256(checked_file(path).read_bytes()).hexdigest()


def native_inputs(root):
    """Additional platform inputs outside the shared Windows host manifest."""
    names = ["scripts/build_native_linux.py", "scripts/build_manifest.py",
             "patches/xbexbe-linux.patch", "tests/linux_host.cmake", "tests/linux_host.cpp",
             "tests/linux_xnet.cpp", "tests/linux_guide.cpp", "tests/online_des_exports_fixture.cpp"]
    names += [path.relative_to(root).as_posix() for path in (root / "xbexbe/linux").rglob("*")
              if path.name == "CMakeLists.txt" or path.suffix in {".cpp", ".h", ".inc", ".hpp", ".inl"}]
    return {name: digest(root / name) for name in sorted(names)}


def verify_translation(root, manifest, pin, image):
    """Only share the guest translation. Native host sources have their own build."""
    tools = manifest["toolchain"]
    if (manifest["schema_version"] != 1 or tools["configured_pin"] != pin
            or tools["checkout_revision"] != pin["commit"]
            or manifest["private_online"] is not False or manifest["online_enabled"] is not True):
        raise ValueError("Expected the public online XboxXBERecomp translation and matching SDK pin")
    if image["out"] != "generated/game" or image["title"] != int(pin["title_id"], 16):
        raise ValueError("Wrong game or translation directory in game.toml")
    for name, path in (("xbe", root / "game_files/default.xbe"),
                       ("xbe_build_input", (root / "xbexbe" / image["path"]).resolve()),
                       ("project_config", root / "xbexbe/config/game.toml")):
        record = manifest[name]
        if (path.relative_to(root).as_posix() != record["path"]
                or (name != "project_config" and record["sha256"] != pin["xbe_sha256"])
                or digest(path) != record["sha256"]):
            raise ValueError(f"Translation manifest mismatch at {path}")
    tree = manifest["generated_sources"]
    folder = root / "xbexbe/generated/game"
    count = image["partitions"]
    if type(count) is not int or not 1 <= count <= tree["file_count"]:
        raise ValueError("Invalid x86 partition count")
    for name in ("image_symbols.h", "x86_recomp_shared.h", "x86_func_mapping.cpp"):
        checked_file(folder / name)
    for i in range(count):
        checked_file(folder / f"x86_recomp.{i}.cpp")
    paths = sorted(p for p in folder.rglob("*") if p.is_file())
    if len(paths) != tree["file_count"] or len(paths) != len(tree["files"]):
        raise ValueError("Unexpected generated file count. Re-run scripts/build-xbexbe.ps1")
    identity = hashlib.sha256()
    for path, entry in zip(paths, tree["files"]):
        name = path.relative_to(root).as_posix()
        sha = digest(path)
        if entry["path"] != name or entry["sha256"] != sha or entry["size"] != path.stat().st_size:
            raise ValueError(f"Stale translation at {name}. Re-run scripts/build-xbexbe.ps1")
        identity.update(f"{name}\0{sha}\n".encode())
    if identity.hexdigest() != tree["tree_sha256"]:
        raise ValueError("Generated source tree digest mismatch")
    catalog = digest(root / "launcher/character-catalog.json")
    if f"// Character catalog SHA256: {catalog}" not in (
            root / "xbexbe/src/common/character_runtime_data.h").read_text().splitlines():
        raise ValueError("Regenerate the character dependency keys before building")


def bootstrap(path, repo, revision, patch=None):
    """Populate a missing checkout from a fixed public code repository."""
    if path.exists() or path.is_symlink():
        raise ValueError(f"Refusing to replace an existing dependency at {path}")
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError(f"Expected a full commit pin for {repo}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as work:
        stage = Path(work) / "checkout"
        subprocess.run(["git", "init", "-q", str(stage)], check=True)

        def run(*args):
            subprocess.run(["git", "-C", str(stage), *args], check=True,
                           env=dict(os.environ, GIT_ALLOW_PROTOCOL="https"))

        run("remote", "add", "origin", f"https://github.com/{repo}.git")
        if path.name == "XboxXBERecompLinux":
            run("config", "remote.origin.promisor", "true")
            run("config", "remote.origin.partialclonefilter", "blob:none")
            run("fetch", "--depth=1", "--filter=blob:none", "origin", revision)
            run("sparse-checkout", "init", "--cone")
            run("sparse-checkout", "set", "runtime", "cmake")
        else:
            run("fetch", "--depth=1", "origin", revision)
        run("checkout", "-q", "--detach", revision)
        if patch:
            run("apply", "--index", str(patch))
        stage.rename(path)


def verify_dependencies(deps, pin, manifest, fetch):
    patch = ROOT / "patches/xbexbe.patch"
    if digest(patch) != manifest["toolchain"]["build_patch"]["sha256"]:
        raise ValueError("SDK patch differs from the release translation")
    revisions = {d["path"]: d["checkout_revision"] for d in manifest["dependencies"]}
    sources = (
        (SDK, "TGP482/Xbox-XBERecomp", pin["commit"]),
        (ROOT / "third_party/XboxXBERecompLinux", "digitalpigskin/XboxXBERecomp",
         "9b77d24ce19b9330f73f33dd2c89f48d7f465244"),
        (ROOT / "third_party/tomli-linux", "hukkin/tomli", "73c3d102eb81fe0d2b87f905df4f740f8878d8da"),
        (SDK_DEPS / "sdl3-src", "libsdl-org/SDL", revisions["build/xbexbe/_deps/sdl3-src"]),
        (SDK_DEPS / "tomlplusplus-src", "marzer/tomlplusplus", revisions["build/xbexbe/_deps/tomlplusplus-src"]),
        (deps / "imgui", "ocornut/imgui", "f5befd2d29e66809cd1110a152e375a7f1981f06"),
        (deps / "glslang", "KhronosGroup/glslang", "168d452a4f460d24b588fed08477a81c44ee27a1"),
        (deps / "stb", "nothings/stb", "21866938dc8288aec83f31bb02e655a0d3847cd7"),
    )
    # Accept Windows checkouts mounted under WSL without rewriting their indexes.
    flags = ("-c", "core.filemode=false", "-c", "core.autocrlf=true")
    for path, repo, rev in sources:
        if not path.exists() and fetch:
            bootstrap(path, repo, rev, patch if path == SDK else None)
        if not (path / ".git").exists():
            raise ValueError(f"Missing checkout {path}. Use --bootstrap for missing dependencies")
        if git_bytes(path, "rev-parse", "HEAD").decode().strip() != rev:
            raise ValueError(f"{path} must be at {rev}. Existing files left untouched")
        if path == SDK:
            delta = git_bytes(path, *flags, "diff", "--binary", "--no-ext-diff", "--no-textconv", "HEAD")
            if delta != patch.read_bytes() or git_bytes(path, "ls-files", "--others", "--exclude-standard"):
                raise ValueError(f"{path} must have exactly patches/xbexbe.patch applied")
        else:
            # The retained stb checkout contains only the two headers and license.
            files = STB_FILES if path == deps / "stb" else ()
            for name in files:
                checked_file(path / name)
            if git_bytes(path, *flags, "status", "--porcelain", "-uall", "--", *files):
                raise ValueError(f"Modified dependency: {path}. Existing files left untouched")
    return {repo: rev for _, repo, rev in sources}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=ROOT / "build/xbexbe-release/build-manifest.json")
    parser.add_argument("--build", type=Path, default=HOME / "build")
    parser.add_argument("--deps", type=Path, default=HOME / "deps")
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--bootstrap", action="store_true", help="Fetch missing pinned code dependencies")
    parser.add_argument("--verify-only", action="store_true", help="Verify sources without invoking CMake")
    args = parser.parse_args()
    if sys.platform != "linux" or platform.machine() != "x86_64" or args.jobs < 1:
        parser.error("Use x86-64 Linux and a positive job count")
    # Sparse checkouts must never trigger an implicit network fetch during validation.
    os.environ.update(GIT_ALLOW_PROTOCOL="", GIT_OPTIONAL_LOCKS="0")
    pin, _ = read_json(ROOT, ROOT / "config/xbexbe-toolchain.json")
    manifest = json.loads(checked_file(args.manifest).read_bytes())
    deps = args.deps.resolve()
    sources = verify_dependencies(deps, pin, manifest, args.bootstrap)
    if sys.version_info >= (3, 11):
        import tomllib
    else:
        sys.path.insert(0, str(ROOT / "third_party/tomli-linux/src"))
        import tomli as tomllib
    image = tomllib.loads((ROOT / "xbexbe/config/game.toml").read_text())["xbe"]
    verify_translation(ROOT, manifest, pin, image)
    receipt = {"dependencies": sources, "translation": manifest["generated_sources"]["tree_sha256"],
               "xbe": pin["xbe_sha256"], "native_patch": digest(ROOT / "patches/xbexbe-linux.patch")}
    print(f"Verified {image['partitions']} guest partitions, original XBE and {len(sources)} source checkouts")
    if args.verify_only:
        return
    receipt["host_inputs"] = native_inputs(ROOT)
    build = args.build.resolve()
    subprocess.run(["cmake", "-G", "Ninja", "-S", ROOT / "xbexbe/linux", "-B", build,
                    "-DCMAKE_C_COMPILER=clang-22", "-DCMAKE_CXX_COMPILER=clang++-22",
                    "-DCMAKE_BUILD_TYPE=Release", "-DBUILD_TESTING=ON", "-DFETCHCONTENT_FULLY_DISCONNECTED=ON",
                    f"-DDW_DEPS={deps}", f"-DDEP_SOURCES={SDK_DEPS}"], check=True)
    subprocess.run(["cmake", "--build", build, "--parallel", str(args.jobs)], check=True)
    subprocess.run(["ctest", "--test-dir", build, "--output-on-failure"], check=True)
    if receipt["host_inputs"] != native_inputs(ROOT):
        raise ValueError("Native sources changed during the build. Build again before packaging.")
    receipt["programs"] = {name: digest(build / name) for name in
                           ("darkwatch_xbe", "darkwatch_launcher", "darkwatch_hd_ui_builder")}
    receipt["executable"] = receipt["programs"]["darkwatch_xbe"]
    (build / "native-inputs.json").write_text(json.dumps(receipt, indent=2) + "\n")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as exc:
        sys.exit(f"Native Linux build failed: {exc}")
