"""Check the native guest translation gate with synthetic inputs."""
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_native_linux as build


class NativeBuildTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory(prefix="native inputs ")
        self.addCleanup(work.cleanup)
        self.root = Path(work.name).resolve()

        def record(name, text="fixture"):
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
            return dict(path=name, size=path.stat().st_size, sha256=build.digest(path))

        xbe = record("game_files/default.xbe")
        config = record("xbexbe/config/game.toml")
        catalog = record("launcher/character-catalog.json")
        record("xbexbe/src/common/character_runtime_data.h", "// Character catalog SHA256: " + catalog["sha256"])
        files = [record("xbexbe/generated/game/" + name) for name in
                 ("image_symbols.h", "x86_func_mapping.cpp", "x86_recomp.0.cpp", "x86_recomp_shared.h")]
        canonical = "".join(f"{r['path']}\0{r['sha256']}\n" for r in files)
        tree = dict(file_count=len(files), files=files, tree_sha256=hashlib.sha256(canonical.encode()).hexdigest())
        self.pin = dict(title_id="0x1", commit="a" * 40, xbe_sha256=xbe["sha256"])
        self.manifest = dict(schema_version=1, private_online=False, online_enabled=True,
                             xbe=xbe, xbe_build_input=xbe, project_config=config, generated_sources=tree,
                             toolchain=dict(configured_pin=self.pin, checkout_revision=self.pin["commit"]))
        self.image = dict(path="../game_files/default.xbe", out="generated/game", title=1, partitions=1)

    def verify(self):
        build.verify_translation(self.root, self.manifest, self.pin, self.image)

    def test_receipt_includes_platform_sources_and_omits_build_output(self):
        inputs = build.native_inputs(ROOT)
        for name in ("scripts/build_native_linux.py", "xbexbe/linux/launcher.cpp",
                     "xbexbe/linux/CMakeLists.txt", "xbexbe/linux/main.cpp",
                     "patches/xbexbe-linux.patch", "tests/linux_host.cmake"):
            self.assertEqual(inputs[name], hashlib.sha256((ROOT / name).read_bytes()).hexdigest())
        self.assertFalse(any(path.startswith(("build/", "xbexbe/generated/", "game_files/"))
                             for path in inputs))

    def test_matches_release_translation(self):
        self.verify()
        for path in ("game_files/default.xbe", "xbexbe/config/game.toml",
                     "xbexbe/generated/game/x86_recomp.0.cpp", "launcher/character-catalog.json"):
            with self.subTest(path=path):
                source = self.root / path
                source.write_text("changed")
                with self.assertRaises(ValueError):
                    self.verify()
                source.write_text("fixture")

    def test_unexpected_input_or_private_mode_rejected(self):
        for field, value in (("private_online", True), ("online_enabled", False)):
            with self.subTest(field=field), patch.dict(self.manifest, {field: value}), self.assertRaises(ValueError):
                self.verify()
        (self.root / "xbexbe/generated/game/unexpected.h").touch()
        with self.assertRaisesRegex(ValueError, "file count"):
            self.verify()

    def test_bootstrap_preserves_existing_files_and_requires_pin(self):
        with patch.object(build.subprocess, "run") as run:
            with self.assertRaisesRegex(ValueError, "existing"):
                build.bootstrap(self.root, "a/b", "a" * 40)
            with self.assertRaisesRegex(ValueError, "full commit"):
                build.bootstrap(self.root / "missing", "a/b", "main")
            run.assert_not_called()
        self.verify()
