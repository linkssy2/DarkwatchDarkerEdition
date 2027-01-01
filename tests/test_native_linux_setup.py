"""Native ISO intake and launch contracts. No game process is started."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "launcher"), str(ROOT / "third_party/tomli-linux/src")]
from native_linux import native_setup as setup, payload


class NativeSetupTests(unittest.TestCase):
    def test_check_updates_selects_appimage_without_game_or_data_directory(self):
        page = "https://gitlab.com/linkssy4/darkwatch-darker-edition/-/releases/v1.0.0"
        for status in ("available", "current", "unavailable"):
            response = dict(status=status, message=status, release_url=page)
            with self.subTest(status=status), patch.dict(os.environ, {}, clear=True), \
                    patch("release_check.check", return_value=response) as check, \
                    patch.object(setup, "data_directory", side_effect=AssertionError("touched storage")), \
                    contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(setup.main(["--check-updates"]), 0)
                check.assert_called_once_with(setup.PACKAGE_VERSION, "appimage")
                self.assertEqual(output.getvalue().splitlines(), [page, status] if status == "available" else [status])

    def test_managed_check_does_not_contact_gitlab(self):
        for env in ({"RECOMPLAUNCHER": "1"}, {"RECOMPLAUNCHER_DATA": str(self.root)}):
            with self.subTest(env=env), patch.dict(os.environ, env, clear=True), \
                    patch("release_check.check") as check, contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(setup.main(["--check-updates"]), 0)
                check.assert_not_called()
                self.assertIn("RecompLauncher", output.getvalue())

    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="native setup ")
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name)
        self.root = self.base / "Managed data" / setup.MANAGED
        self.root.mkdir(parents=True)
        self.image = self.base / "Disc image.iso"
        self.blob = b"synthetic test payload"
        self.files = [dict(path="default.xbe", size=len(self.blob), sha256=hashlib.sha256(self.blob).hexdigest())]
        self.disc()

    def disc(self, offset=0, data=None, name=b"DEFAULT.XBE"):
        sector = setup.intake.SECTOR_SIZE
        descriptor = bytearray(sector)
        descriptor[:20] = descriptor[-20:] = setup.intake.MAGIC
        struct.pack_into("<II", descriptor, 20, 40, 14 + len(name))
        with self.image.open("wb") as stream:
            stream.seek(offset + 0x10000)
            stream.write(descriptor)
            stream.seek(offset + 40 * sector)
            stream.write(struct.pack("<HHIIBB", 0, 0, 41, len(self.blob), 32, len(name)) + name)
            stream.seek(offset + 41 * sector)
            stream.write(self.blob if data is None else data)

    def prepare(self, image=None):
        with contextlib.redirect_stdout(io.StringIO()) as progress, patch.object(setup.content_profile, "prepare"), \
                patch.object(setup, "prepare_artwork", lambda assets, stage, profile:
                             (stage / setup.HD_UI).write_bytes(b"test artwork")):
            setup.prepare(self.root, self.files, image, "original")
        return progress.getvalue()

    def test_prepare_again_without_source_preserves_saves_and_launches_in_data_directory(self):
        save = self.root / "hdd/E/UDATA/43430016/save.bin"
        save.parent.mkdir(parents=True)
        save.write_bytes(b"save")
        settings = self.root / "darkwatch_xbe_settings.toml"
        settings.write_bytes(b"vsync = true")
        self.assertIn("progress 1 Ready", self.prepare(self.image))
        self.assertEqual((self.root / "assets/default.xbe").read_bytes(), self.blob)
        self.image.unlink()
        self.assertIn("progress 1 Already built", self.prepare())
        self.assertEqual(save.read_bytes(), b"save")
        self.assertEqual(settings.read_bytes(), b"vsync = true")
        with patch.object(os, "chdir") as chdir, patch.object(os, "execv") as launch:
            setup.play(self.root, self.files, ["--option", "a b"], "original")
        game = setup.SUPPORT.parent / "game/darkwatch_xbe"
        chdir.assert_called_once_with(self.root)
        launch.assert_called_once_with(game, [str(game), "--option", "a b"])

    def test_bad_iso_fails_before_replacing_any_data_and_retry_preserves_prior_assets(self):
        old = self.root / "assets/previous"
        old.parent.mkdir()
        old.write_bytes(b"important")
        marker = self.root / setup.READY
        marker.write_bytes(b"stale")
        for bad in (dict(data=b"x" * len(self.blob)), dict(data=b"x"), dict(name=b"../bad")):
            self.disc(**bad)
            with self.assertRaises(setup.WrongInput):
                self.prepare(self.image)
            self.assertEqual(old.read_bytes(), b"important")
            self.assertFalse(marker.exists())
            self.assertFalse(list(self.root.glob(".setup-*")))
        self.disc()
        self.prepare(self.image)
        self.assertEqual(next(self.root.glob("preserved-*/assets/previous")).read_bytes(), b"important")

    def test_failed_repair_keeps_the_installed_character_choice(self):
        self.prepare(self.image)
        with patch.object(setup, "prepare_artwork", side_effect=ValueError("repair failed")), \
                contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(ValueError, "repair failed"):
            setup.prepare(self.root, self.files, None, "original")
        self.assertFalse((self.root / setup.READY).exists())
        self.assertEqual(setup.installed_profile(self.root, True), "original")
        self.assertIn("Already built", self.prepare())

    def test_changed_content_and_failed_conversion_refuse_play(self):
        with patch.object(setup.content_profile, "prepare", side_effect=ValueError("conversion")), \
                contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(ValueError, "conversion"):
            setup.prepare(self.root, self.files, self.image, "original")
        self.assertFalse((self.root / setup.READY).exists())
        self.prepare(self.image)
        path = self.root / "assets/default.xbe"
        path.chmod(0o600)
        path.write_bytes(b"x" * len(self.blob))
        with patch.object(os, "execv") as launch, self.assertRaisesRegex(ValueError, "setup again"):
            setup.play(self.root, self.files, [], "original")
        launch.assert_not_called()
        with self.assertRaises(setup.WrongInput):
            self.prepare()

    def test_artwork_failure_preserves_the_old_game(self):
        old = self.root / "assets/previous"
        old.parent.mkdir()
        old.write_bytes(b"keep")
        with patch.object(setup.content_profile, "prepare"), contextlib.redirect_stdout(io.StringIO()), \
                patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 1, "", "bad PNG")), \
                self.assertRaisesRegex(ValueError, "bad PNG"):
            setup.prepare(self.root, self.files, self.image, "original")
        self.assertEqual(old.read_bytes(), b"keep")
        self.assertFalse((self.root / setup.READY).exists())

    def test_extracted_game_folder_accepts_mixed_case_and_ignores_unrelated_files(self):
        folder = self.base / "Original Xbox"
        folder.mkdir()
        (folder / "DEFAULT.XBE").write_bytes(self.blob)
        (folder / "ignore").write_bytes(b"unrelated")
        self.prepare(folder)
        self.assertEqual([path.name for path in (self.root / "assets").iterdir()], ["default.xbe"])
        self.assertEqual((self.root / "assets/default.xbe").read_bytes(), self.blob)
        self.assertEqual((folder / "DEFAULT.XBE").read_bytes(), self.blob)
        (folder / "DEFAULT.XBE").write_bytes(b"")
        with self.assertRaises(setup.WrongInput):
            setup.extract(folder, self.base / "check", self.files)

    def test_failed_readback_cannot_mark_an_install_ready(self):
        def corrupt(assets, *args, **kwargs):
            (assets / "default.xbe").write_bytes(b"x" * len(self.blob))
        with patch.object(setup.content_profile, "prepare", corrupt), contextlib.redirect_stdout(io.StringIO()), \
                self.assertRaisesRegex(ValueError, "Prepared file verification failed"):
            setup.prepare(self.root, self.files, self.image, "original")
        self.assertFalse((self.root / setup.READY).exists())

    def test_optional_gameplay_pack_reports_the_right_input(self):
        texture = b"DWGAME02" + struct.pack("<4IQ", 1, 1, 1, 4, 1) + b"RGBA12345678"
        name = "gameplay-hd/example.dwt"
        catalog = json.dumps(dict(schema_version=1, kind="darkwatch-gameplay-hd", version="1",
                                  texture_catalog_sha256="1" * 64, files=[dict(path=name, size=len(texture),
                                  sha256=hashlib.sha256(texture).hexdigest())]))
        (self.base / "gameplay-hd-catalog.json").write_text(catalog)
        archive = self.base / "textures.zip"
        with patch.object(setup, "SUPPORT", self.base), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(setup.WrongInput) as raised:
                setup.prepare_textures(self.root, archive)
            self.assertEqual(raised.exception.field, "hd_textures")
            with zipfile.ZipFile(archive, "w") as output:
                output.writestr("pack.json", catalog)
                output.writestr(name, texture)
            setup.prepare_textures(self.root, archive)
            archive.unlink()
            setup.prepare_textures(self.root, archive)
            self.assertEqual((self.root / name).read_bytes(), texture)

    @unittest.skipUnless(sys.version_info >= (3, 11), "tomllib")
    def test_hd_artwork_matches_windows_manifest(self):
        import package
        self.assertEqual({name.replace("support/", "payload/"): path for name, path in payload.sources().items()
                          if name.startswith("support/hd_ui/")}, package.hd_sources())

    def test_manifest_and_existing_profile(self):
        sources = payload.sources()
        self.assertTrue(all(path.is_file() for path in sources.values()))
        self.assertIn("support/managed_saves.py", sources)
        manifest = json.loads(sources["recomplauncher.json"].read_text())
        self.assertEqual(manifest["start"]["program"], manifest["prepare"]["program"])
        self.assertNotIn("repo", manifest)
        self.assertEqual(manifest["start"]["args"], ["--play"])
        self.assertEqual(manifest["start"]["opens"], "game")
        self.assertIn("--game={input:game}", manifest["prepare"]["args"])
        self.assertIn({"type": "folder"}, manifest["inputs"][0]["formats"])
        self.assertIn("--install-hd-textures={input:hd_textures}", manifest["prepare"]["args"])
        self.assertTrue(manifest["inputs"][1]["optional"])
        self.assertFalse(manifest["prepare"]["options"][0]["default"])
        self.assertTrue(manifest["prepare"]["keeps_copy"])
        self.assertIn("{data}/" + setup.MANAGED + "/" + setup.READY, manifest["prepare"]["done"])
        windows = json.loads((ROOT / "launcher/recomplauncher.json").read_text())
        for key in ("saves", "config", "settings"):
            self.assertEqual(manifest[key], windows[key])
        (self.root / "install.json").write_text('{"content_profile":"enhanced"}')
        self.assertEqual(setup.installed_profile(self.root, False), "enhanced")
        with patch.dict(os.environ, {"RECOMPLAUNCHER": "1", "RECOMPLAUNCHER_DATA": "relative"}):
            with self.assertRaisesRegex(ValueError, "absolute"):
                setup.data_directory()
        with patch.dict(os.environ, {"XDG_DATA_HOME": str(self.base)}, clear=True):
            self.assertEqual(setup.data_directory(), self.base / "darkwatch-darker-edition")

    @unittest.skipUnless(sys.platform == "linux", "Linux filesystem and launcher")
    def test_full_disc_and_symlink_refusal(self):
        self.disc(0x18300000)
        self.prepare(self.image)
        outside = self.base / "outside"
        outside.write_bytes(b"sensitive")
        marker = self.root / setup.READY
        marker.unlink()
        marker.symlink_to(outside)
        with self.assertRaises(setup.intake.IntakeError):
            self.prepare()
        self.assertEqual(outside.read_bytes(), b"sensitive")

    @contextlib.contextmanager
    def standalone(self):
        (self.base / "supported-disc.json").write_text(json.dumps({"files": self.files}))
        with patch.dict(os.environ, {"XDG_DATA_HOME": str(self.base)}, clear=True), \
                patch.object(setup, "SUPPORT", self.base), patch.object(setup.content_profile, "prepare"), \
                patch.object(setup, "prepare_artwork", lambda assets, stage, profile:
                             (stage / setup.HD_UI).write_bytes(b"test artwork")), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as log:
            yield log

    @unittest.skipUnless(sys.platform == "linux", "Linux launcher")
    def test_install_location_fresh_relaunch_unplug_reconnect_and_managed_isolation(self):
        card = self.base / "Deck SD"
        card.mkdir()
        target = card / "New game"
        with self.standalone() as log:
            self.assertEqual(setup.main(["--prepare", "--game", str(self.image), "--install-dir", str(target)]), 0)
            self.assertFalse(setup.default_directory().exists())
            self.assertEqual(setup.data_directory(), target)
            self.image.unlink()
            with patch.object(os, "execv", side_effect=SystemExit) as launch, patch.object(os, "chdir") as chdir:
                with self.assertRaises(SystemExit):
                    setup.main([])
                self.assertEqual(launch.call_args.args[1][2:], [str(target), str(setup.default_directory()), "ready", "original"])
                with self.assertRaises(SystemExit):
                    setup.main(["--play"])
                chdir.assert_called_once_with(target)
                offline = card.rename(self.base / "removed")
                self.assertEqual(setup.main(["--play"]), 1)
                with self.assertRaises(SystemExit):
                    setup.main([])
                self.assertEqual(launch.call_args.args[1][2:5], [str(target), str(setup.default_directory()), "storage-error"])
                self.assertFalse(card.exists())
                self.assertFalse(setup.default_directory().exists())
                offline.rename(card)
            self.assertEqual(setup.main(["--use-install", str(target)]), 0)
            with patch.dict(os.environ, {"RECOMPLAUNCHER_DATA": str(self.base / "Managed data")}):
                self.assertEqual(setup.data_directory(), self.root)
                self.assertEqual(setup.main(["--use-install", str(target)]), 1)
                self.assertIn("RecompLauncher", log.getvalue())
            self.assertEqual(setup.data_directory(), target)

    @unittest.skipUnless(sys.platform == "linux", "Linux launcher")
    def test_previous_install_import_keeps_enhanced_profile_in_selected_folder(self):
        with self.standalone():
            version = "a" * 32
            old = self.base / "Proton" / "GameData"
            previous = old / "versions" / version
            (previous / "assets").mkdir(parents=True)
            (previous / "assets/default.xbe").write_bytes(self.blob)
            (previous / "hdd").mkdir()
            (previous / "hdd/save").write_bytes(b"proton save")
            (old / "active.json").write_text(json.dumps({"version": version}))
            (previous / "install.json").write_text(json.dumps(dict(
                schema_version=1, source_mode="extracted", content_profile="enhanced",
                disc_sha256=setup.intake.digest_file(self.base / "supported-disc.json"))))
            def artwork(assets, stage, profile):
                (stage / setup.HD_UI).write_bytes(b"HD")
                (stage / setup.character_preview.NAME).write_bytes(b"previews")
            target = self.base / "SD install"
            with patch.object(setup, "prepare_artwork", artwork):
                self.assertEqual(setup.main(["--prepare", "--migrate-from", str(old), "--install-dir", str(target)]), 0)
            self.assertEqual(setup.data_directory(), target)
            setup.require_ready(target, self.files, "enhanced")
            self.assertEqual((target / "hdd/save").read_bytes(), b"proton save")
            self.assertFalse((target / "hdd/save").samefile(previous / "hdd/save"))

    @unittest.skipUnless(sys.platform == "linux", "Linux launcher")
    def test_copy_preserves_saves_settings_and_addons_and_can_switch_back(self):
        with self.standalone():
            original = self.root = setup.default_directory()
            original.mkdir()
            self.prepare(self.image)
            self.image.unlink()
            extra = ("hdd/E/slot1", "hdd2/E/slot2", "darkwatch_xbe_settings.toml", "lang/ru.bin", ".hidden")
            for name in extra:
                (original / name).parent.mkdir(exist_ok=True, parents=True)
                (original / name).write_bytes(name.encode())
            card = self.base / "Deck SD"
            self.assertEqual(setup.main(["--copy-install", str(card), "--copy-source", str(original)]), 0)
            self.assertEqual(setup.data_directory(), card)
            setup.require_ready(card, self.files, "original")
            for name in extra:
                for root in (original, card):
                    self.assertEqual((root / name).read_bytes(), name.encode())
            (card / extra[0]).write_bytes(b"new save")
            self.assertEqual((original / extra[0]).read_bytes(), extra[0].encode())
            self.assertEqual(setup.main(["--use-install", str(original)]), 0)
            self.assertFalse(setup.location_file().exists())
            self.assertEqual(setup.data_directory(), original)

    @unittest.skipUnless(sys.platform == "linux", "Linux launcher and flock")
    def test_location_errors_never_switch_or_overwrite(self):
        with self.standalone() as log:
            self.prepare(self.image)
            self.assertEqual(setup.main(["--use-install", str(self.root)]), 0)
            pointer = setup.location_file().read_bytes()
            bad = self.base / "bad"
            bad.mkdir()
            old = bad / "keep"
            old.write_bytes(b"keep")
            empty = self.base / "empty"
            empty.mkdir()
            for dest in (empty, self.base / "unprepared"):
                self.assertEqual(setup.main(["--use-install", str(dest)]), 1)
                self.assertIn("No installed game here", log.getvalue())
            self.assertFalse((self.base / "unprepared").exists())
            for dest in (bad, self.root / "copy", Path("relative"), self.base / "missing" / "folder"):
                self.assertEqual(setup.main(["--prepare", "--game", str(self.image), "--install-dir", str(dest)]), 1)
                self.assertEqual(setup.main(["--copy-install", str(dest)]), 1)
            self.assertEqual(setup.main(["--prepare", "--game", str(old), "--install-dir", str(empty)]), 1)
            self.assertFalse(any(empty.iterdir()))
            with setup.data_lock(self.root):
                self.assertEqual(setup.main(["--copy-install", str(empty)]), 1)
            with setup.data_lock(empty):
                self.assertEqual(setup.main(["--copy-install", str(empty)]), 1)
            with patch("shutil.disk_usage") as usage:
                usage.return_value.free = 0
                self.assertEqual(setup.main(["--copy-install", str(empty)]), 1)
                self.assertIn("Free at least", log.getvalue())
            with patch("shutil.copy2", side_effect=OSError("Write interrupted")):
                self.assertEqual(setup.main(["--copy-install", str(empty)]), 1)
                self.assertIn("Write interrupted", log.getvalue())
            self.assertFalse(list(self.base.glob(".darkwatch-copy-*")))
            (self.root / "bad-link").symlink_to(bad)
            self.assertEqual(setup.main(["--copy-install", str(empty)]), 1)
            self.assertFalse(any(empty.iterdir()))
            self.assertEqual(old.read_bytes(), b"keep")
            self.assertEqual(setup.location_file().read_bytes(), pointer)
            self.assertEqual(setup.data_directory(), self.root)

    @unittest.skipUnless(sys.platform == "linux", "Linux launcher")
    def test_missing_or_unsafe_install_metadata_opens_location_recovery(self):
        with self.standalone(), patch.object(os, "execv", side_effect=SystemExit) as show:
            self.prepare(self.image)
            self.assertEqual(setup.main(["--use-install", str(self.root)]), 0)
            marker = self.root / setup.READY
            saved = marker.rename(self.base / "marker")
            marker.symlink_to(saved)
            with self.assertRaises(SystemExit):
                setup.main([])
            self.assertEqual(show.call_args.args[1][-2], "storage-error")
            marker.unlink()
            (self.root / setup.PROFILE).unlink()
            with self.assertRaises(SystemExit):
                setup.main([])
            self.assertEqual(show.call_args.args[1][-2], "storage-error")
            self.assertFalse(setup.default_directory().exists())

    @unittest.skipUnless(sys.platform == "linux", "Linux launcher")
    def test_select_existing_checks_content_even_with_matching_metadata(self):
        with self.standalone():
            self.prepare(self.image)
            assets = self.root / "assets"
            file = assets / "default.xbe"
            file.chmod(0o600)
            file.write_bytes(b"x" * len(self.blob))
            (self.root / setup.READY).write_text(json.dumps(dict(
                content_profile="original", files=setup.receipt(assets, self.files))))
            self.assertEqual(setup.main(["--use-install", str(self.root)]), 1)
            self.assertFalse(setup.location_file().exists())

    @unittest.skipUnless(sys.platform == "linux", "Linux symbolic links")
    def test_moved_data_reverified_once_without_disc_or_reinstall(self):
        self.prepare(self.image)
        self.image.unlink()
        (self.base / "supported-disc.json").write_text(json.dumps({"files": self.files}))
        card = self.base / "microSD card" / "Darkwatch"
        shutil.copytree(self.root, card)
        save = card / "hdd/profile"
        save.parent.mkdir()
        save.write_bytes(b"save")
        link = self.base / "darkwatch-darker-edition"
        link.symlink_to(card.relative_to(self.base), target_is_directory=True)
        with patch.dict(os.environ, {"XDG_DATA_HOME": str(self.base)}, clear=True), \
                patch.object(setup, "SUPPORT", self.base), patch.object(os, "execv", side_effect=SystemExit) as launch, \
                patch.object(setup.intake, "digest_file", wraps=setup.intake.digest_file) as digest, \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(setup.data_directory(), card)
            with self.assertRaises(SystemExit):
                setup.main([])
            self.assertEqual(launch.call_args.args[1][-2:], ["verify", "original"])
            digest.assert_not_called()
            self.assertEqual(setup.main(["--verify"]), 0)
            digest.assert_called_once_with(card / "assets/default.xbe")
            with self.assertRaises(SystemExit):
                setup.main([])
            self.assertEqual(launch.call_args.args[1][-2:], ["ready", "original"])
            with patch.object(os, "chdir") as chdir, self.assertRaises(SystemExit):
                setup.main(["--play"])
            chdir.assert_called_once_with(card)
            self.assertEqual(digest.call_count, 1)
        self.assertTrue(link.is_symlink())
        self.assertEqual(save.read_bytes(), b"save")
        self.assertFalse(list(card.glob("preserved-*")))

    @unittest.skipUnless(sys.platform == "linux", "Linux symbolic links")
    def test_moved_data_rejects_broken_root_and_internal_links(self):
        link = self.base / "darkwatch-darker-edition"
        missing = self.base / "removed card"
        with patch.dict(os.environ, {"XDG_DATA_HOME": str(self.base)}, clear=True):
            for bad in (missing, link, self.image):
                link.symlink_to(bad)
                with self.assertRaisesRegex(ValueError, "storage"):
                    setup.data_directory()
                with patch.object(setup, "SUPPORT", ROOT / "launcher"), \
                        patch.object(os, "execv", side_effect=SystemExit) as show, \
                        contextlib.redirect_stderr(io.StringIO()) as log, self.assertRaises(SystemExit):
                    setup.main([])
                self.assertIn(str(link), log.getvalue())
                self.assertEqual(show.call_args.args[1][2:5], [str(link), str(link), "storage-error"])
                link.unlink()
            self.assertFalse(missing.exists())
            self.prepare(self.image)
            link.symlink_to(self.root)
            outside = self.base / "unrelated"
            outside.mkdir()
            for name in ("hdd", "darkwatch_xbe_settings.toml"):
                (self.root / name).symlink_to(outside)
                with self.assertRaises(setup.intake.IntakeError):
                    setup.require_ready(setup.data_directory(), self.files, "original")
                (self.root / name).unlink()
            (self.root / "assets").rename(outside / "files")
            (self.root / "assets").symlink_to(outside / "files")
            with self.assertRaises(setup.intake.IntakeError):
                setup.require_ready(setup.data_directory(), self.files, "original")

    @unittest.skipUnless(sys.platform == "linux", "Linux filesystem and launcher")
    def test_direct_play_after_move_checks_bytes_and_holds_lock_through_alias(self):
        import fcntl
        self.prepare(self.image)
        (self.base / "supported-disc.json").write_text(json.dumps({"files": self.files}))
        base = self.base / "library"
        card = self.base / "SD Card"
        shutil.copytree(self.base / "Managed data", card)
        base.symlink_to(card)
        moved = card / setup.MANAGED
        marker = moved / setup.READY
        before = marker.read_bytes()
        error = io.StringIO()
        with patch.dict(os.environ, {"RECOMPLAUNCHER_DATA": str(base)}, clear=True), \
                patch.object(setup, "SUPPORT", self.base), patch.object(os, "chdir") as chdir, \
                patch.object(os, "execv", side_effect=SystemExit) as launch, \
                contextlib.redirect_stderr(error), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(setup.data_directory(), moved)
            fd = os.open(moved, os.O_RDONLY | os.O_DIRECTORY)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX)
                self.assertEqual(setup.main(["--play"]), 1)
                self.assertIn("Close the running", error.getvalue())
            finally:
                os.close(fd)
            file = moved / "assets/default.xbe"
            file.chmod(0o600)
            file.write_bytes(b"x" * len(self.blob))
            self.assertEqual(setup.main(["--play"]), 1)
            self.assertEqual(marker.read_bytes(), before)
            launch.assert_not_called()
            file.write_bytes(self.blob)
            def changed_during_check(path):
                path.write_bytes(b"x" * len(self.blob))
                return self.files[0]["sha256"]
            with patch.object(setup.intake, "digest_file", changed_during_check):
                self.assertEqual(setup.main(["--verify"]), 1)
            self.assertIn("changed during verification", error.getvalue())
            self.assertEqual(marker.read_bytes(), before)
            file.write_bytes(self.blob)
            with self.assertRaises(SystemExit):
                setup.main(["--play"])
            chdir.assert_called_once_with(moved)
            self.assertNotEqual(marker.read_bytes(), before)
            self.assertFalse(list(moved.glob(".verify-*")))

    @unittest.skipUnless(sys.platform == "linux", "Native launcher and flock")
    def test_desktop_uses_native_setup_and_managed_install_skips_it(self):
        support = self.base / "support"
        support.mkdir()
        shutil.copyfile(ROOT / "launcher/supported-disc.json", support / "supported-disc.json")
        worker = patch.object(setup, "SUPPORT", support)
        worker.start()
        self.addCleanup(worker.stop)
        with patch.object(os, "execv", side_effect=SystemExit) as execute, \
                patch.dict(os.environ, {"XDG_DATA_HOME": str(self.base)}, clear=True), \
                self.assertRaises(SystemExit):
            setup.main([])
        launcher = setup.SUPPORT.parent / "game/darkwatch_launcher"
        default = str(self.base / setup.DATA_NAME)
        execute.assert_called_once_with(launcher, [str(launcher), str(setup.SUPPORT.parent), default, default, "new", "original"])
        restored = self.root / "hdd/E/E/UDATA/43430016/save.bin"
        restored.parent.mkdir(parents=True)
        restored.write_bytes(b"restored")
        with patch.object(setup, "play") as play, patch.dict(os.environ, {
                "RECOMPLAUNCHER": "1", "RECOMPLAUNCHER_DATA": str(self.base / "Managed data")}):
            self.assertEqual(setup.main([]), 0)
            self.assertEqual(play.call_args.args[0], self.root)
            self.assertEqual((self.root / "hdd/E/UDATA/43430016/save.bin").read_bytes(), b"restored")

    @unittest.skipUnless(sys.platform == "linux", "Native launcher and flock")
    def test_russian_offline_files_and_download_share_the_verified_install(self):
        import language_pack
        import release_download
        self.prepare(self.image)
        (self.base / "supported-disc.json").write_text(json.dumps({"files": self.files}))
        catalog = ROOT / "launcher/russian-catalog.json"
        shutil.copyfile(catalog, self.base / catalog.name)
        archive = self.base / "Русский перевод.zip"
        shutil.copyfile(ROOT / "launcher/russian-text.zip", archive)
        loose = self.base / "language_text.bin"
        with zipfile.ZipFile(archive) as bundle:
            expected = bundle.read(loose.name)
        loose.write_bytes(expected)
        installed = self.root / "language/ru" / loose.name
        with patch.object(setup, "SUPPORT", self.base), patch.dict(os.environ, {
                "RECOMPLAUNCHER_DATA": str(self.base / "Managed data")}), \
                patch.object(release_download, "download") as download, \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            for options in (["--install-russian", str(archive)], ["--install-russian=" + str(loose)]):
                installed.unlink(missing_ok=True)
                self.assertEqual(setup.main(options), 0)
                self.assertEqual(installed.read_bytes(), expected)
                self.assertEqual(language_pack.selected(self.root), "ru")
                self.assertEqual(setup.main(["--set-language", "en"]), 0)
            loose.write_bytes(b"incompatible")
            self.assertEqual(setup.main(["--install-russian", str(loose)]), 1)
            self.assertEqual(language_pack.selected(self.root), "en")
            self.assertEqual(installed.read_bytes(), expected)
            self.assertEqual(setup.main(["--install-russian"]), 0)
            download.assert_not_called()
            installed.unlink()
            download.side_effect = lambda spec, path, *args: shutil.copyfile(archive, path)
            self.assertEqual(setup.main(["--install-russian"]), 0)
            download.assert_called_once()
            self.assertEqual(installed.read_bytes(), expected)
            self.assertEqual(language_pack.selected(self.root), "ru")

    @unittest.skipUnless(sys.platform == "linux", "Native launcher and flock")
    def test_play_passes_only_the_current_data_lock(self):
        import fcntl
        with patch.dict(os.environ, {"RECOMPLAUNCHER": "1", "RECOMPLAUNCHER_DATA": str(self.base / "Managed data")}):
            def check_lock(root, *args):
                fd = int(os.environ["DARKWATCH_DATA_LOCK_FD"])
                self.assertTrue(os.get_inheritable(fd))
                self.assertTrue(os.path.samestat(os.fstat(fd), root.stat()))
                other = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    with self.assertRaises(BlockingIOError):
                        fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
                finally:
                    os.close(other)
            with patch.object(setup, "play", side_effect=check_lock), \
                    patch.object(setup, "SUPPORT", ROOT / "launcher"):
                self.assertEqual(setup.main(["--play"]), 0)

    @unittest.skipUnless(sys.platform == "linux", "Native launcher and flock")
    def test_unpacked_apprun_wrong_input_and_lock(self):
        import fcntl
        app = self.base / "Darkwatch Linux"
        for name, source in payload.sources().items():
            (app / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, app / name)
        (app / "Darkwatch.sh").chmod(0o755)
        script = app / "AppRun"
        script.symlink_to("Darkwatch.sh")
        env = dict(PATH=os.environ["PATH"], RECOMPLAUNCHER="1", RECOMPLAUNCHER_DATA=str(self.base / "Managed data"))
        def invoke():
            return subprocess.run([script, "--prepare", "--game=" + str(self.image)], cwd=self.base,
                                  env=env, capture_output=True, text=True, timeout=15)
        result = invoke()
        self.assertEqual(result.returncode, 1, result)
        self.assertIn("wrong-input game ", result.stdout, result)
        lock = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, lock)
        fcntl.flock(lock, fcntl.LOCK_EX)
        result = invoke()
        self.assertEqual(result.returncode, 1)
        self.assertIn("Close the running", result.stderr)
        self.assertFalse((self.root / setup.READY).exists())


if __name__ == "__main__":
    unittest.main()
