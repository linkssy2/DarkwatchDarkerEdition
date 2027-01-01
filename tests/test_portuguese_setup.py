"""Bundled and downloaded translations use the launcher transaction without replacing disc data."""
import http.client
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import test_launcher_setup as fixture
from test_release_check import COMMIT, REPO
from test_release_download import Response

setup = fixture.setup
language_pack = fixture.language_pack


class PortugueseSetupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.LauncherSetupTests.setUpClass()

    @classmethod
    def tearDownClass(cls):
        fixture.LauncherSetupTests.tearDownClass()

    def setUp(self):
        self.fixture = fixture.LauncherSetupTests(methodName="runTest")
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()
        f = self.fixture
        self.pt = {"language_text.bin": b"DWES0003 Portuguese context fixture"}
        self.ru = {"language_text.bin": b"DWES0003 Russian context fixture"}
        self.es = {"language_text.bin": b"DWES0003 Spanish context fixture",
                   "assets/audioDlg.pck": b"verified Spanish dialogue fixture",
                   "assets/Movies1.pck": b"verified Spanish movie fixture"}
        self.archive = f.root / "Russian translation.zip"
        f.voice_bundle(self.archive, self.ru)
        self.body = self.archive.read_bytes()
        self.url = (f"{REPO}/-/raw/{COMMIT}/v0.9.2/"
                    "Darkwatch-Darker-Edition-0.9.2-Russian-Translation.zip?inline=false")
        transport = patch("urllib.request.build_opener")
        self.request = transport.start().return_value.open
        self.addCleanup(transport.stop)
        self.request.side_effect = lambda *args, **kwargs: Response(self.body, self.url)
        for locale, name, resources in (("pt-BR", "portuguese", self.pt), ("ru", "russian", self.ru), ("es", "ps2-spanish", self.es)):
            catalog = dict(schema_version=1, language=locale, files={
                path: dict(size=len(data), sha256=fixture.sha(data)) for path, data in resources.items()})
            if locale == "ru":
                catalog["download"] = dict(asset_url=self.url, asset_size=len(self.body),
                                           asset_digest="sha256:" + fixture.sha(self.body))
            (f.payload / (name + "-catalog.json")).write_text(json.dumps(catalog), encoding="utf-8")
        f.voice_bundle(f.payload / "portuguese-text.zip", self.pt)
        f.repin()
        f.backend = setup.Setup(f.package, f.install, notify=lambda *args, **kw: None)
        self.current = f.install_disc()

    def install(self, spanish=False):
        f = self.fixture
        if spanish:
            f.install_old_spanish(self.current, self.es)
        f.backend.install_portuguese()
        return f.backend.set_language("pt-BR")

    def test_russian_standalone_install_select_update_and_repair(self):
        f = self.fixture
        self.assertNotIn("ru", language_pack.DISC_LANGUAGES)
        with self.assertRaisesRegex(setup.SetupError, "Install the Russian translation"):
            f.backend.set_language("ru")
        self.request.assert_not_called()
        self.assertFalse((f.payload / "russian-text.zip").exists())
        installed = f.backend.install_russian()
        self.assertEqual(self.request.call_args.args[0].full_url, self.url)
        self.assertFalse(list(f.install.glob(".russian-download-*")))
        self.assertTrue(installed["russian_installed"])
        self.assertFalse(installed["spanish_audio_installed"])
        self.assertEqual(installed["language"], "en")
        self.assertEqual(f.backend.set_language("ru")["language"], "ru")
        for folder in ("hdd", "hdd2"):
            save = self.current / folder / "save.bin"
            save.parent.mkdir(exist_ok=True)
            save.write_bytes(folder.encode())
        fresh = f.install_disc()
        self.assertTrue(f.backend.text_valid(fresh, "ru"))
        self.assertEqual(language_pack.selected(fresh), "ru")
        self.assertFalse((fresh / "language/ru/assets").exists())
        f.update_fixture(fresh)
        self.assertTrue(f.backend.update()["ready"])
        self.assertEqual(language_pack.selected(fresh), "ru")
        self.assertTrue(f.backend.text_valid(fresh, "ru"))
        self.assertTrue(f.backend.play()["ready"])
        for folder in ("hdd", "hdd2"):
            self.assertEqual((fresh / folder / "save.bin").read_bytes(), folder.encode())
        self.assertEqual(f.backend.set_language("en")["language"], "en")
        self.assertEqual(self.request.call_count, 1)

    def test_russian_download_failure_keeps_selected_pack_and_allows_retry(self):
        f = self.fixture
        f.backend.install_russian()
        f.backend.set_language("ru")
        before = f.snapshot(f.install)
        good = self.body
        self.request.side_effect = [Response(good[:-1], self.url), Response(b"X" + good[1:], self.url),
                                    http.client.IncompleteRead(b"partial"), Response(good, self.url)]
        for message in ("failed verification", "failed verification", "Could not download"):
            with self.assertRaisesRegex(setup.SetupError, message):
                f.backend.install_russian()
            self.assertEqual(f.snapshot(f.install), before)
            self.assertFalse(list(f.install.glob(".russian-download-*")))
        self.assertEqual(f.backend.install_russian()["language"], "ru")

    def test_russian_cancellation_and_invalid_text_never_activate(self):
        f = self.fixture
        self.install()
        before = f.snapshot(f.install)
        token = f.root / "cancel"
        f.backend.cancel_file = token
        def cancel_download(event, message, **fields):
            if "Downloading the Russian translation" in message and fields["percent"] == 65:
                token.touch()
        with patch.object(f.backend, "notify", side_effect=cancel_download), self.assertRaises(setup.Cancelled):
            f.backend.install_russian()
        token.unlink()
        row = f.backend.text_catalogs["ru"].files["language_text.bin"]
        with patch.dict(row, sha256="0" * 64), self.assertRaisesRegex(ValueError, "damaged or incompatible"):
            f.backend.install_russian()
        self.assertEqual(f.snapshot(f.install), before)
        self.assertFalse(list(f.install.glob(".russian-download-*")))
        self.assertFalse(list((self.current / "language").glob(".russian-stage-*")))
        self.assertEqual(f.backend.install_russian()["language"], "pt-BR")

    def test_native_russian_handoff_rechecks_zip_without_redownloading(self):
        f = self.fixture
        args = ["--package", str(f.package), "--install-root", str(f.install),
                "--install-russian", "--russian-archive", str(self.archive)]
        for data, code in ((self.body[:-1], 1), (b"X" + self.body[1:], 1), (self.body, 0)):
            self.archive.write_bytes(data)
            with patch("sys.stdout", new=io.StringIO()) as output:
                self.assertEqual(setup.main(args), code)
            result = json.loads(output.getvalue().splitlines()[-1])
            self.assertTrue(result["ready"])
            self.assertEqual(result["russian_installed"], code == 0)
            self.assertEqual(self.archive.read_bytes(), data)
        self.request.assert_not_called()
        self.assertTrue(f.backend.text_valid(self.current, "ru"))

    def test_offline_russian_bin_verified_before_reinstall_or_selection(self):
        f = self.fixture
        self.install()
        source = f.root / "Русский текст" / "language_text.bin"
        source.parent.mkdir()
        data = self.ru[source.name]
        source.write_bytes(data)
        result = f.backend.install_russian(source)
        self.assertEqual(result["language"], "pt-BR")
        self.assertTrue(result["russian_installed"])
        self.assertEqual(source.read_bytes(), data)
        self.assertEqual((self.current / "language/ru" / source.name).read_bytes(), data)
        f.backend.set_language("ru")
        before = f.snapshot(f.install)
        for path, contents in ((source, data[:-1]), (source, b"X" + data[1:]),
                               (self.archive, self.body + b"bad"), (self.archive, data)):
            with self.subTest(name=path.name, size=len(contents)):
                path.write_bytes(contents)
                with self.assertRaisesRegex(ValueError, "official Russian translation"):
                    f.backend.install_russian(path)
                self.assertEqual(f.snapshot(f.install), before)
        source.write_bytes(data)
        self.assertEqual(f.backend.install_russian(source)["language"], "ru")
        self.assertEqual(f.snapshot(f.install), before)
        self.assertFalse(list((self.current / "language").glob(".russian-stage-*")))
        self.request.assert_not_called()

    def test_offline_russian_bin_cancel_and_commit_error_restore_previous_files(self):
        f = self.fixture
        source = f.root / "language_text.bin"
        source.write_bytes(self.ru[source.name])
        target = self.current / "language/ru"
        target.mkdir(parents=True)
        (target / source.name).write_bytes(b"old translation")
        (target / "user.txt").write_text("keep me")
        before = f.snapshot(f.install)
        def cancel(event, message, **fields):
            if message == "Installing Russian resources":
                raise setup.Cancelled("cancelled")
        with patch.object(f.backend, "notify", side_effect=cancel), self.assertRaises(setup.Cancelled):
            f.backend.install_russian(source)
        self.assertEqual(f.snapshot(f.install), before)
        replace = language_pack.os.replace
        def fail_commit(src, dest):
            if dest == target and not src.name.endswith("-previous"):
                raise OSError("simulated rename error")
            return replace(src, dest)
        with patch.object(language_pack.os, "replace", side_effect=fail_commit), self.assertRaisesRegex(OSError, "simulated rename"):
            f.backend.install_russian(source)
        self.assertEqual(f.snapshot(f.install), before)
        self.assertFalse(list(target.parent.glob(".russian-stage-*")))
        self.request.assert_not_called()

    def test_russian_damage_and_optional_spanish_are_independent(self):
        f = self.fixture
        self.install(spanish=True)
        f.iso.unlink()
        f.backend.install_russian()
        f.backend.set_language("ru")
        (self.current / "language/es/assets/Movies1.pck").write_bytes(b"bad")
        self.assertTrue(f.backend.play()["ready"])
        russian = self.current / "language/ru/language_text.bin"
        russian.write_bytes(b"X" * russian.stat().st_size)
        with self.assertRaisesRegex(setup.SetupError, "Russian translation needs repair"):
            f.backend.play()
        self.assertFalse(f.backend.status()["russian_installed"])
        f.backend.install_russian()
        self.assertTrue(f.backend.play()["ready"])
        (self.current / "language/ru/assets").mkdir()
        with self.assertRaisesRegex(setup.SetupError, "Russian translation needs repair"):
            f.backend.play()
        self.assertTrue(f.backend.portuguese_valid(self.current))

    def test_text_only_install_and_launch_without_ps2_or_retained_iso(self):
        f = self.fixture
        f.iso.unlink()
        settings = self.current / setup.SETTINGS
        settings.write_text('[controls]\nsensitivity = 1.7\n', encoding="utf-8")
        before = f.snapshot(self.current / "assets")
        result = self.install()
        self.request.assert_not_called()
        self.assertEqual(result["language"], "pt-BR")
        self.assertTrue(result["portuguese_installed"])
        self.assertFalse(result["spanish_installed"])
        self.assertFalse((self.current / "language/pt-BR/assets").exists())
        self.assertEqual(f.snapshot(self.current / "assets"), before)
        self.assertEqual(setup.tomllib.loads(settings.read_text())['controls']['sensitivity'], 1.7)
        self.assertTrue(f.backend.play()["ready"])
        self.assertTrue((self.current / "worker-ran.txt").is_file())
        self.assertEqual(f.backend.set_language("en")["language"], "en")
        with self.assertRaisesRegex(setup.SetupError, "PS2 ISO import"):
            f.backend.set_language("es")
        self.assertEqual(language_pack.selected(self.current), "en")

    def test_repair_preserves_both_locales_settings_and_separate_saves(self):
        f = self.fixture
        self.install(spanish=True)
        for folder, contents in (("hdd", b"single player progress"), ("hdd2", b"cooperative progress")):
            target = self.current / folder / "save.bin"
            target.parent.mkdir(exist_ok=True)
            target.write_bytes(contents)
        old = f.snapshot(self.current)
        fresh = f.install_disc()
        self.assertNotEqual(fresh, self.current)
        self.assertFalse(self.current.exists())
        self.assertTrue(f.backend.portuguese_valid(fresh))
        self.assertTrue(f.backend.spanish_valid(fresh))
        self.assertEqual(language_pack.selected(fresh), "pt-BR")
        self.assertFalse((fresh / "language/pt-BR/assets").exists())
        for folder in ("hdd", "hdd2"):
            self.assertEqual((fresh / folder / "save.bin").read_bytes(), old[folder + "/save.bin"])
        self.assertEqual(f.backend.set_language("es")["language"], "es")
        self.assertEqual(f.backend.set_language("pt-BR")["language"], "pt-BR")

    def test_corrupt_portuguese_stops_play_and_selection_without_spanish_fallback(self):
        f = self.fixture
        self.install(spanish=True)
        target = self.current / "language/pt-BR/language_text.bin"
        target.write_bytes(b"x" * target.stat().st_size)
        before = f.snapshot(self.current)
        with patch.object(setup.subprocess, "Popen") as process:
            with self.assertRaisesRegex(setup.SetupError, "Portuguese translation needs repair"):
                f.backend.play()
            process.assert_not_called()
        with self.assertRaisesRegex(setup.SetupError, "Install the Portuguese translation"):
            f.backend.set_language("pt-BR")
        self.assertEqual(f.snapshot(self.current), before)
        self.assertEqual(language_pack.selected(self.current), "pt-BR")
        self.assertTrue(f.backend.spanish_valid(self.current))
        f.backend.install_portuguese()
        self.assertTrue(f.backend.portuguese_valid(self.current))

    def test_optional_spanish_media_must_validate_before_portuguese_launch(self):
        f = self.fixture
        self.install(spanish=True)
        self.assertTrue(f.backend.play()["ready"])
        movie = self.current / "language/es/assets/Movies1.pck"
        movie.write_bytes(b"x" * movie.stat().st_size)
        before = f.snapshot(self.current)
        with patch.object(setup.subprocess, "Popen") as process:
            with self.assertRaisesRegex(setup.SetupError, "optional Spanish voices need repair"):
                f.backend.play()
            process.assert_not_called()
        self.assertEqual(f.snapshot(self.current), before)
        self.assertTrue(f.backend.portuguese_valid(self.current))

    def test_failed_package_install_and_running_game_keep_existing_translation(self):
        f = self.fixture
        self.install(spanish=True)
        before = f.snapshot(self.current)
        with patch.object(setup, "game_running", return_value=True):
            with self.assertRaisesRegex(setup.SetupError, "Close Darkwatch"):
                f.backend.install_portuguese()
            with self.assertRaisesRegex(setup.SetupError, "Close Darkwatch"):
                f.backend.set_language("en")
        archive = f.payload / "portuguese-text.zip"
        archive.write_bytes(b"damaged download")
        with self.assertRaises(setup.SetupError):
            f.backend.install_portuguese()
        self.assertEqual(f.snapshot(self.current), before)

    def test_broken_optional_copy_during_repair_keeps_old_data_and_blocks_selected_language(self):
        f = self.fixture
        self.install(spanish=True)
        before = f.snapshot(self.current)
        real_copy = f.backend.copy_file
        def fail_portuguese(source, destination):
            if str(destination).replace("\\", "/").endswith("language/pt-BR/language_text.bin"):
                Path(destination).write_bytes(b"partial")
                raise OSError("fixture Portuguese copy failure")
            return real_copy(source, destination)
        with patch.object(f.backend, "copy_file", side_effect=fail_portuguese):
            fresh = f.install_disc()
        self.assertEqual(f.snapshot(self.current), before)
        self.assertFalse((fresh / "language/pt-BR").exists())
        self.assertTrue(f.backend.spanish_valid(fresh))
        self.assertEqual(language_pack.selected(fresh), "pt-BR")
        with patch.object(setup.subprocess, "Popen") as process:
            with self.assertRaisesRegex(setup.SetupError, "Portuguese translation needs repair"):
                f.backend.play()
            process.assert_not_called()


if __name__ == "__main__":
    unittest.main()
