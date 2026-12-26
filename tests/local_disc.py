"""Optional camera test inputs from the player's local development extraction."""
import json
from pathlib import Path
import struct

ROOT = Path(__file__).resolve().parents[1]
SDK = ROOT / "third_party/XboxXBERecomp/runtime"
XBE_SHA256 = json.loads((ROOT / "config/xbexbe-toolchain.json").read_bytes())["xbe_sha256"]
RANGES = (
    (0x260D40, 0x261014, '8e980235d330b4e271f7a9e682fd397d1fcaa408f3813532680157b0f2833050'),
    (0x260CD0, 0x260D34, '335370855e323402d2d6cf89b455df0927a6dde99ca892586a9c321fb3db4a0c'),
    (0x10BB90, 0x10BC7F, '7865f2308b110f31308f54544046ed4ff6f9bc76ed99f027110f33b3323a202d'),
    (0x2F77C0, 0x2F77C8, '744918b125efbbb789c8b98c6a24d30827ec80d4a844e65c13c23082e5ae733f'),
)


def xbe_bytes(image, address, size):
    base = struct.unpack_from("<I", image, 0x104)[0]
    count, table = struct.unpack_from("<II", image, 0x11c)
    for index in range(count):
        _, va, _, offset, raw_size = struct.unpack_from(
            "<IIIII", image, table - base + index * 56)
        if va <= address and address + size <= va + raw_size:
            return image[offset + address - va:offset + address - va + size]
    raise AssertionError(f"Unbacked original-byte range {address:08X}+{size}")
