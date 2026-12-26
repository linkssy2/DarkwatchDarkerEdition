"""Install the same verified language resources as the Windows launcher."""
from http.client import HTTPException
import json
from pathlib import Path
import tempfile

import language_pack
import release_download


def change(root, support, args):
    code = args.set_language
    if args.install_russian is not None:
        code = "ru"
    elif args.install_portuguese:
        code = "pt-BR"
    elif args.install_disc_language:
        code = args.install_disc_language[0]
        if code not in language_pack.DISC_LANGUAGES:
            raise ValueError("Choose es, fr, de or it for a European PS2 disc.")
    if code == "en":
        language_pack.select(root, code)
        return
    if code not in language_pack.LANGUAGES:
        raise ValueError("Unknown language code.")
    name = language_pack.LANGUAGES[code].lower()
    prefix = {"ru": "russian", "pt-BR": "portuguese"}.get(code, "ps2-" + name)
    raw = (support / (prefix + "-catalog.json")).read_bytes()
    catalog = language_pack.Catalog(raw)
    if catalog.language != code:
        raise ValueError("Language catalog mismatch.")

    def progress(event, message, percent=0, **_):
        print(f"progress {percent / 100:.3f} Preparing {catalog.label}", flush=True)

    # The caller holds the same exclusive data lock used for installation and play.
    def check():
        pass

    if args.install_russian:
        catalog.install_russian(Path(args.install_russian), root, check, progress, check)
    elif not catalog.validate(root):
        if args.set_language:
            raise ValueError(f"Install {catalog.label} before selecting it.")
        with tempfile.TemporaryDirectory(dir=root, prefix=".language-") as stage:
            archive = Path(stage) / "language.zip"
            if code == "ru":
                try:
                    release_download.download(json.loads(raw)["download"], archive, progress, check)
                except (HTTPException, OSError, KeyError, ValueError) as exc:
                    raise ValueError("Russian download failed. Retry or use Install from file with the ZIP or language_text.bin.") from exc
            elif code == "pt-BR":
                archive = support / "portuguese-text.zip"
            else:
                import ps2_spanish
                ps2_spanish.prepare(args.install_disc_language[1], root / "assets", archive, check, progress, language=code)
            install = catalog.install_russian if code == "ru" else catalog.install
            install(archive, root, check, progress, check)
    language_pack.select(root, code)
    print(f"progress 1 Selected {catalog.label}", flush=True)
