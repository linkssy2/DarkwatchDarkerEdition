"""Pin the original RenderWare font texture sampler before changing new glyph sheets."""
import hashlib
from pathlib import Path
import unittest

from local_disc import XBE_SHA256, xbe_bytes


class RussianFontFilter(unittest.TestCase):
    def test_native_filter_contract(self):
        image = (Path(__file__).resolve().parents[1] / "game_files/default.xbe").read_bytes()
        self.assertEqual(hashlib.sha256(image).hexdigest(), XBE_SHA256)
        # Texture construction sets the filter to 1 and the address byte to 0x11.
        self.assertEqual(hashlib.sha256(xbe_bytes(image, 0x11C137, 13)).hexdigest(), "988c2337d1db3d1d43838285b353e57277b766c1ab28c7f78ab887e2f8f59f32")
        self.assertEqual(hashlib.sha256(xbe_bytes(image, 0x11C154, 6)).hexdigest(), "5cd475ac889226d2b1279fba17bb57d7bea17c952805f8de88c1950043e3bb9d")
        # The text draw reads texture+0x50, masks to one byte and sets render state 9.
        self.assertEqual(hashlib.sha256(xbe_bytes(image, 0x126D0E, 18)).hexdigest(), "ee6941e89129bb0bd61dd37b301bbd66cd2a96cf59db3ea0ce964a8575249154")
        self.assertEqual(hashlib.sha256(xbe_bytes(image, 0x1D9531, 9)).hexdigest(), "4b1194afd2c1ed27fcdc0e4b0761a780af1556a6d9a3457a8fab258dec0fa170")
