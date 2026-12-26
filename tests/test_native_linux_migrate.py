"""Exercise native import of standalone 0.9.0 data without game assets."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "launcher")]
from native_linux import native_migrate, native_setup as setup


class NativeMigrationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        self.data = folder / "old standalone" / "GameData"
        self.previous = self.data / "versions" / ("1" * 32)
        self.root = folder / "native"
        self.root.mkdir()
        (self.previous / "assets").mkdir(parents=True)
        self.pointer = self.data / "active.json"
        self.pointer.write_text(json.dumps({"version": self.previous.name}))
        self.record = {"schema_version": 1, "source_mode": "extracted", "content_profile": "original",
                       "disc_sha256": setup.intake.digest_file(ROOT / "launcher/supported-disc.json")}
        self.write_record()
        self.files = [{"path":"default.xbe", "size":4, "sha256":hashlib.sha256(b"test").hexdigest()}]
        (self.previous / "assets/default.xbe").write_bytes(b"test")
        (self.previous / "darkwatch_xbe.exe").write_bytes(b"never execute")
        self.user_data = ["darkwatch_xbe_settings.toml", "hdd/E/UDATA/43430016/1/Profile 1",
                          "hdd/E/UDATA/43430016/1/Profile 1.bak", "hdd2/E/save"]
        for name in self.user_data:
            path = self.previous / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(name.encode())

    def write_record(self):
        (self.previous / "install.json").write_text(json.dumps(self.record))

    def migrate(self, source=None, during=None, image=None):
        def artwork(assets, stage, profile):
            (stage / setup.HD_UI).write_bytes(b"HD")
            if profile == "enhanced":
                (stage / setup.character_preview.NAME).write_bytes(b"preview")
            if during:
                during()
        with contextlib.redirect_stdout(io.StringIO()), patch.object(setup, "SUPPORT", ROOT / "launcher"), \
                patch.object(setup, "prepare_artwork", artwork), patch.object(setup.content_profile, "prepare"):
            native_migrate.import_install(self.root, source or self.data, self.files, image, None, setup)

    @unittest.skipUnless(sys.platform == "linux", "Atomic Linux directory replacement")
    def test_import_preserves_all_slots_and_profile_and_refuses_second_import(self):
        self.record["content_profile"] = "enhanced"
        self.write_record()
        self.migrate(self.data.parent)
        setup.require_ready(self.root, self.files, "enhanced")
        self.assertEqual(setup.installed_profile(self.root, False), "enhanced")
        self.assertFalse((self.root / "darkwatch_xbe.exe").exists())
        for name in self.user_data:
            self.assertEqual((self.root / name).read_bytes(), name.encode())
            self.assertFalse((self.root / name).samefile(self.previous / name))
        with self.assertRaisesRegex(ValueError, "empty"):
            self.migrate()

    @unittest.skipUnless(sys.platform == "linux", "Atomic Linux directory replacement")
    def test_direct_iso_requires_source_and_supports_replacement_input(self):
        self.record["source_mode"] = "iso"
        self.write_record()
        with self.assertRaisesRegex(ValueError, "--game"):
            self.migrate()
        self.migrate(self.previous, image=self.previous / "assets")
        setup.require_ready(self.root, self.files, "original")

    def test_reject_untrusted_pointer_and_mismatched_source(self):
        for value in ("../other", "bad", None):
            self.pointer.write_text(json.dumps({"version": value}))
            with self.assertRaisesRegex(ValueError, "active version"):
                self.migrate()
        self.pointer.write_text(json.dumps({"version": self.previous.name}))
        self.record["disc_sha256"] = "0" * 64
        self.write_record()
        with self.assertRaisesRegex(ValueError, "supported Darkwatch"):
            self.migrate()
        self.assertFalse(list(self.root.iterdir()))

    def test_catalog_from_a_linux_checkout_accepts_shipped_crlf_hash(self):
        catalog = (ROOT / "launcher/supported-disc.json").read_bytes().replace(b"\r\n", b"\n")
        (self.root / "supported-disc.json").write_bytes(catalog)
        self.record["disc_sha256"] = hashlib.sha256(catalog.replace(b"\n", b"\r\n")).hexdigest()
        self.write_record()
        previous, _ = native_migrate._previous(self.previous, self.root)
        self.assertEqual(previous, self.previous)

    def test_changed_save_or_new_destination_aborts_publication(self):
        with self.assertRaisesRegex(ValueError, "changed"):
            self.migrate(during=lambda: (self.previous / self.user_data[0]).write_bytes(b"changed"))
        self.assertFalse(list(self.root.iterdir()))
        existing = self.root / "save"
        with self.assertRaises(OSError):
            self.migrate(during=lambda: existing.write_bytes(b"changed"))
        self.assertEqual(existing.read_bytes(), b"changed")
        self.assertFalse((self.root / setup.READY).exists())

    @unittest.skipUnless(sys.platform == "linux", "Linux symbolic links")
    def test_linked_saves_never_read(self):
        (self.previous / "hdd/external").symlink_to(self.root, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "Linked"):
            self.migrate()
        self.assertFalse(list(self.root.iterdir()))


if __name__ == "__main__":
    unittest.main()
