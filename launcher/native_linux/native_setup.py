"""Import a supported Xbox disc or extracted files and run the Linux game from its data directory."""
import argparse
from contextlib import contextmanager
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
PACKAGE_VERSION = "0.9.4"
DATA_NAME = "darkwatch-darker-edition"
READY = "native-linux-ready.json"
PROFILE = "native-linux-profile.json"
HD_UI = "hd-ui.pack"


class WrongInput(ValueError):
    def __init__(self, message, field="game"):
        super().__init__(message)
        self.field = field


class VerificationNeeded(ValueError):
    """The installed files still match the catalog layout but their metadata changed."""


def storage_root(path):
    # Only the user-selected data root may redirect to another drive. Keep the
    # normal no-links policy on all archive, profile and save paths beneath it.
    if not path.is_symlink():
        return path
    try:
        target = path.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise ValueError(f"Darkwatch storage is unavailable. Reconnect the drive or check the link at {path}.") from exc
    if not target.is_dir() or target == target.parent:
        raise ValueError(f"Choose a dedicated Darkwatch storage folder for {path}.")
    return target


def default_directory():
    base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    if not base.is_absolute():
        raise ValueError("XDG_DATA_HOME must be an absolute directory.")
    return storage_root(base) / DATA_NAME


def location_file():
    return intake.safe_destination(default_directory().parent, DATA_NAME + "-location.json")


def check_location(path):
    if not path.is_absolute() or path == path.parent or ".." in path.parts or any(
            ord(c) < 32 for c in str(path)):
        raise ValueError("Choose an absolute path to a dedicated game folder.")
    return path


def saved_directory():
    location = location_file()
    if not location.exists():
        return default_directory()
    if not location.is_file() or location.stat().st_size > 32768:
        raise ValueError("Invalid Darkwatch storage setting.")
    record = json.loads(location.read_text(encoding="utf-8"))
    if not isinstance(record, dict) or not isinstance(record.get("path"), str):
        raise ValueError("Invalid Darkwatch storage setting.")
    return check_location(Path(record["path"]))


def remember_directory(root):
    location = location_file()
    if root == default_directory():
        location.unlink(missing_ok=True)
        return
    location.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=location.parent, prefix=".darkwatch-location-") as work:
        staged = Path(work) / "location.json"
        staged.write_text(json.dumps({"path": str(root)}), encoding="utf-8")
        staged.replace(location)


def data_directory(selected=None):
    data = os.environ.get("RECOMPLAUNCHER_DATA")
    if data or os.environ.get("RECOMPLAUNCHER") == "1":
        if not data or not Path(data).is_absolute():
            raise ValueError("RecompLauncher must supply an absolute data directory.")
        return intake.safe_destination(storage_root(Path(data)), MANAGED)
    selected = selected or saved_directory()
    root = storage_root(selected)
    if selected != default_directory() and not any((root / name).is_file() for name in (READY, PROFILE)):
        raise ValueError(f"Reconnect the drive or choose another install location. Game data unavailable at {selected}")
    return root


def new_directory(path):
    # Never recreate a missing mount point or put files into another game.
    root = storage_root(check_location(path))
    if root == default_directory():
        root.parent.mkdir(parents=True, exist_ok=True)
    if not root.parent.is_dir():
        raise ValueError("Reconnect the drive or browse to an existing parent folder.")
    parent = root.parent.resolve(strict=True)
    root = parent / root.name
    if root.is_mount():
        raise ValueError("Choose a game folder inside the drive, not the mount point.")
    if any((p / READY).exists() for p in root.parents):
        raise ValueError("Choose a folder outside your existing installation.")
    root.mkdir(mode=0o700, exist_ok=True)
    return root


@contextmanager
def data_lock(root):
    import fcntl
    lock = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("Close the running Darkwatch game or setup before retrying.")
        yield lock
    finally:
        os.close(lock)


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


def require_ready(root, files, profile, *, recheck=False, verify_bytes=False):
    marker = intake.safe_destination(root, READY)
    assets = intake.safe_destination(root, "assets")
    catalog = installed_files(files, profile)
    current = receipt(assets, catalog)
    expected = json.dumps(dict(content_profile=profile, files=current))
    repair = "Run setup again with --prepare --game FILE to verify your disc and game files."
    if not current or not marker.is_file() or marker.stat().st_size > 1024 * 1024:
        raise ValueError(repair)
    if any(not artifact.is_file() or not artifact.stat().st_size for artifact in prepared_artifacts(root, profile)):
        raise ValueError("Run --prepare again to restore the interface and character files.")
    for relative in ("hdd", "hdd2", "darkwatch_xbe_settings.toml"):
        intake.safe_destination(root, relative)
    previous = marker.read_text(encoding="utf-8")
    if previous == expected and not verify_bytes:
        return

    # Copying to a new filesystem changes inode numbers and timestamps. Reuse
    # a complete installation only after verifying its bytes under the data lock.
    metadata = json.loads(previous)
    recorded = metadata.get("files") if isinstance(metadata, dict) else None
    if (not isinstance(recorded, dict) or metadata.get("content_profile") != profile
            or recorded.keys() != current.keys() or any(
                not isinstance(row, list) or len(row) != 4 or row[0] != current[name][0]
                for name, row in recorded.items())):
        raise ValueError(repair)
    if not recheck:
        raise VerificationNeeded("Verify the moved game files.")
    for index, item in enumerate(catalog):
        print(f"progress {index / len(catalog):.3f} Verifying {item['path']}", flush=True)
        if intake.digest_file(intake.safe_destination(assets, item["path"])) != item["sha256"]:
            raise ValueError(f"Damaged {item['path']}. {repair}")
    if receipt(assets, catalog) != current or marker.read_text(encoding="utf-8") != previous:
        raise ValueError("Game files changed during verification. Close the game and try again.")
    with tempfile.TemporaryDirectory(prefix=".verify-", dir=root) as work:
        updated = Path(work) / READY
        updated.write_text(expected, encoding="utf-8")
        updated.replace(marker)


def play(root, files, options, profile):
    require_ready(root, files, profile, recheck=True)
    game = SUPPORT.parent / "game/darkwatch_xbe"
    os.chdir(root)
    os.execv(game, [str(game), *options])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--use-install", type=Path, metavar="DIR", help="Verify and use an existing native installation")
    action.add_argument("--copy-install", type=Path, metavar="DIR", help="Copy the current game and saves to an empty folder")
    parser.add_argument("--copy-source", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--install-dir", type=Path, metavar="DIR", help="Empty folder for a fresh standalone --prepare")
    action.add_argument("--prepare", action="store_true", help="Verify or import your Xbox disc without launching")
    action.add_argument("--verify", action="store_true", help="Check a relocated game without importing it again")
    action.add_argument("--check-updates", action="store_true", help="Check GitHub and GitLab for a newer native AppImage")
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
    managed = bool(os.environ.get("RECOMPLAUNCHER_DATA")) or os.environ.get("RECOMPLAUNCHER") == "1"
    target = args.install_dir or args.use_install or args.copy_install
    if (args.install_dir and not args.prepare) or (args.copy_source and not args.copy_install) or (target and options):
        parser.error("Use --install-dir with --prepare, or --use-install DIR or --copy-install DIR separately.")
    language = args.install_russian is not None or args.install_portuguese or args.install_disc_language or args.set_language
    if ((args.prepare or args.verify or args.check_updates or language) and options) or ((args.game or args.enhanced or args.migrate_from or args.install_hd_textures) and not args.prepare):
        parser.error("Use --prepare [--game PATH] [--enhanced | --migrate-from OLD_INSTALL] [--install-hd-textures ZIP], --verify or --play [game options].")
    if args.migrate_from and args.enhanced:
        parser.error("Migration keeps the character profile from your previous installation.")
    if args.check_updates:
        if managed:
            print("RecompLauncher keeps this game up to date.")
            return 0
        import release_check
        release = release_check.check(PACKAGE_VERSION, "appimage")
        if release["status"] == "available":
            print(release["release_url"])
        print(release["message"])
        return 0
    try:
        files = json.loads((SUPPORT / "supported-disc.json").read_text(encoding="utf-8"))["files"]
        files.sort(key=lambda item: item["path"] != "default.xbe")
        desktop = not (sys.argv[1:] if argv is None else argv) and not managed
        launcher = SUPPORT.parent / "game/darkwatch_launcher"
        if managed and target:
            raise ValueError("Choose your library location in RecompLauncher.")
        default = selected = None
        try:
            if desktop:
                default = default_directory()
                selected = saved_directory()
            if args.use_install:
                root = storage_root(check_location(target))
                if not root.is_dir() or not (root / READY).is_file():
                    raise ValueError("No installed game here. Choose the folder containing native-linux-ready.json.")
                root = root.resolve(strict=True)
            elif target:
                root = new_directory(target)
            else:
                root = data_directory(selected)
                if managed or root == default_directory():
                    root.mkdir(parents=True, exist_ok=True)
            if desktop:
                profile = installed_profile(root, False)
        except (ValueError, OSError) as error:
            if desktop:
                print(f"Darkwatch storage unavailable: {error}", file=sys.stderr, flush=True)
                os.execv(launcher, [str(launcher), str(SUPPORT.parent), str(selected or ""), str(default or ""),
                                    "storage-error", "original"])
            raise
        if desktop:
            try:
                require_ready(root, files, profile)
                state = "ready"
            except VerificationNeeded:
                state = "verify"
            except (ValueError, OSError):
                state = "repair" if any((root / name).exists() for name in (READY, PROFILE, "install.json")) else "new"
            os.execv(launcher, [str(launcher), str(SUPPORT.parent), str(root), str(default), state, profile])
        with data_lock(root) as lock:
            if managed:
                import managed_saves
                managed_saves.recover(intake.safe_destination(root, "hdd"))
            if (args.install_dir or args.copy_install) and any(root.iterdir()):
                raise ValueError("Select an empty folder or use an existing game. Nothing was overwritten.")
            profile = installed_profile(root, args.enhanced)
            if args.copy_install:
                import native_migrate
                source = data_directory()
                if args.copy_source and not args.copy_source.samefile(source):
                    raise ValueError("Install location changed. Reopen the launcher and try again.")
                with data_lock(source):
                    native_migrate.copy_install(root, source, files, sys.modules[__name__])
            elif args.use_install:
                require_ready(root, files, profile, recheck=True, verify_bytes=True)
            elif args.migrate_from:
                import native_migrate
                native_migrate.import_install(root, args.migrate_from, files, args.game,
                                              args.install_hd_textures, sys.modules[__name__])
            elif args.prepare:
                prepare(root, files, args.game, profile, args.install_hd_textures)
            elif args.verify or language:
                require_ready(root, files, profile, recheck=True)
                if args.verify:
                    print("progress 1 Ready to play", flush=True)
                    return 0
                import native_languages
                native_languages.change(root, SUPPORT, args)
            else:
                os.set_inheritable(lock, True)
                os.environ["DARKWATCH_DATA_LOCK_FD"] = str(lock)
                play(root, files, options, profile)
            if target:
                remember_directory(root)
        return 0
    except WrongInput as error:
        print(f"wrong-input {error.field} {error}", flush=True)
    except (OSError, ValueError) as error:
        print("Darkwatch setup/play failed: " + " ".join(str(error).split()), file=sys.stderr, flush=True)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
