"""Non-game support files for the native Linux release."""
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
LAUNCHER = HERE.parent


def sources():
    files = {
        "Darkwatch.sh": HERE / "Darkwatch.sh",
        "recomplauncher.json": HERE / "recomplauncher.json",
        "support/native_setup.py": HERE / "native_setup.py",
        "support/native_migrate.py": HERE / "native_migrate.py",
        "support/native_languages.py": HERE / "native_languages.py",
        "support/intake.py": LAUNCHER.parent / "tools/intake.py",
    }
    for name in (
        "supported-disc.json", "bonus_content.py", "content_profile.py", "campaign_network.py",
        "language_pack.py", "russian-catalog.json", "portuguese-catalog.json", "portuguese-text.zip",
        "managed_saves.py", "release_download.py", "release_check.py", "ps2_disc.py", "ps2_dialogue.py", "ps2_movies.py",
        "ps2_spanish.py", "ps2_text.py",
        "gameplay_hd.py", "gameplay-hd-catalog.json",
        "sewers_ramp.py", "player_corpses.py", "enemy_blood.py", "third_person_animation.py",
        "revolver_content.py", "revolver_scripts.py", "body_weapon_grips.inc", "body_reload_parts.inc",
        "character-catalog.json", "character-campaign-angles.json", "character-update.json.gz",
        "character_content.py", "character_update.py", "character_banshee.py", "character_campaign.py",
        "character_campaign_pose.py", "character_dropped_clips.py", "character_versus.py",
        "character_animation.py", "character_assets.py", "character_archive.py", "character_workers.py",
        "character_repaint.py", "character_boss.py", "character_boss_effects.py", "character_spectral_hands.py",
        "character_hand_seams.py", "character_secondary.py", "character_preview.py", "character_roster.py",
        "character_tala.py", "character_tala_shape.py", "character_cinematic.py", "character_reload.py",
        "character_weapon_pose.py", "character_weapon_hold.py", "character_weapon_shoulder.py",
        "character_starter_reload.py",
    ):
        files["support/" + name] = LAUNCHER / name
    for language in ("spanish", "french", "german", "italian"):
        for suffix in ("catalog", "corrections"):
            name = f"ps2-{language}-{suffix}.json"
            files["support/" + name] = LAUNCHER / name
    tomli = LAUNCHER.parent / "third_party/tomli-linux"
    files["licenses/tomli.txt"] = tomli / "LICENSE"
    for name in ("__init__.py", "_parser.py", "_re.py", "_types.py"):
        files["support/tomli/" + name] = tomli / "src/tomli" / name
    for character in ("cassidy", "tala"):
        for size in (256, 1024):
            name = f"{character}-hands-{size}.dds"
            files["support/character-art/" + name] = LAUNCHER / "assets" / name
    art = LAUNCHER.parent / "xbexbe/hd_ui"
    manifest = art / "overrides.toml"
    files["support/hd_ui/overrides.toml"] = manifest
    # The Ubuntu 22.04 build host predates tomllib. Only ship referenced PNGs.
    for line in manifest.read_text(encoding="utf-8").splitlines():
        if re.match(r"\s*file\s*=", line):
            row = re.fullmatch(r'\s*file\s*=\s*"([\w. -]+\.png)"\s*', line)
            if not row:
                raise ValueError(f"Unsupported HD artwork path in {manifest}: {line}")
            files["support/hd_ui/" + row[1]] = art / row[1]
    return files
