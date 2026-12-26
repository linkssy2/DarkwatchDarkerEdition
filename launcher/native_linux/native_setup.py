"""Import a supported Xbox disc or extracted files and run the Linux game from its data directory."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

SUPPORT = Path(__file__).resolve().parent
sys.path.insert(0, str(SUPPORT))
import intake
import content_profile
import character_preview
import gameplay_hd

MANAGED = "GameData/versions/00000000000000000000000000000066"
READY = "native-linux-ready.json"
PROFILE = "native-linux-profile.json"
HD_UI = "hd-ui.pack"


class WrongInput(ValueError):
    def __init__(self, message, field="game"):
        super().__init__(message)
        self.field = field


def data_directory():
    data = os.environ.get("RECOMPLAUNCHER_DATA")
    if data or os.environ.get("RECOMPLAUNCHER") == "1":
        if not data or not Path(data).is_absolute():
            raise ValueError("RecompLauncher must supply an absolute data directory.")
        return intake.safe_destination(Path(data), MANAGED)
    base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    if not base.is_absolute():
        raise ValueError("XDG_DATA_HOME must be an absolute directory.")
    return base / "darkwatch-darker-edition"


def disc_entries(source, files):
    size = os.fstat(source.fileno()).st_size
    expected = {item["path"].casefold(): item["size"] for item in files}
    for offset in (0, 0x18300000):
        try:
            volume = intake.XDVDFS(source, size, offset)
            # The supported disc has only root files. Never follow untrusted subtrees.
            if not 0 < volume.root_size <= 1024 * 1024:
                continue
            table = volume.read_at(offset + volume.root_sector * intake.SECTOR_SIZE, volume.root_size)
            entries = {}
            for name, sector, length, attributes in intake.parse_directory(table):
                if attributes & 0x10 or expected.get(name.casefold()) != length:
                    break
                start = offset + sector * intake.SECTOR_SIZE
                intake.checked_range(start, length, size, name)
                entries[name.casefold()] = start
            else:
                if entries.keys() == expected.keys():
                    return entries
        except intake.IntakeError:
            continue
    raise WrongInput("Choose the supported original Xbox Darkwatch XISO or full disc ISO.")


def import_file(source, target, item):
    name = item["path"]
    remaining, digest = item["size"], hashlib.sha256()
    with intake.safe_destination(target, name).open("xb") as output:
        while remaining:
            chunk = source.read(min(remaining, intake.CHUNK_SIZE))
            if not chunk:
                raise WrongInput(f"The game file {name} was truncated during setup.")
            digest.update(chunk)
            output.write(chunk)
            remaining -= len(chunk)
    if digest.hexdigest() != item["sha256"]:
        raise WrongInput(f"Damaged or unsupported {name}. Check your original Xbox copy.")


def extract(image, target, files):
    if image and image.is_dir():
        wanted = {item["path"].casefold() for item in files}
        entries = {}
        for entry in image.iterdir():
            key = entry.name.casefold()
            if key in wanted:
                if key in entries or entry.is_symlink() or not entry.is_file():
                    raise WrongInput(f"Duplicate or invalid game file {entry.name}.")
                entries[key] = entry
        target.mkdir()
        for index, item in enumerate(files):
            name = item["path"]
            path = entries.get(name.casefold())
            if not path or path.stat().st_size != item["size"]:
                raise WrongInput(f"Missing or incompatible {name}. Choose the extracted Xbox game folder.")
            print(f"progress {0.8 * index / len(files):.3f} Verifying {name}", flush=True)
            with path.open("rb") as source:
                import_file(source, target, item)
        return
    if not image or not image.is_file():
        raise WrongInput("Choose your original Xbox Darkwatch disc image or extracted folder with --game PATH.")
    with image.open("rb") as source:
        offsets = disc_entries(source, files)
        target.mkdir()
        for index, item in enumerate(files):
            name = item["path"]
            print(f"progress {0.8 * index / len(files):.3f} Verifying {name}", flush=True)
            source.seek(offsets[name.casefold()])
            import_file(source, target, item)


def receipt(assets, files):
    result = {}
    for item in files:
        path = intake.safe_destination(assets, item["path"])
        if not path.is_file():
            return None
        info = path.stat()
        if info.st_size != item["size"]:
            return None
        result[path.name] = [item["sha256"], info.st_ino, info.st_mtime_ns, info.st_ctime_ns]
    return result


def installed_profile(root, enhanced):
    # Keep an existing choice, including a managed install made before native Linux.
    for name in (READY, PROFILE, "install.json"):
        path = intake.safe_destination(root, name)
        if path.is_file() and path.stat().st_size <= 1024 * 1024:
            try:
                metadata = json.loads(path.read_text(encoding="utf-8"))
            except ValueError:
                continue
            if isinstance(metadata, dict) and "content_profile" in metadata:
                return content_profile.selected(metadata)
    return "enhanced" if enhanced else "original"


def installed_files(files, profile):
    pins = content_profile.files({"content_profile": profile})
    result = []
    for item in files:
        name = item["path"]
        if name in pins:
            size, digest = pins[name]
            item = dict(path=name, size=size, sha256=digest)
        result.append(item)
    return result


def prepare_artwork(assets, stage, profile):
    print("progress 0.90 Preparing HD interface", flush=True)
    result = subprocess.run(
        [SUPPORT.parent / "game/darkwatch_hd_ui_builder", assets / "packfile.pck", stage / HD_UI,
         SUPPORT / "hd_ui"], cwd=stage, capture_output=True, text=True, errors="replace")
    if result.returncode or result.stderr or not (stage / HD_UI).is_file() or not (stage / HD_UI).stat().st_size:
        raise ValueError("HD interface preparation failed. " + (result.stderr or result.stdout)[-512:])
    if profile == "enhanced":
        print("progress 0.95 Preparing character previews", flush=True)
        character_preview.prepare(assets, stage / character_preview.NAME, profile=profile)


def prepared_artifacts(root, profile):
    names = [HD_UI, character_preview.NAME] if profile == "enhanced" else [HD_UI]
    return [intake.safe_destination(root, name) for name in names]


def prepare_textures(root, archive):
    catalog = gameplay_hd.Catalog((SUPPORT / "gameplay-hd-catalog.json").read_bytes())

    def notify(event, message, *, percent):
        print(f"progress {0.96 + percent * 0.0003:.3f} {message}", flush=True)

    try:
        if not archive.exists() and catalog.validate(root, lambda: None, notify, full=True):
            return
        catalog.install(archive.absolute(), root, lambda: None, notify, lambda: None)
    except gameplay_hd.PackError as error:
        raise WrongInput(str(error), "hd_textures") from error


def prepare(root, files, image, profile, textures=None):
    marker = intake.safe_destination(root, READY)
    saved_profile = intake.safe_destination(root, PROFILE)
    assets = intake.safe_destination(root, "assets")
    expected = installed_files(files, profile)
    if image:
        intake.protect_source(marker, [image])
        if image.resolve().is_relative_to(assets.resolve()) or root.resolve().is_relative_to(image.resolve()):
            raise ValueError("Keep your original game files outside the installation directory.")
    marker.unlink(missing_ok=True)
    print("progress 0 Checking installed files", flush=True)
    reuse = receipt(assets, expected) and all(
        intake.digest_file(assets / item["path"]) == item["sha256"] for item in expected)
    with tempfile.TemporaryDirectory(prefix=".setup-", dir=root) as work:
        stage = Path(work)
        if not reuse:
            extract(image, stage / "assets", files)
            content_profile.prepare(stage / "assets", SUPPORT, lambda: None,
                                    lambda message: print("progress 0.85", message, flush=True), profile=profile)
            print("progress 0.88 Verifying prepared files", flush=True)
            for item in expected:
                path = stage / "assets" / item["path"]
                if path.stat().st_size != item["size"] or intake.digest_file(path) != item["sha256"]:
                    raise ValueError(f"Prepared file verification failed for {path.name}. Check storage and retry.")
                path.chmod(0o444)
        destinations = prepared_artifacts(root, profile)
        prepare_artwork(assets if reuse else stage / "assets", stage, profile)
        if textures:
            prepare_textures(root, textures)
        if not reuse:
            previous = None
            if assets.exists():
                previous = Path(tempfile.mkdtemp(prefix="preserved-", dir=root)) / "assets"
                assets.rename(previous)
            try:
                (stage / "assets").rename(assets)
            except OSError:
                if previous:
                    previous.rename(assets)
                raise
        for destination in destinations:
            (stage / destination.name).replace(destination)
        verified = receipt(assets, expected)
        if not verified:
            raise ValueError("Game data changed during preparation. Run setup again.")
        # Repair invalidates the ready marker. Keep the installed profile across failed retries.
        (stage / PROFILE).write_text(json.dumps(dict(content_profile=profile)), encoding="utf-8")
        (stage / PROFILE).replace(saved_profile)
        (stage / READY).write_text(json.dumps(dict(content_profile=profile, files=verified)), encoding="utf-8")
        (stage / READY).replace(marker)
    print("progress 1 Already built" if reuse else "progress 1 Ready to play", flush=True)


def require_ready(root, files, profile):
    marker = intake.safe_destination(root, READY)
    current = receipt(intake.safe_destination(root, "assets"), installed_files(files, profile))
    expected = json.dumps(dict(content_profile=profile, files=current))
    if not current or not marker.is_file() or marker.stat().st_size != len(expected) or marker.read_text(encoding="utf-8") != expected:
        raise ValueError("Run setup again with --prepare --game FILE to verify your disc and game files.")
    if any(not artifact.is_file() or not artifact.stat().st_size for artifact in prepared_artifacts(root, profile)):
        raise ValueError("Run --prepare again to restore the interface and character files.")
    for relative in ("hdd", "hdd2", "darkwatch_xbe_settings.toml"):
        intake.safe_destination(root, relative)


def play(root, files, options, profile):
    require_ready(root, files, profile)
    game = SUPPORT.parent / "game/darkwatch_xbe"
    os.chdir(root)
    os.execv(game, [str(game), *options])


def main(argv=None):
    import fcntl

    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--prepare", action="store_true", help="Verify or import your Xbox disc without launching")
    action.add_argument("--play", action="store_true", help="Start the prepared game (default)")
    action.add_argument("--install-russian", nargs="?", const="", metavar="FILE",
                        help="Download Russian text or install the official ZIP or extracted language_text.bin")
    action.add_argument("--install-portuguese", action="store_true", help="Install Brazilian Portuguese text")
    action.add_argument("--install-disc-language", nargs=2, metavar=("CODE", "PAL.iso"),
                        help="Install es, fr, de or it from your European PS2 disc")
    action.add_argument("--set-language", choices=("en", "ru", "pt-BR", "es", "fr", "de", "it"))
    parser.add_argument("--game", type=Path, metavar="PATH", help="Original Xbox ISO, XISO or extracted game directory")
    parser.add_argument("--migrate-from", type=Path, metavar="OLD_INSTALL",
                        help="Import a closed Proton installation and its saves into a fresh native folder")
    parser.add_argument("--install-hd-textures", type=Path, metavar="ZIP", help="Optional HD textures for --prepare")
    parser.add_argument("--enhanced", action="store_true", help="Prepare expanded characters on a fresh installation")
    args, options = parser.parse_known_args(argv)
    language = args.install_russian is not None or args.install_portuguese or args.install_disc_language or args.set_language
    if ((args.prepare or language) and options) or ((args.game or args.enhanced or args.migrate_from or args.install_hd_textures) and not args.prepare):
        parser.error("Use --prepare [--game PATH] [--enhanced | --migrate-from OLD_INSTALL] [--install-hd-textures ZIP] or --play [game options].")
    if args.migrate_from and args.enhanced:
        parser.error("Migration keeps the character profile from your previous installation.")
    try:
        files = json.loads((SUPPORT / "supported-disc.json").read_text(encoding="utf-8"))["files"]
        files.sort(key=lambda item: item["path"] != "default.xbe")
        root = data_directory()
        root.mkdir(parents=True, exist_ok=True)
        if not (sys.argv[1:] if argv is None else argv) and not os.environ.get("RECOMPLAUNCHER_DATA"):
            launcher = SUPPORT.parent / "game/darkwatch_launcher"
            profile = installed_profile(root, False)
            try:
                require_ready(root, files, profile)
                state = "ready"
            except (ValueError, OSError):
                state = "repair" if any((root / name).exists() for name in (READY, PROFILE, "install.json")) else "new"
            os.execv(launcher, [str(launcher), str(SUPPORT.parent), state, profile])
        lock = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
        try:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise ValueError("Close the running Darkwatch game or setup before retrying.")
            profile = installed_profile(root, args.enhanced)
            if args.migrate_from:
                import native_migrate
                native_migrate.import_install(root, args.migrate_from, files, args.game,
                                              args.install_hd_textures, sys.modules[__name__])
            elif args.prepare:
                prepare(root, files, args.game, profile, args.install_hd_textures)
            elif language:
                require_ready(root, files, profile)
                import native_languages
                native_languages.change(root, SUPPORT, args)
            else:
                os.set_inheritable(lock, True)
                os.environ["DARKWATCH_DATA_LOCK_FD"] = str(lock)
                play(root, files, options, profile)
        finally:
            os.close(lock)
        return 0
    except WrongInput as error:
        print(f"wrong-input {error.field} {error}", flush=True)
    except (OSError, ValueError) as error:
        print("Darkwatch setup/play failed: " + " ".join(str(error).split()), file=sys.stderr, flush=True)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
