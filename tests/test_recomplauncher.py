"""Managed setup exercises the real transactional backend with synthetic discs."""
import contextlib
import io
import json
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import test_launcher_setup as fixture
import recomplauncher as adapter


class ManagedSetupTests(unittest.TestCase):
    setUpClass = classmethod(fixture.LauncherSetupTests.setUpClass.__func__)
    tearDownClass = classmethod(fixture.LauncherSetupTests.tearDownClass.__func__)
    repin = fixture.LauncherSetupTests.repin

    def setUp(self):
        fixture.LauncherSetupTests.setUp(self)
        environment = patch.dict(os.environ, {
            'RECOMPLAUNCHER': '1', 'RECOMPLAUNCHER_DATA': str(self.root / 'managed data')})
        environment.start()
        self.addCleanup(environment.stop)
        self.managed = fixture.setup.managed_root()

    def prepare(self, game=None, enhanced=False):
        with contextlib.redirect_stdout(io.StringIO()):
            return adapter.execute(fixture.setup, self.package,
                                   SimpleNamespace(prepare=True, game=game, enhanced=enhanced))

    def current(self):
        return self.managed / 'versions' / fixture.setup.MANAGED_VERSION

    def test_original_default_and_repeat_without_disc(self):
        self.assertEqual(self.prepare(self.iso), 0)
        self.assertEqual(json.loads((self.current() / 'install.json').read_text())['content_profile'], 'original')
        self.iso.unlink()
        self.assertEqual(self.prepare(), 0)
        self.assertTrue((self.managed / 'recomplauncher-ready.json').is_file())
        self.assertFalse(self.install.exists())

    def test_enhanced_and_update_keep_save_and_stable_path(self):
        self.prepare(self.iso, enhanced=True)
        save = self.current() / 'hdd/partition1/save.bin'
        save.parent.mkdir(parents=True, exist_ok=True)
        save.write_bytes(b'player progress')
        self.iso.unlink()
        (self.payload / 'added-release-file.txt').write_text('new release')
        self.repin()
        self.prepare(enhanced=True)
        self.assertEqual(save.read_bytes(), b'player progress')
        self.assertEqual(json.loads((self.current() / 'install.json').read_text())['content_profile'], 'enhanced')

    def test_interrupted_import_retains_restored_save(self):
        save = self.current() / 'hdd/partition1/save.bin'
        save.parent.mkdir(parents=True)
        save.write_bytes(b'restored backup')
        (self.current() / 'incomplete.tmp').write_bytes(b'partial')
        self.prepare(self.iso)
        self.assertEqual(save.read_bytes(), b'restored backup')
        self.assertTrue(list((self.managed / 'preserved-user-data').glob('interrupted-*/incomplete.tmp')))

    def test_failure_does_not_leave_ready_marker(self):
        self.managed.mkdir(parents=True)
        marker = self.managed / 'recomplauncher-ready.json'
        marker.write_text('{}')
        with self.assertRaisesRegex(ValueError, 'ISO'):
            self.prepare()
        self.assertFalse(marker.exists())

    def test_relative_managed_path_rejected(self):
        with patch.dict(os.environ, {'RECOMPLAUNCHER_DATA': '../elsewhere'}):
            with self.assertRaisesRegex(ValueError, 'absolute'):
                fixture.setup.managed_root()

    def test_standalone_ignores_external_data_variable(self):
        with patch.dict(os.environ, {'RECOMPLAUNCHER': '0'}):
            self.assertIsNone(fixture.setup.managed_root())

    def test_manifest_stable_save_paths_and_opt_in(self):
        manifest = json.loads((fixture.ROOT / 'launcher/recomplauncher.json').read_text())
        self.assertFalse(manifest['prepare']['options'][0]['default'])
        for name in manifest['saves']:
            self.assertIn(fixture.setup.MANAGED_VERSION, name)
        self.assertEqual(manifest['prepare']['program'], manifest['start']['program'])


if __name__ == '__main__':
    unittest.main()
