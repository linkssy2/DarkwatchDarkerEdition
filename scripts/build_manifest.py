"""Capture the binary, symbols and source provenance after a successful build.

Run from any directory:
    python scripts/build_manifest.py --configuration RelWithDebInfo

This records current build inputs; the build wrapper must call it immediately
after a successful build, without intervening source changes. Translation-time
toolkit provenance stays separate from the toolkit state used by this build.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
CONFIGURATIONS = ("Debug", "RelWithDebInfo", "Release")


class ProvenanceError(ValueError):
    pass


def checked_file(path: Path) -> Path:
    if not path.is_file():
        raise ProvenanceError(f"Required input is missing: {path}")
    if path.is_symlink():
        raise ProvenanceError(f"Provenance input is a symbolic link: {path}")
    return path


def fingerprint(path: Path) -> tuple[int, int, int]:
    stat = checked_file(path).stat()
    return stat.st_size, stat.st_mtime_ns, stat.st_ino


def file_record(root: Path, path: Path) -> dict:
    before = fingerprint(path)
    with path.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    if before != fingerprint(path):
        raise ProvenanceError(f"Input changed while hashing: {path}")
    return {"path": path.relative_to(root).as_posix(), "size": before[0], "sha256": digest}


def read_json(root: Path, path: Path) -> tuple[dict, dict]:
    before = fingerprint(path)
    raw = path.read_bytes()
    if before != fingerprint(path):
        raise ProvenanceError(f"Input changed while reading: {path}")
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ProvenanceError(f"Expected a JSON object: {path}")
    record = {"path": path.relative_to(root).as_posix(), "size": len(raw),
              "sha256": hashlib.sha256(raw).hexdigest()}
    return value, record


def valid_digest(value: object) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def tree_record(root: Path, paths: list[Path]) -> dict:
    files = [file_record(root, path) for path in sorted(paths, key=lambda p: p.relative_to(root).as_posix())]
    # Canonical tree identity: UTF-8 relative path, NUL, lowercase SHA256, LF.
    canonical = "".join(f"{entry['path']}\0{entry['sha256']}\n" for entry in files).encode("utf-8")
    return {"file_count": len(files), "total_bytes": sum(entry["size"] for entry in files),
            "tree_sha256": hashlib.sha256(canonical).hexdigest(),
            "tree_hash_format": "UTF-8 path + NUL + lowercase SHA256 + LF, sorted by relative path",
            "files": files}


def git_bytes(toolkit: Path, *args: str) -> bytes:
    result = subprocess.run(["git", "-c", f"safe.directory={toolkit.as_posix()}",
                             "-C", str(toolkit), *args], check=False, capture_output=True)
    if result.returncode:
        raise ProvenanceError(f"Cannot inspect toolkit Git state: {result.stderr.decode('utf-8', errors='replace').strip()}")
    return result.stdout


def validate_pipeline(record: dict, pin: dict, xbe_digest: str, revision: str) -> dict:
    if not valid_digest(record.get("xbe_sha256")) or record["xbe_sha256"] != xbe_digest:
        raise ProvenanceError("Pipeline binary identity does not match the actual default.xbe SHA256")
    if record.get("toolchain_revision") != revision or revision != pin.get("commit"):
        raise ProvenanceError("Pipeline, configured and checked-out toolkit revisions must match")
    if record.get("capstone") != pin.get("capstone"):
        raise ProvenanceError("Pipeline Capstone version does not match the configured pin")
    stages = record.get("stages")
    if not isinstance(stages, list) or not stages or not all(isinstance(stage, dict) for stage in stages):
        raise ProvenanceError("Pipeline record has no valid stage history")
    if any(stage.get("exit_code") != 0 for stage in stages):
        raise ProvenanceError("Pipeline record contains an unsuccessful stage")
    if stages[-1].get("stage") != "recompile":
        raise ProvenanceError("Pipeline record does not end with a successful recompile stage")
    return stages[-1]


def collect_manifest(root: Path, configuration: str) -> tuple[dict, dict[str, bytes]]:
    if configuration not in CONFIGURATIONS:
        raise ProvenanceError(f"Unsupported configuration: {configuration}")
    root = root.resolve()
    output = root / "build" / configuration
    executable = checked_file(output / "darkwatch_recompiled.exe")
    symbols = checked_file(output / "darkwatch_recompiled.pdb")
    if not executable.stat().st_size or not symbols.stat().st_size:
        raise ProvenanceError("Executable and matching symbol file must be nonempty")
    pin, pin_file = read_json(root, root / "config/toolchain.json")
    xbe = file_record(root, root / "game_files/default.xbe")
    if not valid_digest(pin.get("xbe_sha256")) or xbe["sha256"] != pin["xbe_sha256"]:
        raise ProvenanceError("Actual XBE SHA256 does not match the configured binary identity")
    pipeline, pipeline_file = read_json(root, root / "analysis/pipeline-latest.json")
    toolkit = root / "third_party/xboxrecomp"
    revision = git_bytes(toolkit, "rev-parse", "HEAD").decode("ascii").strip()
    recompile_stage = validate_pipeline(pipeline, pin, xbe["sha256"], revision)
    build_patch = git_bytes(toolkit, "diff", "--binary", "--no-ext-diff", "--no-textconv", "HEAD")
    artifacts = {"build-toolchain.patch": build_patch}
    patch_sha256 = hashlib.sha256(build_patch).hexdigest()
    untracked_raw = git_bytes(toolkit, "ls-files", "--others", "--exclude-standard", "-z")
    untracked_paths = [toolkit / name.decode("utf-8") for name in untracked_raw.split(b"\0") if name]

    translation_patch = {"status": "not_recorded",
                         "reason": "This pipeline record predates translation-time patch capture; do not infer it from the build-time patch."}
    if "toolchain_patch_sha256" in pipeline:
        expected = pipeline["toolchain_patch_sha256"]
        if not valid_digest(expected):
            raise ProvenanceError("Invalid translation-time toolkit patch SHA256")
        log = recompile_stage.get("log")
        if not isinstance(log, str):
            raise ProvenanceError("Pipeline recompile log path is missing")
        # Normalize Windows separators so recorded relative paths stay portable.
        log_path = (root / log.replace("\\", "/")).resolve()
        if not log_path.is_relative_to(root / "analysis/runs"):
            raise ProvenanceError("Pipeline recompile log is outside analysis/runs")
        patch_path = checked_file(log_path.parent / "toolchain.patch")
        original_patch = patch_path.read_bytes()
        if hashlib.sha256(original_patch).hexdigest() != expected:
            raise ProvenanceError("Saved translation-time toolkit patch does not match its pipeline hash")
        artifacts["translation-toolchain.patch"] = original_patch
        translation_patch = {"status": "recorded", "source_path": patch_path.relative_to(root).as_posix(),
                             "saved_path": (output / "translation-toolchain.patch").relative_to(root).as_posix(),
                             "sha256": expected}

    generated_root = root / "src/recomp"
    generated_paths = [path for path in generated_root.rglob("*") if path.is_file()]
    if not any(path.suffix == ".c" for path in generated_paths) or not any(path.suffix == ".h" for path in generated_paths):
        raise ProvenanceError("Generated source tree must contain translated C files and supporting headers")
    # Include all src/recomp files, including headers outside the gen directory.
    generated = tree_record(root, generated_paths)
    host_paths = [path for path in (root / "src").rglob("*")
                  if path.is_file() and not path.is_relative_to(generated_root)]
    for required in (root / "src/main.c", root / "src/recomp_manual.c", root / "CMakeLists.txt"):
        checked_file(required)
        if required not in host_paths:
            host_paths.append(required)
    summary, summary_file = read_json(root, root / "analysis/recompile/summary.json")
    manifest = {
        "schema_version": 1,
        "captured_utc": datetime.now(timezone.utc).isoformat(),
        "configuration": configuration,
        "executable": file_record(root, executable),
        "symbols": file_record(root, symbols),
        "xbe": xbe,
        "generated_sources": generated,
        "host_sources": tree_record(root, host_paths),
        "toolchain": {"configured_pin_file": pin_file, "configured_pin": pin,
                      "checkout_revision": revision,
                      "build_patch": {"path": (output / "build-toolchain.patch").relative_to(root).as_posix(),
                                      "sha256": patch_sha256, "size": len(build_patch)},
                      "untracked_files": tree_record(root, untracked_paths)},
        "pipeline": {"source_file": pipeline_file, "record": pipeline,
                     "translation_toolchain_patch": translation_patch},
        "translation_summary": {"source_file": summary_file, "record": summary},
        "capture_script": file_record(root, root / "scripts/build_manifest.py"),
        "scope": "Current inputs captured immediately after the build; this is provenance, not runtime equivalence or translation-completeness evidence.",
    }
    return manifest, artifacts


def write_manifest(root: Path, configuration: str) -> Path:
    manifest, artifacts = collect_manifest(root, configuration)
    output = root / "build" / configuration
    # Validate every input before publishing any output. Publish the manifest last.
    for name, data in artifacts.items():
        destination = output / name
        if destination.is_symlink():
            raise ProvenanceError(f"Output is a symbolic link: {destination}")
        destination.write_bytes(data)
    destination = output / "build-manifest.json"
    if destination.is_symlink():
        raise ProvenanceError(f"Output is a symbolic link: {destination}")
    temporary = output / "build-manifest.json.tmp"
    if temporary.is_symlink():
        raise ProvenanceError(f"Temporary output is a symbolic link: {temporary}")
    temporary.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    temporary.replace(destination)
    return destination


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--configuration", choices=CONFIGURATIONS, default="RelWithDebInfo")
    args = parser.parse_args()
    try:
        destination = write_manifest(ROOT, args.configuration)
    except (ProvenanceError, OSError, UnicodeError, json.JSONDecodeError) as exc:
        print(f"Build provenance failed: {exc}", file=sys.stderr)
        return 1
    print(f"Build provenance: {destination}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
