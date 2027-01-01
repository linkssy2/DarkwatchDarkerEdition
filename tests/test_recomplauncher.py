"""Managed setup exercises the real transactional backend with synthetic discs."""
import contextlib
import io
import json
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
import zipfile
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

    def prepare(self, game=None, enhanced=False, archive=None):
        with contextlib.redirect_stdout(io.StringIO()):
            return adapter.execute(fixture.setup, self.package,
                                   SimpleNamespace(prepare=True, game=game, enhanced=enhanced,
                                                   install_hd_textures=archive))

    def test_enhanced_initial_setup_with_optional_zip(self):
        archive = self.root / 'HD textures.zip'
        with zipfile.ZipFile(archive, 'w') as pack:
            pack.writestr('pack.json', json.dumps(self.catalog))
            pack.writestr('gameplay-hd/example.dwt', self.texture)
        with patch.object(fixture.setup.Setup, 'play') as play:
            self.assertEqual(self.prepare(self.iso, enhanced=True, archive=archive), 0)
        play.assert_not_called()
        self.assertTrue((self.managed / 'recomplauncher-ready.json').is_file())
        self.assertEqual((self.current() / 'gameplay-hd/example.dwt').read_bytes(), self.texture)
        self.assertEqual(json.loads((self.current() / 'install.json').read_text())['content_profile'], 'enhanced')

    def test_optional_pack_first_setup_retry_and_reuse(self):
        archive = self.root / 'HD textures.zip.001'
        marker = self.managed / 'recomplauncher-ready.json'
        with self.assertRaisesRegex(ValueError, 'parts are missing'):
            self.prepare(self.iso, archive=archive)
        self.assertFalse(marker.exists())
        self.assertTrue((self.current() / 'install.json').is_file())
        self.iso.unlink()
        data = io.BytesIO()
        with zipfile.ZipFile(data, 'w') as pack:
            pack.writestr('pack.json', json.dumps(self.catalog))
            pack.writestr('gameplay-hd/example.dwt', self.texture)
        split = len(data.getvalue()) // 2 + 1
        archive.write_bytes(data.getvalue()[:split])
        second = archive.with_suffix('.002')
        second.write_bytes(data.getvalue()[split:])
        with patch.object(fixture.gameplay_hd, 'PART_SIZE', split):
            self.assertEqual(self.prepare(archive=archive), 0)
        self.assertTrue(marker.exists())
        self.assertEqual((self.current() / 'gameplay-hd/example.dwt').read_bytes(), self.texture)
        archive.unlink()
        second.unlink()
        self.assertEqual(self.prepare(archive=archive), 0)

    def current(self):
        return self.managed / 'versions' / fixture.setup.MANAGED_VERSION

    def test_original_default_and_repeat_without_disc(self):
        self.assertEqual(self.prepare(self.iso), 0)
        self.assertEqual(json.loads((self.current() / 'install.json').read_text())['content_profile'], 'original')
        self.iso.unlink()
        self.assertEqual(self.prepare(), 0)
        self.assertTrue((self.managed / 'recomplauncher-ready.json').is_file())
        self.assertFalse(self.install.exists())

    def test_managed_hd_install_targets_existing_data_without_playing(self):
        self.prepare(self.iso)
        archive = self.root / 'HD textures.zip.001'
        archive.write_bytes(b'archive fixture')
        save = self.current() / 'hdd/partition1/save.bin'
        save.parent.mkdir(parents=True, exist_ok=True)
        save.write_bytes(b'progress')
        marker = (self.managed / 'recomplauncher-ready.json').read_bytes()
        targets = []
        def install(setup, path):
            targets.append((setup.active(), path))
            return {'message': 'HD textures installed'}
        with patch.object(fixture.setup.Setup, 'install_hd_textures', install), \
                patch.object(fixture.setup.Setup, 'play') as play, \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(adapter.execute(fixture.setup, self.package,
                SimpleNamespace(prepare=False, play=True, install_hd_textures=archive)), 0)
        self.assertEqual(targets, [(self.current(), archive)])
        play.assert_not_called()
        self.assertEqual(save.read_bytes(), b'progress')
        self.assertEqual((self.managed / 'recomplauncher-ready.json').read_bytes(), marker)

    def test_launch_options_accept_hd_pack_after_play(self):
        with patch.object(adapter, 'package_root', return_value=self.package), \
                patch.object(adapter, 'execute', return_value=0) as execute:
            self.assertEqual(adapter.main(['--play', '--install-hd-textures', 'HD textures.zip.001']), 0)
        args = execute.call_args.args[2]
        self.assertTrue(args.play)
        self.assertEqual(args.install_hd_textures, Path('HD textures.zip.001'))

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

    def test_restore_old_hdd_before_play_preserves_private_and_conflicting_files(self):
        self.prepare(self.iso)
        hdd = self.current() / 'hdd'
        restored = hdd / 'E/E/UDATA/43430016'
        active = hdd / 'E/UDATA/43430016'
        for path, blob in ((active / '1/Profile 1', b'current'), (restored / '1/Profile 1', b'older'),
                           (restored / '2/Profile 2', b'recovered'), (hdd / 'Partition0.img', b'private'),
                           (hdd / 'E/Partition0.img', b'foreign')):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(blob)
        with patch.object(fixture.setup.Setup, 'play') as play, patch.object(fixture.setup, 'game_running', return_value=False):
            adapter.execute(fixture.setup, self.package, SimpleNamespace(prepare=False))
            play.assert_called_once()
        self.assertEqual((active / '1/Profile 1').read_bytes(), b'current')
        self.assertEqual((active / '2/Profile 2').read_bytes(), b'recovered')
        self.assertEqual((hdd / 'Partition0.img').read_bytes(), b'private')
        self.assertFalse((hdd / 'E/Partition0.img').exists())
        self.assertFalse((hdd / 'E/E').exists())
        self.assertCountEqual([p.read_bytes() for p in hdd.glob('preserved-restore-*/**/*') if p.is_file()],
                              [b'foreign', b'older'])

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
        self.assertNotIn('repo', manifest)
        self.assertEqual(manifest['start']['opens'], 'game')
        self.assertEqual(manifest['start']['args'][-1], '--play')
        self.assertEqual(manifest['folders']['game'][0]['path'],
                         '{data}/GameData/versions/' + fixture.setup.MANAGED_VERSION + '/assets')
        self.assertFalse(manifest['prepare']['options'][0]['default'])
        self.assertTrue(next(i for i in manifest['inputs'] if i['id'] == 'hd_textures')['optional'])
        self.assertIn('--install-hd-textures={input:hd_textures}', manifest['prepare']['args'])
        self.assertTrue(manifest['saves'][0].endswith('/hdd/E'))
        for name in manifest['saves']:
            self.assertIn(fixture.setup.MANAGED_VERSION, name)
        self.assertEqual(manifest['prepare']['program'], manifest['start']['program'])


if __name__ == '__main__':
    unittest.main()
