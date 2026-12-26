"""Stock campaign audio coverage for the online-only stream fallback.

Use the extracted disc, never a prepared installation. The guest selects the
layout by local player count (0xC244F), but queues banks even with preload=false
when total players > 1 (0x20DC03 via 0x2162E1 and 0xC399A).
"""
from contextlib import contextmanager
import mmap
from pathlib import Path
import re
import sys
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'launcher'))
import character_archive as archive
import character_assets as bxml


@contextmanager
def disc_pack(name):
    with (ROOT / 'game_files' / name).open('rb') as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as raw:
        yield raw, {e['name']: slice(e['offset'], e['offset'] + e['size']) for e in archive.read(raw)['entries']}


class StockOnlineAudioTests(unittest.TestCase):
    def test_campaign_streams_have_individual_bank_routes(self):
        header = (ROOT / 'xbexbe/src/common/character_runtime_data.h').read_text()
        table = header.split('constexpr Route routes[]{', 1)[1].split('};', 1)[0]
        routes = {int(key, 16) for key in re.findall(r'{0x([0-9A-F]+), [12], true}', table)}
        with disc_pack('audstrsp.pck') as (cache, streams), disc_pack('audio.pck') as (audio, layouts):
            campaign = [name for name in streams if name.startswith('levels/singleplayer/')]
            self.assertEqual(len(campaign), 48)
            for name in campaign:
                with self.subTest(stream=name):
                    self.assertTrue(name.endswith('audio.str'))
                    layout = name.removesuffix('audio.str').replace('/streaming/', '/resources/audio/') + '.bblf'
                    self.assertIn(zlib.crc32(layout.upper().encode('ascii')), routes)
                    self.assertNotIn(name.removesuffix('.str') + '_jericho.str', streams)
                    bank = audio[layouts[layout]]
                    # Two 288-byte ordered request headers precede the bank list.
                    start = streams[name].start
                    self.assertEqual(cache[start + 288:start + 548].split(b'\0', 1)[0].decode().lower(), layout)
                    self.assertEqual(cache[start + 576:start + 576 + len(bank)], bank)
                    entries = [{p['name']: p['value'] for p in row['children']}
                               for row in bxml.walk(bxml.decode(bank)) if row['name'] == 'element']
                    self.assertEqual(entries[7]['file'], 'BRANDS')
                    self.assertEqual(entries[8], {'name': 'CROSSBOW', 'file': 'CROSSBOW', 'preload': 'false'})
                    self.assertEqual(cache[streams[name]].lower().find(b'audio/crossbow/crossbow.xsb'), -1)

    def test_wrong_train_cache_skips_the_requested_crossbow_bank(self):
        name = 'levels/singleplayer/wrongtrain/streaming/wrongtrain_aaudio.str'
        with disc_pack('audstrsp.pck') as (cache, streams):
            stream = cache[streams[name]]
        paths = stream.lower()
        recorded = re.findall(rb'audio/\w+/(\w+)\.xsb\x00', paths)
        self.assertEqual(recorded[7:9], [b'brands', b'reaper'])
        with disc_pack('audioWpn.pck') as (weapons, banks):
            for path in ('audio/crossbow/crossbow.xsb', 'audio/crossbow/crossbow_mem.xwb'):
                with self.subTest(bank=path):
                    self.assertEqual(paths.find(path.encode('ascii')), -1)
                    payload = weapons[banks[path]]
                    self.assertTrue(payload)
                    self.assertEqual(stream.find(payload), -1)


if __name__ == '__main__':
    unittest.main()
