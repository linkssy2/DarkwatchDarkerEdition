"""Reconcile the optional text ZIP, editable Russian source and original Xbox tables."""
import hashlib
import json
from pathlib import Path
import struct
import unittest
import zipfile

from tools import prepare_ru_catalog as ru


ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "game_files/packfile.pck"


class RussianCatalogTests(unittest.TestCase):
    def setUp(self):
        self.entries = json.loads((ROOT / "tools/russian-translation.json").read_text("utf8"))
        with zipfile.ZipFile(ROOT / "launcher/russian-text.zip") as archive:
            self.assertEqual(archive.namelist(), ["language_text.bin"])
            self.raw = archive.read("language_text.bin")

    def test_every_entry_matches_the_editable_translation(self):
        catalog = json.loads((ROOT / "launcher/russian-catalog.json").read_bytes())
        self.assertEqual(catalog["language"], "ru")
        archive = (ROOT / "launcher/russian-text.zip").read_bytes()
        self.assertEqual(catalog["download"], {
            "asset_url": ru.PACK_URL, "asset_size": len(archive),
            "asset_digest": "sha256:" + hashlib.sha256(archive).hexdigest()})
        self.assertEqual(catalog["files"], {"language_text.bin": {
            "sha256": hashlib.sha256(self.raw).hexdigest(), "size": len(self.raw)}})
        self.assertEqual(struct.unpack_from("<8sI", self.raw), (b"DWES0003", 2813))
        self.assertEqual(len(self.entries), 2813)
        chars = ru.alphabet()
        seen = set()
        pos = 12
        for _ in range(2813):
            identity, size = struct.unpack_from("<QI", self.raw, pos)
            pos += 12
            code = f"{identity:016x}"
            self.assertNotIn(code, seen)
            seen.add(code)
            value = self.entries[code]
            self.assertTrue(value.strip() and 0 < size < 4096)
            self.assertNotRegex(value, r"\^[a-zA-Z0-9_]+[,.:!?]")
            self.assertEqual(self.raw[pos:pos+size], bytes(chars.get(c, ord(c)) for c in value), code)
            pos += size
        self.assertEqual(pos, len(self.raw))
        self.assertEqual(seen, self.entries.keys())

    @unittest.skipUnless(PACK.is_file(), "Local game data required for the original lookup table")
    def test_native_contexts_tokens_and_line_breaks(self):
        original = ru.text.tables(PACK.read_bytes())
        self.assertEqual(ru.compile_text(original, self.entries), self.raw)
        lock = next(k for k, v in self.entries.items() if "^Melee^," in v)
        bad = self.entries[lock].replace("^Melee^,", "^Melee,")
        with self.assertRaisesRegex(ValueError, "Changed prompt"):
            ru.compile_text(original, {**self.entries, lock: bad})
        first = next(iter(self.entries))
        self.entries[first] += " ^pcStart"
        with self.assertRaisesRegex(ValueError, "Changed prompt"):
            ru.compile_text(original, self.entries)
