"""Private Linux package policy. Pure checks run without the SDK or game files."""
import hashlib
import io
from pathlib import Path
import sys
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import package_native_linux as package


class NativePackageTests(unittest.TestCase):
    def test_launcher_checks_for_updates_from_the_packaged_version(self):
        native_setup = package.payload.sources()["support/native_setup.py"].read_text(encoding="utf-8")
        self.assertIn(f'PACKAGE_VERSION = "{package.VERSION}"', native_setup)
        self.assertIn(f"Native Linux {package.VERSION}", package.README)

    def test_no_retail_bytes_or_windows_executables(self):
        originals = {hashlib.sha256(b"original").hexdigest()}
        for name, data in (("support/changed.dat", b"original"), ("support/game.bin", b"XBEH"),
                           ("support/page.png", b"MZ"), ("support/default.XBE", b"test"),
                           ("game/tool.exe", b"test"), ("support/add-on.DLL", b"test")):
            with self.subTest(name=name), self.assertRaises(ValueError):
                package.validate_file(name, data, originals)

    def test_archive_names_and_executable_architecture(self):
        elf = b"\x7fELF\x02\x01" + bytes(10) + b"\x03\x00\x3e\x00" + bytes(44)
        package.validate_file("game/darkwatch_xbe", elf, set())
        for name in ("game/extra", "support/tools", "../game/darkwatch_xbe", "/game/darkwatch_xbe",
                     "game/../game/darkwatch_xbe", "game//darkwatch_xbe", "C:\\game\\darkwatch_xbe",
                     "game/darkwatch_xbe\n"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                package.validate_file(name, elf, set())
        for data in (elf[:32], elf.replace(b"\x3e", b"\xb7"), b"#!/bin/sh\nexit 0"):
            with self.assertRaises(ValueError):
                package.validate_file("game/darkwatch_xbe", data, set())

    def test_support_files_pass_the_same_policy(self):
        for name, path in package.payload.sources().items():
            with self.subTest(name=name):
                package.validate_file(name, path.read_bytes(), set())

    def test_embedded_json_library_credit_omits_source_code(self):
        notice = package.json_notice()
        self.assertIn("Niels Lohmann", notice)
        self.assertIn("MIT License", notice)
        self.assertNotIn("#include", notice)

    def test_only_approved_portuguese_zip_is_bundled(self):
        files = package.payload.sources()
        self.assertTrue(files["licenses/tomli.txt"].is_file())
        self.assertEqual([p for p in files if p.endswith(".zip")], ["support/portuguese-text.zip"])
        other = io.BytesIO()
        with zipfile.ZipFile(other, "w") as archive:
            archive.writestr("language_text.bin", b"other language")
        for name in ("support/russian-text.zip", "support/file.dat", "support/portuguese-text.zip"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                package.validate_file(name, other.getvalue(), set())


if __name__ == "__main__":
    unittest.main()
