"""Compile the Russian text pack against a local, unmodified Xbox packfile."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import struct
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "launcher"))
import ps2_text as text
from release_check import REPOSITORY


# Keep clients on this exact asset until a new translation is released.
PACK_VERSION = "0.9.2"
PACK_COMMIT = "cf8ed7dfa21f22c853bfee6f7961060a2dfc0982"
PACK_URL = (f"{REPOSITORY}/-/raw/{PACK_COMMIT}/v{PACK_VERSION}/"
            f"Darkwatch-Darker-Edition-{PACK_VERSION}-Russian-Translation.zip?inline=false")


def alphabet():
    # One shared mapping for the catalogue, prompt renderer and ImGui copy.
    header = (ROOT / "xbexbe/src/common/russian_encoding.h").read_text("utf8")
    values = re.search(r"codes\[\]\{([^}]+)\}", header)[1]
    codes = bytes(int(n) for n in values.split(","))
    letters = "АБВГДЕЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯЁ"
    if len(set(codes)) != 33 or min(codes) < 128 or 169 in codes:
        raise ValueError("Invalid Russian glyph mapping")
    return dict(zip(letters + letters.lower(), codes * 2, strict=True))


def compile_text(original, entries):
    if text.inventory(original) != text.CONTEXT_SHA256:
        raise ValueError("Unexpected Xbox localization tables")
    letters = alphabet()
    contexts = {(key, value) for path, table in original.items() if path.endswith("_e.bxml")
                for key, value in table.items() if value}
    output = bytearray(text.MAGIC + struct.pack("<I", len(contexts)))
    seen = set()
    for key, english in sorted(contexts):
        identity = text.context_id(key, english)
        code = f"{identity:016x}"
        ru = entries.get(code)
        if code in seen or not isinstance(ru, str) or not ru.strip() or len(ru) >= 4096:
            raise ValueError("Missing, duplicate or invalid entry " + code)
        seen.add(code)
        # A space or end of string terminates a native button token. Before
        # punctuation the game needs a closing caret, e.g. ^Melee^, not ^Melee,.
        if (text.tokens(english) != text.tokens(ru)
                or "^" in re.sub(r"\^[A-Za-z0-9_]+(?:\^|(?= |$))", "", ru)
                or english.count("\\n") != ru.count("\\n")
                or re.findall(r"%[a-zA-Z]", english) != re.findall(r"%[a-zA-Z]", ru)):
            raise ValueError("Changed prompt or formatting in " + code)
        if any(c not in letters and c != "©" and not " " <= c <= "~" for c in ru):
            raise ValueError("Unsupported glyph in " + code)
        encoded = bytes(letters.get(c, ord(c)) for c in ru)
        output.extend(struct.pack("<QI", identity, len(encoded)))
        output.extend(encoded)
    if entries.keys() != seen:
        raise ValueError("Unknown Russian text entries")
    return bytes(output)


def package(raw):
    name = "language_text.bin"
    count, = struct.unpack_from("<I", raw, 8)
    catalog = {"schema_version": 1, "language": "ru",
               "files": {name: {"size": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}},
               "credits": {"translation": "Darkwatch: Darker Edition"},
               "provenance": {"native_contexts": count, "source_language": "English",
                              "contents": "Original Russian text and opaque context IDs only.",
                              "audio": "Original English voices."}}
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        info = zipfile.ZipInfo(name)
        info.create_system = 3
        info.external_attr = 0o100644 << 16
        archive.writestr(info, raw, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    data = stream.getvalue()
    catalog["download"] = {"asset_url": PACK_URL, "asset_size": len(data),
                           "asset_digest": "sha256:" + hashlib.sha256(data).hexdigest()}
    return {"russian-text.zip": data,
            "russian-catalog.json": (json.dumps(catalog, indent=2) + "\n").encode()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packfile", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT / "launcher")
    args = parser.parse_args()
    original = text.tables(args.packfile.read_bytes())
    entries = json.loads(Path(__file__).with_name("russian-translation.json").read_text("utf8"))
    files = package(compile_text(original, entries))
    args.output.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        (args.output / name).write_bytes(data)
    print(f"Compiled {len(entries)} Russian contexts")
