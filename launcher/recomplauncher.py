"""Managed entry point; run using the packaged Windows Python, also under Proton."""
import argparse
from pathlib import Path
import sys
import time


def package_root(root):
    for candidate in (root, root / "windows"):
        if (candidate / "payload/setup_backend.py").is_file():
            return candidate
    raise ValueError("Extract the complete Darkwatch package before setup.")


def progress(event, message="", **fields):
    text = " ".join(str(message).split())
    if event == "progress":
        percent = max(0., min(1., float(fields.get("percent", 0)) / 100))
        print(f"progress {percent:g} {text}", flush=True)
    elif text:
        print(text, flush=True)


def execute(backend, package, args):
    root = backend.managed_root()
    if root is None:
        raise ValueError("Start this integration through RecompLauncher. Use the normal launcher for standalone play.")
    setup = backend.Setup(package, root, notify=progress)
    backend.require_closed()
    root.mkdir(parents=True, exist_ok=True)
    marker = backend.safe_path(root, "recomplauncher-ready.json")
    with backend.exclusive(root):
        import managed_saves
        managed_saves.recover(backend.safe_path(root, 'versions/' + backend.MANAGED_VERSION + '/hdd'))
        archive = getattr(args, "install_hd_textures", None)
        current = None
        if args.prepare:
            marker.unlink(missing_ok=True)
            current = setup.active()
            if current:
                if setup.needs_update(current):
                    setup.update()
                setup.verify(optional=False, cached=True)
            else:
                if not args.game:
                    raise ValueError("Choose your supported original Xbox Darkwatch ISO to prepare this copy.")
                setup.import_iso(args.game, profile="enhanced" if args.enhanced else "original")
        if archive is not None:
            if not archive.is_absolute() and not archive.is_file():
                archive = Path(__file__).resolve().parent / archive
            # A repeat preparation can reuse a verified pack after downloads are removed.
            reuse = current and not archive.exists() and setup.hd_status(current, full=True)
            if not reuse:
                result = setup.install_hd_textures(archive)
                print(result["message"], flush=True)
            if not args.prepare:
                return 0
        if args.prepare:
            backend.write_json(marker, {"package_sha256": setup.package_sha256})
            print("progress 1 Already built" if current else "progress 1 Ready to play", flush=True)
            return 0
        setup.play()
        # Keep the external launcher/Proton session alive for save backup on exit.
        while backend.game_running():
            time.sleep(1)
        return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--prepare", action="store_true")
    action.add_argument("--play", action="store_true")
    # RecompLauncher appends launch options after its configured --play.
    # Installing an add-on must finish without also starting the game.
    parser.add_argument("--install-hd-textures", type=Path, metavar="FILE")
    parser.add_argument("--game", type=Path)
    parser.add_argument("--enhanced", action="store_true", help="Fresh installs only: expanded characters and animations")
    args = parser.parse_args(argv)
    try:
        package = package_root(Path(__file__).resolve().parent)
        sys.path.insert(0, str(package / "payload"))
        import setup_backend
        return execute(setup_backend, package, args)
    except Exception as error:
        print("Setup/play failed: " + " ".join(str(error).split()), file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
