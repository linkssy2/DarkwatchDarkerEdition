"""Copy closed standalone Darkwatch installations without changing the source."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile

import content_profile
import intake


def _record(folder, name):
    path = intake.safe_destination(folder, name)
    if not path.is_file() or path.stat().st_size > 1024 * 1024:
        raise ValueError("Select the original Darkwatch launcher, GameData or active version folder.")
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError(f"Invalid Darkwatch record {name}.")
    return data


def _previous(source, support):
    source = Path(source).expanduser().absolute()
    if source.is_symlink() or not source.is_dir():
        raise ValueError("Select an existing Darkwatch installation folder without links.")
    explicit = source.parent.name == "versions" and re.fullmatch("[0-9a-f]{32}", source.name)
    data = source.parent.parent if explicit else source
    if not explicit and (source / "GameData").is_dir():
        data = intake.safe_destination(source, "GameData")
    if (data / "installation-location.json").exists():
        raise ValueError("Select the original GameData folder used by this linked installation.")
    version = _record(data, "active.json").get("version")
    if not isinstance(version, str) or not re.fullmatch("[0-9a-f]{32}", version):
        raise ValueError("Invalid Darkwatch active version.")
    if explicit and version != source.name:
        raise ValueError("Select the active version to import the latest saves.")
    previous = intake.safe_destination(data, "versions/" + version)
    record = _record(previous, "install.json")
    # 0.9.0 recorded CRLF bytes. Native checkouts may store the same catalog with LF.
    catalog = (support / "supported-disc.json").read_bytes().replace(b"\r\n", b"\n")
    known = (hashlib.sha256(catalog).hexdigest(), hashlib.sha256(catalog.replace(b"\n", b"\r\n")).hexdigest())
    if record.get("schema_version") != 1 or record.get("disc_sha256") not in known:
        raise ValueError("This installation does not match the supported Darkwatch disc.")
    return previous, record


def _user_files(previous):
    # Keep every player HDD. Windows binaries, login credentials and shader caches stay behind.
    files = {}
    for entry in previous.iterdir():
        if entry.name == "darkwatch_xbe_settings.toml":
            paths = [entry]
        elif re.fullmatch(r"hdd[0-9]*", entry.name):
            if entry.is_symlink() or not entry.is_dir():
                raise ValueError("A player HDD must be an ordinary folder.")
            paths = []
            def propagate(error):
                raise error
            for folder, dirs, names in os.walk(entry, onerror=propagate):
                if any((Path(folder) / d).is_symlink() for d in dirs):
                    raise ValueError("Linked folders in saved data cannot be migrated.")
                paths.extend(Path(folder) / name for name in names)
        else:
            continue
        for path in paths:
            if path.is_symlink() or not path.is_file():
                raise ValueError("Only regular save and settings files can be migrated.")
            files[path.relative_to(previous)] = intake.digest_file(path)
    return files


def copy_install(root, source, files, setup):
    """Copy native data on the destination volume and publish only a verified tree."""
    if root.resolve().is_relative_to(source.resolve()) or any(root.iterdir()):
        raise ValueError("Choose an empty folder outside your current installation.")
    profile = setup.installed_profile(source, False)
    setup.require_ready(source, files, profile, recheck=True)
    saves = _user_files(source)

    def propagate(error):
        raise error

    entries = []
    total = 0
    for folder, dirs, names in os.walk(source, onerror=propagate):
        for name in dirs + names:
            path = Path(folder) / name
            if path.is_symlink() or not (path.is_dir() or path.is_file()):
                raise ValueError("Only regular game files and folders can be copied.")
            entries.append(path)
            if path.is_file():
                total += path.stat().st_size
    if shutil.disk_usage(root).free < total:
        raise ValueError(f"Free at least {total / 2**30:.2f} GiB on the destination drive.")

    with tempfile.TemporaryDirectory(dir=root.parent, prefix=".darkwatch-copy-") as work:
        stage = Path(work) / "data"
        stage.mkdir(mode=0o700)
        copied = 0
        for path in entries:
            relative = path.relative_to(source)
            src = intake.safe_destination(source, relative.as_posix())
            dest = stage / relative
            if src.is_dir():
                dest.mkdir(mode=0o700)
                continue
            print(f"progress {copied / total:.3f} Copying game and saves", flush=True)
            shutil.copy2(src, dest, follow_symlinks=False)
            if dest.is_symlink() or dest.stat().st_size != src.stat().st_size:
                raise ValueError("A file changed while copying. Close the game and try again.")
            copied += dest.stat().st_size
        setup.require_ready(stage, files, profile, recheck=True, verify_bytes=True)
        if _user_files(stage) != saves or _user_files(source) != saves:
            raise ValueError("Saved games or settings changed during the copy. Close the game and retry.")
        stage.rename(root)
    print("progress 1 Copied and verified game and saves", flush=True)


def import_install(root, source, files, image, textures, setup):
    """Stage under the same filesystem and atomically replace only the empty locked folder."""
    if root.is_symlink() or any(root.iterdir()):
        raise ValueError("Migration requires an empty destination. Your existing saves were kept.")
    previous, record = _previous(source, setup.SUPPORT)
    if root.resolve().is_relative_to(previous.resolve()):
        raise ValueError("Keep the new installation outside the previous one.")
    profile = content_profile.selected(record)
    if image is None and record.get("source_mode") == "iso":
        raise ValueError("This installation used direct ISO play. Supply --game with your ISO or extracted folder.")
    saved = _user_files(previous)
    with tempfile.TemporaryDirectory(dir=root.parent, prefix=".darkwatch-migrate-") as work:
        stage = Path(work) / "data"
        stage.mkdir(mode=0o700)
        if image is None:
            print("progress 0 Checking the previous installation", flush=True)
            assets = intake.safe_destination(previous, "assets")
            setup.extract(assets, stage / "assets", setup.installed_files(files, profile))
        setup.prepare(stage, files, image, profile, textures)
        for path, digest in saved.items():
            target = stage / path
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with intake.safe_destination(previous, path.as_posix()).open("rb") as src, target.open("xb") as dst:
                shutil.copyfileobj(src, dst)
            if intake.digest_file(target) != digest:
                raise ValueError("A save or setting changed during migration. Close the game and retry.")
        if _user_files(previous) != saved or _previous(source, setup.SUPPORT) != (previous, record):
            raise ValueError("The old installation changed during migration. Close the game and retry.")
        # Linux rename refuses to replace a directory that gained files during import.
        stage.rename(root)
    print("progress 1 Migrated saved games and settings", flush=True)
