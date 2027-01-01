"""Build an own-ISO release from an explicit file allowlist."""
from pathlib import Path, PurePosixPath
import argparse
import hashlib
import json
import shutil
import stat
import sys
import tomllib
import zipfile

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'tools'))
HERE = REPO / 'launcher'
REFERENCE = REPO.parent / 'Urban Chaos Riot Response Recompiled'
PYTHON = REFERENCE / '.tools/python'
VS = Path('C:/Program Files (x86)/Microsoft Visual Studio/2022/BuildTools')
CRT = VS / 'VC/Redist/MSVC/14.44.35112/x64/Microsoft.VC143.CRT'
VERSION = '0.9.4'
RELEASE_PROFILE = {'name': 'release-candidate', 'diagnostics': False, 'strict_assets': True}
PRIVATE_PROFILE = {'name': 'private-online-test', 'diagnostics': True, 'strict_assets': True}
LAUNCHER = 'Darkwatch Darker Edition.exe'
DIRECT_PLAY = 'Play Darkwatch.exe'
CRT_FILES = ('msvcp140.dll', 'msvcp140_atomic_wait.dll', 'vcruntime140.dll', 'vcruntime140_1.dll')
PYTHON_FILES = ('python.exe', 'pythonw.exe', 'python312.dll', 'python3.dll', 'python312.zip',
                'vcruntime140.dll', 'vcruntime140_1.dll', '_hashlib.pyd',
                'libcrypto-3.dll', '_ssl.pyd', 'libssl-3.dll', '_socket.pyd', 'select.pyd', 'unicodedata.pyd',
                '_ctypes.pyd', '_multiprocessing.pyd', '_queue.pyd', 'libffi-8.dll', 'pyexpat.pyd', 'LICENSE.txt')
FORBIDDEN = {'.iso', '.xiso', '.xbe', '.pck', '.xmv', '.wmv', '.wav', '.pdb', '.log', '.dmp', '.pyc', '.dwt', '.pack'}
GENERATED = {
    'payload/python/python312._pth': 'python312.zip\n.\n..\n',
    'assets/README.txt': '''Put your supported original Xbox Darkwatch ISO or XISO in this folder,
then open Darkwatch Darker Edition.exe. On a fresh installation, one disc image
is detected automatically. Choose content in setup before preparing direct ISO playback. Keep it here.
The launcher validates the disc first; multiple images require selecting one.
Setup prepares local resources and shaders, without extracting the whole disc.
Existing installations are reused. Updates preserve your ISO, saves and add-ons.
Prefer to remove the ISO after setup? Use Select Game > Import once instead.
''',
    'README.txt': '''
FRESH INSTALL CONTENT
Original playable characters, models and animations are the default.
Select Include expanded characters in setup to add the full roster and enhanced
models/animations (about 2.79 GiB of extra game archives). Existing installs keep
their choice; changing it requires a separate fresh installation.
Successful installs and updates remove superseded version folders. Unique older
saves, settings, add-ons and unknown files are kept under GameData/preserved-user-data.
Failed or cancelled installations keep the previous working version.

Darkwatch: Darker Edition - 0.9.4

Community credits
@Xarishark contributed RecompLauncher XISO support and metadata (PR #80).
Beat suggested smoother Russian lettering and offline translation installation.
@Alcostrider suggested #71-76 and shared five patches for aiming, jump-cancel
look, Coyote controls and hit markers. The patch headers credit Claude.
@shadowcla02 suggested field of view in degrees (#77).
NeroNight reported the Showdown Animatic unlock issue. This update includes
selected XboxXBERecomp fixes from TGP482 and Joshhhuaaa.

STANDALONE UPDATES
For 0.9.2 and earlier, download the Windows ZIP once from
https://gitlab.com/linkssy4/darkwatch-darker-edition/-/releases
Close the game and launcher, back up GameData and extract the entire ZIP over
your standalone 0.9.x folder. Keep GameData and assets. Future standalone
Windows updates check GitHub and GitLab. Follow the special steps for 0.8.2 below.

UPDATING FROM 0.8.2
The 0.8.2 built-in updater cannot accept the new RecompLauncher files. Close the
game, extract this release into a new folder, and choose Use Existing Install
in the new launcher to reuse the old installation and saves. Keep that old data
folder in place. Alternatively, copy your complete GameData into the new folder.
Quiver 3.5.1's updater was tested with this package layout and preserves saves.
RecompLauncher manages its own installation separately; expanded characters are
an optional fresh-install choice. Its settings and save backups use its data
folder. Its managed mode disables our self-updater; standalone updates remain
available in this Windows launcher.

Linux now uses a native Vulkan build. Co-op remains BETA.
Open Cheats from the main menu or pause a solo, Gunslinger or local co-op game.
Changes apply to both local players. Disable All turns off every switch.
Switches reset on exit. Weapons and progress may remain in saved games.
Unlock All Chapters takes effect the next time you open Chapter Select.
Unlock Concept Art shows all entries in Extras without changing your profile.
Online play and split-screen versus have no Cheats menu.
Keep using the existing separate 0.7 HD texture pack; no new pack or
reinstallation is needed for this update. Older HD packs remain compatible
but have less coverage. Full release notes are on the GitLab release page.

Extract the entire ZIP into a new folder, then open Darkwatch Darker Edition.exe.
Keep both EXEs and the payload folder together; do not run them inside the ZIP.
The launcher checks GitHub and GitLab for a newer release in the background. Check for
Updates retries the check; Install Update downloads a newer Windows release when
clicked. The verified package replaces the required files in this same folder,
then the launcher restarts and updates the installed runtime/content. Saves,
settings and optional packs stay in place. Close the game first. A failed download
leaves the working package intact; restart the launcher to recover an interrupted
file replacement. No download starts without clicking Install Update. Offline
checks do not prevent installation or play. Only releases with the matching
platform package are shown; source, HD-only and prerelease uploads are skipped.
Use a short writable path such as C:/Games/Darkwatch, not Program Files.
Native Windows path handling still has the 260-character limit.
For automatic first-time setup, put one supported Xbox ISO/XISO in the supplied
assets folder and open the launcher. Choose content and Use ISO Directly; keep the
ISO in that folder. Existing installations are reused. Multiple images open the
source chooser, and an unsupported image produces an error without installation.
Select Game offers three choices for your supported Xbox ISO or XISO:
- Use ISO directly: keep the ISO in place. Unmodified assets are read from the
  disc image; setup still prepares the necessary local resources and shaders.
- Import once: copy the game files locally. The ISO can be removed after setup;
  ordinary play and later updates reuse the installed files.
- Use Existing Install: select your previous launcher folder or GameData and
  reuse its files, saves and add-ons in place.
Setup verifies your own disc and prepares the HD menus, font, HUD and characters.
After setup, choose Play. No ISO, Xbox executable, movies or original game
payloads are included. The prebuilt HD pack is not included either.
Gameplay HD textures are a separate optional download. Download all numbered
texture parts into one folder. Use Install HD Textures in the launcher and select
the .zip.001 file (or the complete texture ZIP). The Graphics toggle stays
unavailable until the pack is installed; HD menus, fonts and HUD remain included.
The existing 0.6 HD pack works without reinstallation. For the added artwork,
install the existing separate 0.7 pack with this launcher. The expanded pack adds
Cassidy's story ragdoll, corrected blood and additional campaign/model textures,
including their distance versions. These additions require the expanded pack.
Earlier 0.4 and 0.5 packs remain compatible but have less character coverage.
Play from this launcher has no ten-minute test timer.
For troubleshooting, enable Manage Game > Diagnostic Logging before reproducing
the issue, then use Open Logs. Logs stay in GameData/logs and are not uploaded.
Logging is off by default; disable it afterward. Logs contain local paths,
settings and device details and can affect timing. They have size limits.

After setup, open Play Darkwatch.exe to start the game directly without
the launcher window. It uses the same installed game, saves and verification.
Shader preparation must finish before play. Both launch paths check the cache;
if preparation is needed, a themed screen reports the completed shaders. Warm
direct launches remain windowless until the game opens. Canceling preparation
before play keeps completed cache entries for the next attempt.
Keep it beside the rest of this extracted package, or create a desktop shortcut
to it. If no game is installed, use Select Game in the launcher first.
The entire extracted folder is portable; move it together with GameData. If you
linked an existing installation elsewhere, keep that folder or select it again
with Use Existing Install after moving it. Direct ISO mode also requires the
source ISO; select it again with Use ISO directly if you move that file.

Requires Windows 10 version 1903 or newer / Windows 11 x64, .NET Framework 4.8,
an x86-64-v2 CPU (including
SSE4.2 and POPCNT), and a Direct3D 12-capable GPU with feature level 11_0.
Python and the Microsoft Visual C++ runtime are included locally;
setup does not install system software or request administrator access.

The supported disc is the original Xbox revision with executable SHA-256:
72fc8033e01df4f22c703121cfd160969c642b18e841248224fc97a8f32050d7
Setup accepts a full Xbox disc image or XISO and checks all 23 original files.
The file picker accepts both .iso and .xiso filenames; no renaming is needed.
Other revisions are rejected. Keep at least 6 GB free per import, plus space
for saves and shader cache. Your source ISO is never modified.

By default the launcher stores everything it installs in GameData/ beside both EXEs.
That includes imported game files, saves, controls, graphics settings and cache.
In Import once mode, the source ISO is only needed for import or repair.
In Use ISO directly mode, keep the source ISO available for play and updates.
Use Open Game Folder to find the imported game, settings and saves. The existing
development build and its saves are not changed or automatically migrated.
Import cancellation or a failed verification keeps the previous complete install.
For a manual update, close the game and launcher and extract the complete new
package over the existing package folder, replacing matching launcher files.
Keep GameData and any retained ISO. If you prefer a separate new folder, choose
Use Existing Install and select your previous Darkwatch folder, GameData folder,
or active game folder. Then choose Update Game. It reuses those files in place;
it does not copy the game or your saves into the new release folder. Keep the
selected GameData folder. You can instead carry GameData into the new package.
Play Darkwatch.exe also applies pending updates before launching. Saves, settings,
optional HD textures, installed languages and shader caches remain in place.
Import once with this launcher: normal play and future updates need no ISO.
Direct ISO mode keeps using the selected ISO instead of a full extracted copy.
Setup keeps about 1 MB of private recovery data so content updates can rebuild
their original inputs locally. Older installations without it may require one
final ISO import for a content update; runtime-only updates reuse them immediately.
Select Game remains available to reselect the ISO or import missing/damaged files. A repair
preserves saves and removes superseded installations after success; normal updates do not
create another full installed copy. Temporary update files need free disk space
and are removed on completion or cancellation. Keep a backup of your saves.
Normal launches reuse verified files that have not changed. Play Darkwatch.exe
starts a prepared game without opening the launcher; a preparation window appears
only when an installed update or missing shader cache needs work. Verify Files
runs a full check without starting the game. The launcher never deletes your ISO.

Graphics and Controls are available from the main menu and Pause. Esc pauses;
right-click goes back in menus. Configure bindings in Controls. Choose Quit to
Desktop in the main menu to close the game.
Single Player opens rotating character previews. Choices include Jericho,
Civilian Jericho, Cassidy, Spectral Cassidy, Tala, Vampire Tala, Boss Tala, and the
standard, blue and red Darkwatch Troopers. Playable Boss Tala has no wings;
the original NPC boss is unchanged.
Choose a character, then Continue to choose a chapter or resume your save.
Local co-op is under Multiplayer > CO-OP. Choose each player's character in the
left and right co-op panels; both players must select Ready to confirm their choices.
Co-op is a beta feature; full campaign progression and two-player gameplay have
not been fully verified. Character previews and conversion use your own disc;
no original models, animations or voices are included in this package.
Authored Cassidy and regular Tala first-person hand repaints are included.
In co-op, Player 2 pauses with their controller to edit their own controller settings.
Controls supports controller-button rebinding as well as the original layout presets.
Each player's bindings are saved separately. Mouse and keyboard remain Player 1's.
Audio offers Music, Effects and Speech volume plus Stereo, 5.1 or 7.1 Surround output.
Surround requires a compatible configured device; otherwise output falls back to stereo.
The gameplay HD pack is separate from the HD interface and character selection.
Install PS2 Language prepares text, subtitles and voices from your European PS2
Darkwatch disc (SLES-53564). Set up your Xbox game first, close the game, then
choose Manage > Install PS2 Language, choose Spanish, French, German or Italian,
and select the PS2 ISO. Select the installed language in Game Language
when the import finishes; the choice applies to the next launch, including
Play Darkwatch.exe. English is always available and uses the original Xbox audio.
Original disc text and translated audio are not bundled with the launcher.
Older Spanish ZIPs are no longer supported. Existing files stay intact until a
successful PS2 import replaces them atomically, retaining the previous copy.
Import / Repair preserves verified language installations and your choice;
older or damaged language files are preserved under GameData/preserved-user-data.
Each PS2 language includes mapped dialogue and 14 story/intro movie soundtracks.
Silent/missing entries retain Xbox audio; music and untranslated extras stay
original. Imported movies use the PS2 stereo mix, while English retains the
Xbox movie surround mix. Multilingual presentation needs broader live verification.
PS4 and Switch Pro controllers use matching prompts and controller-layout pages.
Button actions follow physical positions: Switch B confirms and A goes back.
Native USB and Bluetooth paths are enabled but have not been tested on physical
PS4/Switch hardware. If a wrapper exposes an Xbox controller, Xbox prompts apply.
This build disables routine logging, capture hotkeys and development probes.
Fatal errors may still report a short local error to help identify a failure.

Windows tests cover the reported fixes in selected gameplay scenes. Full
campaign progression and every character/weapon/device combination have not
been exhaustively verified. Shader preparation covers the known catalogue;
unseen shaders, driver work and ordinary loading can still cause pauses.
Community Steam Deck and Linux testing informed this update. No physical
PS4 or Switch controller retest was performed.
Thanks to @brandonsoto (https://github.com/brandonsoto) for Steam Deck and live
Linux testing and feedback.
Original game content and branding belong to their owners.
Spanish, French, German and Italian text and audio are prepared from the user's supported PS2 disc.
PC menu translations and compatibility corrections are by Darkwatch: Darker Edition.
Manage Game > Install Portuguese Translation installs the optional HNNEWGAMES
Portuguese (Brazil) text and subtitles, adapted and corrected for this port.
Then select Português (Brasil) in Game Language. Voices stay English unless
you also install Spanish from your supported European PS2 ISO. This fan
translation does not provide Portuguese dubbing or translated movie pictures.
The optional text is included; no additional disc is needed beyond your Xbox
installation. Your English and Spanish choices remain available.
For Russian text and subtitles, use Manage > Download and Install Russian.
The launcher downloads the separate translation ZIP from GitLab and verifies it.
For offline installation select the official ZIP or its language_text.bin
with the Russian file button. You do not need to edit the game folders.
Select Русский in Game Language. You can play offline after installation.
Voices stay in English. No PS2 disc is needed.
See licenses/ for dependency notices and artwork sources.
''',
    'licenses/DEPENDENCIES.txt': '''XboxXBERecomp by TGP482 (MIT): https://github.com/TGP482/Xbox-XBERecomp
SDK dependencies, including Dear ImGui, SDL3 and toml++: XboxXBERecomp-third-party.txt.
Intel XeGTAO (MIT): https://github.com/GameTechDev/XeGTAO; see XeGTAO.txt.
SDL's bundled HIDAPI is distributed under its BSD license: HIDAPI-license.txt
and HIDAPI-BSD.txt.
ISO import uses this project's own standard-library XDVDFS reader.
Embedded Python 3.12.10 x64, OpenSSL and libffi: payload/python/LICENSE.txt.
Microsoft Visual C++ 2015-2022 runtime: unmodified app-local DLLs from VS2022 Redist;
Microsoft notices and English terms included. Windows supplies UCRT, Direct3D,
WPF and other system components; those DLLs are not copied into this package.
Launcher cover and insignia provenance: ARTWORK-SOURCES.md.
HD interface restoration PNGs are the project's approved authored enhancements. Original
texture bytes and the resulting HD pack are prepared only from the user's import.
''',
    'licenses/PORTUGUESE-TRANSLATION.txt': '''Darkwatch Portuguese (Brazil) fan translation
Original PS2 translation: HNNEWGAMES, version 1.1.
Project: https://hnnewgamesofficial.blogspot.com/2018/02/darkwatch-portugues-ps2.html
Partner distribution: https://joao13traducoes.com/2018/02/ps2-darkwatch-hnnewgames/
Text adaptation, missing dialogue, consistency corrections and PC menu text:
Darkwatch: Darker Edition.
This optional package contains translated text only. Original disc files,
fonts, voices, movies and the patched game image are not included.
Spanish voices, if selected, are prepared locally from the user's PS2 disc.
''',
}


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def safe_relative(name):
    if not isinstance(name, str) or not name or '\\' in name:
        raise ValueError('Invalid package path')
    path = PurePosixPath(name)
    if path.is_absolute() or path.as_posix() != name or any(
        part in ('', '.', '..') or part.endswith((' ', '.')) or
        any(char in part for char in ':<>"|?*') or any(ord(char) < 32 for char in part)
        for part in name.split('/')
    ):
        raise ValueError('Invalid package path: ' + name)
    return path


def hd_sources():
    folder = REPO / 'xbexbe/hd_ui'
    overrides = folder / 'overrides.toml'
    data = tomllib.loads(overrides.read_text(encoding='utf-8'))
    names = set()
    for texture in data['texture']:
        for row in [texture, *texture.get('region', [])]:
            if 'file' in row:
                name = row['file']
                if safe_relative(name).suffix.lower() != '.png':
                    raise ValueError('HD override must reference a PNG')
                names.add(name)
    return {'payload/hd_ui/overrides.toml': overrides, **{
        'payload/hd_ui/' + name: folder / name for name in sorted(names)}}


def sources(private_online=False):
    runtime = REPO / ('build/xbexbe' if private_online else 'build/xbexbe-release')
    plan = {
        'recomplauncher.json': HERE / 'recomplauncher.json',
        'recomplauncher.py': HERE / 'recomplauncher.py',
        'payload/setup_backend.py': HERE / 'setup_backend.py',
        'payload/release_check.py': HERE / 'release_check.py',
        'payload/managed_saves.py': HERE / 'managed_saves.py',
        'payload/release_download.py': HERE / 'release_download.py',
        'payload/release_update.py': HERE / 'release_update.py',
        'payload/installed_source.py': HERE / 'installed_source.py',
        'payload/bonus_content.py': HERE / 'bonus_content.py',
        'payload/gameplay_hd.py': HERE / 'gameplay_hd.py',
        'payload/language_pack.py': HERE / 'language_pack.py',
        'payload/portuguese-catalog.json': HERE / 'portuguese-catalog.json',
        'payload/portuguese-text.zip': HERE / 'portuguese-text.zip',
        'payload/russian-catalog.json': HERE / 'russian-catalog.json',
        'payload/ps2_spanish.py': HERE / 'ps2_spanish.py',
        'payload/ps2_text.py': HERE / 'ps2_text.py',
        'payload/ps2-spanish-corrections.json': HERE / 'ps2-spanish-corrections.json',
        'payload/ps2_disc.py': HERE / 'ps2_disc.py',
        'payload/ps2_dialogue.py': HERE / 'ps2_dialogue.py',
        'payload/ps2_movies.py': HERE / 'ps2_movies.py',
        'payload/ps2-spanish-catalog.json': HERE / 'ps2-spanish-catalog.json',
        'payload/gameplay-hd-catalog.json': HERE / 'gameplay-hd-catalog.json',
        'payload/intake.py': REPO / 'tools/intake.py',
        'payload/supported-disc.json': HERE / 'supported-disc.json',
        'payload/runtime/darkwatch_xbe.exe': runtime / 'darkwatch_xbe.exe',
        'payload/runtime/darkwatch_hd_ui_builder.exe': runtime / 'darkwatch_hd_ui_builder.exe',
        'licenses/XboxXBERecomp.txt': REPO / 'third_party/XboxXBERecomp/LICENSE',
        'licenses/XeGTAO.txt': REPO / 'third_party/XboxXBERecomp/runtime/gpu/xegtao/LICENSE',
        'licenses/KawaiiPhysics.txt': REPO / 'licenses/KawaiiPhysics.txt',
        'licenses/RexLiveless-Guide.md': REPO / 'xbexbe/src/common/online_guide/rexliveless/README.md',
        'licenses/Selawik-OFL.txt': REPO / 'xbexbe/src/common/online_guide/rexliveless/OFL.txt',
        'licenses/XboxXBERecomp-third-party.txt': REPO / 'third_party/XboxXBERecomp/THIRD_PARTY.txt',
        'licenses/HIDAPI-license.txt': REPO / 'build/xbexbe/_deps/sdl3-src/src/hidapi/LICENSE.txt',
        'licenses/HIDAPI-BSD.txt': REPO / 'build/xbexbe/_deps/sdl3-src/src/hidapi/LICENSE-bsd.txt',
        'licenses/Microsoft-Visual-Studio-Redist.txt': VS / 'Licenses/1033/Redist.txt',
        'licenses/ARTWORK-SOURCES.md': HERE / 'assets/SOURCES.md',
    }
    for name in ('content_profile.py', 'character_content.py', 'character_update.py', 'character-update.json.gz',
                 'character_banshee.py', 'character_campaign.py', 'character_campaign_pose.py', 'character_dropped_clips.py', 'character_versus.py',
                 'character-campaign-angles.json', 'character_animation.py', 'character_assets.py',
                 'character_archive.py', 'character_workers.py', 'character_repaint.py', 'character_boss.py',
                 'character_boss_effects.py', 'character_spectral_hands.py', 'character_hand_seams.py',
                 'character_secondary.py', 'character_preview.py', 'character_roster.py', 'character_tala.py', 'character_tala_shape.py',
                 'revolver_content.py', 'revolver_scripts.py', 'player_corpses.py', 'enemy_blood.py', 'character_cinematic.py', 'sewers_ramp.py',
                 'third_person_animation.py', 'character_reload.py', 'character_weapon_pose.py', 'character_weapon_hold.py', 'character_weapon_shoulder.py', 'character_starter_reload.py',
                 'body_weapon_grips.inc', 'body_reload_parts.inc',
                 'character-catalog.json'):
        plan['payload/' + name] = HERE / name
    for language in ('french', 'german', 'italian'):
        for kind in ('catalog', 'corrections'):
            name = f'ps2-{language}-{kind}.json'
            plan['payload/' + name] = HERE / name
    for character in ('cassidy', 'tala'):
        for size in (1024, 256):
            name = f'{character}-hands-{size}.dds'
            plan['payload/character-art/' + name] = HERE / 'assets' / name
    for name in ('Microsoft-Visual-Cpp-Runtime-license.rtf', 'Microsoft-Visual-Cpp-Redistribution.txt'):
        plan['licenses/' + name] = REFERENCE / 'launcher/burner-xbe' / name
    plan.update({'payload/runtime/' + name: CRT / name for name in CRT_FILES})
    plan.update({'payload/python/' + name: PYTHON / name for name in PYTHON_FILES})
    plan.update(hd_sources())
    plan['payload/campaign_network.py'] = HERE / 'campaign_network.py'
    plan['payload/online_setup.py'] = HERE / 'online_setup.py'
    return plan


def check_texture_catalog(path, build):
    metadata_name = 'xbexbe/config/gameplay_hd_assets.json'
    compiled_name = 'xbexbe/src/common/gameplay_texture_assets.h'
    recorded = {row['path']: row['sha256'] for row in build.get('host_sources', {}).get('files', [])}
    for name in (metadata_name, compiled_name):
        if recorded.get(name) != sha(REPO / name):
            raise ValueError('HD texture metadata differs from the runtime build; rebuild it first.')
    metadata = json.loads((REPO / metadata_name).read_text(encoding='utf-8'))
    catalog = json.loads(path.read_text(encoding='utf-8'))
    expected = {'gameplay-hd/' + row['name'] + '.dwt': 40 + sum(
        max(row['width'] >> level, 1) * max(row['height'] >> level, 1) * 4
        for level in range(row['dds_mips'])) for row in metadata['textures']}
    files = catalog.get('files', [])
    if (catalog.get('schema_version') != 1 or catalog.get('kind') != 'darkwatch-gameplay-hd' or
            catalog.get('version') != '1' or catalog.get('texture_catalog_sha256') != recorded[metadata_name] or
            len(files) != len(expected) or {row['path']: row['size'] for row in files} != expected or
            any(not isinstance(row.get('sha256'), str) or len(row['sha256']) != 64 or
                any(char not in '0123456789abcdef' for char in row['sha256']) for row in files)):
        raise ValueError('HD download catalog is stale or invalid; rebuild the optional texture pack.')


def check_build(runtime, private_online=False):
    directory = 'build/xbexbe' if private_online else 'build/xbexbe-release'
    build = json.loads((REPO / directory / 'build-manifest.json').read_text(encoding='utf-8'))
    if private_online and (build.get('private_online') is not True or build.get('release_profile')):
        raise ValueError('Private package requires the explicitly enabled private online runtime.')
    if not private_online and build.get('release_profile') != RELEASE_PROFILE:
        raise ValueError('Package requires the quiet release-candidate runtime with strict installed assets.')
    if build.get('experimental_features'):
        raise ValueError('Experimental runtime features cannot be packaged for release.')
    sdk_patch = REPO / 'patches/xbexbe.patch'
    recorded_patch = build.get('toolchain', {}).get('build_patch', {}).get('sha256')
    if not sdk_patch.is_file() or sha(sdk_patch) != recorded_patch:
        raise ValueError('SDK patch differs from the runtime build; rebuild it first.')
    if sha(runtime) != build['executable']['sha256']:
        raise ValueError('Runtime differs from the recorded build; rebuild it first.')
    return build


def check_sources(plan, private_online=False):
    build = check_build(plan['payload/runtime/darkwatch_xbe.exe'], private_online)
    if 'payload/gameplay-hd-catalog.json' in plan:
        check_texture_catalog(plan['payload/gameplay-hd-catalog.json'], build)
    if 'payload/character-catalog.json' in plan:
        check_character_catalog(plan, build)
    for language, name in (('es', 'spanish'), ('fr', 'french'), ('de', 'german'), ('it', 'italian')):
        if f'payload/ps2-{name}-catalog.json' in plan:
            check_ps2_text(plan, build, language, name)
    if 'payload/portuguese-catalog.json' in plan:
        check_portuguese_text(plan, build)
    if 'payload/russian-catalog.json' in plan:
        check_translation(plan, build, 'ru', 'Russian')
    for name, source in plan.items():
        safe_relative(name)
        if not source.is_file() or source.is_symlink() or source.is_junction():
            raise ValueError('Missing or linked package input: ' + str(source))
    return build['executable']['sha256']


def check_ps2_text(plan, build, language, name):
    """Pin the PS2 import identities and the compiled translation-only reader."""
    catalog = json.loads(plan[f'payload/ps2-{name}-catalog.json'].read_bytes())
    files = catalog.get('files', {})
    expected = {'language_text.bin', 'assets/audioDlg.pck',
                'assets/Movies2.pck', 'assets/Movies3.pck', 'assets/Movies4.pck'}
    if (catalog.get('schema_version') != 1 or catalog.get('language') != language or
            not isinstance(files, dict) or set(files) != expected):
        raise ValueError(f'Expected a complete PS2 {name.title()} catalog.')
    for row in files.values():
        if (not isinstance(row, dict) or type(row.get('size')) is not int or not 0 < row['size'] <= 2 * 1024 ** 3 or
                not isinstance(row.get('sha256'), str) or len(row['sha256']) != 64 or
                any(c not in '0123456789abcdef' for c in row['sha256'])):
            raise ValueError('Invalid PS2 language resource identity.')
    if sum(row['size'] for row in files.values()) > 2 * 1024 ** 3 or files['language_text.bin']['size'] > 8 * 1024 ** 2:
        raise ValueError('PS2 language resources exceed the size limit.')
    if any(name in plan for name in ('payload/spanish-catalog.json', 'payload/spanish-text-catalog.json',
                                    f'payload/language/{language}/language_text.bin')):
        raise ValueError('Bundled game translations and older Spanish catalogs are not allowed.')
    source = 'xbexbe/src/common/language.cpp'
    recorded = {row['path']: row['sha256'] for row in build.get('host_sources', {}).get('files', [])}
    if recorded.get(source) != sha(REPO / source):
        raise ValueError('Language text reader differs from the runtime build; rebuild it first.')
    if language != 'es':
        source = f'xbexbe/src/common/language_{name}.h'
        if recorded.get(source) != sha(REPO / source):
            raise ValueError('Language menu copy differs from the runtime build; rebuild it first.')


def check_portuguese_text(plan, build):
    check_translation(plan, build, 'pt-BR', 'Portuguese')


def check_translation(plan, build, code, label):
    """Only the reviewed translated-text resource may accompany the fan catalog."""
    import language_pack
    import ps2_text
    raw = plan[f'payload/{label.lower()}-catalog.json'].read_bytes()
    catalog = language_pack.Catalog(raw)
    if catalog.language != code or set(catalog.files) != {'language_text.bin'}:
        raise ValueError(f'Expected a text-only {label} catalog.')
    row = catalog.files['language_text.bin']
    key = f'payload/{label.lower()}-text.zip'
    if code == 'ru':
        from prepare_ru_catalog import PACK_URL
        # Validate the separately published ZIP without adding it to either client.
        path = HERE / 'russian-text.zip'
        expected = {'asset_url': PACK_URL, 'asset_size': path.stat().st_size,
                    'asset_digest': 'sha256:' + sha(path)}
        if key in plan or json.loads(raw).get('download') != expected:
            raise ValueError('Russian download differs from the standalone translation ZIP.')
    else:
        path = plan[key]
    with zipfile.ZipFile(path) as archive:
        if archive.namelist() != ['language_text.bin'] or archive.infolist()[0].file_size != row['size']:
            raise ValueError(f'Unexpected {label} translation payload.')
        entry = archive.infolist()[0]
        mode = entry.external_attr >> 16
        if (entry.flag_bits & 1 or stat.S_ISLNK(mode) or
                (stat.S_IFMT(mode) and not stat.S_ISREG(mode)) or
                entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)):
            raise ValueError(f'Unsupported {label} translation entry.')
        text = archive.read('language_text.bin')
    if hashlib.sha256(text).hexdigest() != row['sha256'] or not text.startswith(ps2_text.MAGIC):
        raise ValueError(f'{label} text differs from its reviewed catalog.')
    recorded = {row['path']: row['sha256'] for row in build.get('host_sources', {}).get('files', [])}
    for name in ('language.cpp', f'language_{label.lower()}.h'):
        source = 'xbexbe/src/common/' + name
        if recorded.get(source) != sha(REPO / source):
            raise ValueError(f'{label} text reader differs from the runtime build; rebuild it first.')


def check_character_catalog(plan, build):
    """The importer must produce the exact archives accepted by this runtime."""
    import character_content
    import character_update
    catalog = character_content.catalog(plan['payload/character-catalog.json'].parent)
    recipe = plan.get('payload/' + character_update.RECIPE_NAME)
    if recipe is None or not recipe.is_file():
        raise ValueError('Character update recipe is missing from the package.')
    character_update.recipe(recipe.parent, character_content.base_catalog(catalog))
    source_name = 'xbexbe/src/common/character_content.cpp'
    recorded = {row['path']: row['sha256'] for row in build.get('host_sources', {}).get('files', [])}
    if recorded.get(source_name) != sha(REPO / source_name):
        raise ValueError('Character content admission differs from the runtime build; rebuild it first.')
    for name in ('body_weapon_grips.inc', 'body_reload_parts.inc'):
        shared = plan.get('payload/' + name)
        if shared is None or not shared.is_file() or recorded.get('launcher/' + name) != sha(shared):
            raise ValueError('Character pose constants differ from the runtime build; rebuild it first.')
    source = (REPO / source_name).read_text(encoding='utf-8')
    for name, pin in catalog['installed'].items():
        if name not in source or pin['sha256'] not in source or str(pin['size']) not in source:
            raise ValueError('Runtime and launcher character archive identities differ.')
    for character, pins in (('cassidy', character_content.REPAINT), ('tala', character_content.TALA_REPAINT)):
        for size, digest in pins.items():
            if sha(plan[f'payload/character-art/{character}-hands-{size}.dds']) != digest:
                raise ValueError('Packaged character repaint differs from the approved conversion.')


def disc_hashes(package):
    data = json.loads((package / 'payload/supported-disc.json').read_text(encoding='utf-8'))
    rows = data['files'].values() if isinstance(data['files'], dict) else data['files']
    return {row['sha256'] for row in rows}


def audit(package, expected, forbidden_hashes):
    """Check the exact payload and renamed original files before declaring it ready."""
    seen = set()
    files = {}
    for path in package.rglob('*'):
        if path.is_symlink() or path.is_junction():
            raise ValueError('Linked package entry: ' + str(path))
        if not path.is_file():
            continue
        name = path.relative_to(package).as_posix()
        safe_relative(name)
        if name.lower() in seen:
            raise ValueError('Duplicate package path')
        seen.add(name.lower())
        if name == 'package-manifest.json':
            continue
        if path.suffix.lower() in FORBIDDEN or path.name.lower() == 'hd-ui.pack':
            raise ValueError('Forbidden original or diagnostic payload: ' + name)
        digest = sha(path)
        if digest in forbidden_hashes:
            raise ValueError('Original disc file in package: ' + name)
        files[name] = digest
    if set(files) != set(expected):
        raise ValueError('Unexpected/missing package files: ' + repr(sorted(set(files) ^ set(expected))))
    for name, digest in expected.items():
        if files[name] != digest:
            raise ValueError('Changed package file: ' + name)
    return files


def assemble(output, private_online=False):
    if output.exists():
        raise ValueError('Use a new package directory; previous packages are never overwritten.')
    plan = sources(private_online)
    runtime_sha = check_sources(plan, private_online)
    online_enabled = private_online or check_build(plan['payload/runtime/darkwatch_xbe.exe'], private_online).get('online_enabled') is True
    output.mkdir(parents=True)
    for name, source in plan.items():
        dest = output / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, dest)
    for name, text in GENERATED.items():
        dest = output / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text, encoding='utf-8')
    files = {name: sha(output / name) for name in set(plan) | set(GENERATED)}
    audit(output, files, disc_hashes(output))
    if private_online:
        note = ('0.9.4 ONLINE CO-OP TEST CANDIDATE - NOT A PUBLIC RELEASE\n\n'
                'ONLINE PLAY IS EARLY / EXPERIMENTAL AND STILL HAS KNOWN ISSUES.\n'
                'Expect bugs and synchronization problems; online campaign play is not yet reliable.\n\n'
                'Online setup is integrated into Multiplayer > Online Co-op or Online Multiplayer.\n'
                'Select System Link for the current local-network tests.\n'
                'Known issue: Player Two enemy hits do not register reliably in campaign co-op.\n'
                'Enemy/event/cutscene and full ragdoll synchronization remain incomplete.\n'
                'Setup prepares shared campaign NPC/equipment networking for both content choices.\n'
                'All 18 campaign chapter keys are covered; full campaign gameplay is unverified.\n'
                'Windows startup and private paired gameplay were tested. This packaged candidate\n'
                'has not passed fresh-install gameplay or Linux/Proton live acceptance.\n'
                'Authenticated Xbox Live and separate-PC/internet tests remain deferred.\n'
                'Bounded diagnostic logging is enabled; no game files or accounts are included.\n'
                'Use a separate test installation and retain your saves.\n\n')
        (output / 'README.txt').write_text(note + (output / 'README.txt').read_text(encoding='utf-8'), encoding='utf-8')
        files['README.txt'] = sha(output / 'README.txt')
    elif online_enabled:
        note = ('ONLINE PLAY IS EARLY / EXPERIMENTAL AND STILL HAS KNOWN ISSUES.\n\n'
                'Online Co-op and Online Multiplayer are available in the Multiplayer menu.\n'
                'Player Two enemy hits may not register reliably. Enemy, ragdoll, event and\n'
                'cutscene synchronization remain incomplete. Full campaign parity is unverified.\n'
                'Authenticated Xbox Live, invitations and internet play remain unverified.\n'
                'Keep a backup of your saves when testing online play.\n\n')
        (output / 'README.txt').write_text(note + (output / 'README.txt').read_text(encoding='utf-8'), encoding='utf-8')
        files['README.txt'] = sha(output / 'README.txt')
    info = {'version': VERSION, 'complete': False, 'release_profile': PRIVATE_PROFILE if private_online else RELEASE_PROFILE,
            'online_enabled': online_enabled, 'runtime_sha256': runtime_sha, 'files': files}
    (output / 'package-manifest.json').write_text(json.dumps(info, indent=2) + '\n', encoding='utf-8')
    return info


def finalize(output, private_online=False):
    manifest = output / 'package-manifest.json'
    info = json.loads(manifest.read_text(encoding='utf-8'))
    expected = info['files']
    allowed = set(sources(private_online)) | set(GENERATED)
    if set(expected) != allowed or info.get('complete') or info.get('release_profile') != (PRIVATE_PROFILE if private_online else RELEASE_PROFILE):
        raise ValueError('Package is not a fresh assembled launcher candidate.')
    for name in (LAUNCHER, DIRECT_PLAY):
        if not (output / name).is_file():
            raise ValueError('Compile both launch executables before finalizing: ' + name)
    for name in (LAUNCHER, DIRECT_PLAY):
        expected[name] = sha(output / name)
    info['files'] = audit(output, expected, disc_hashes(output))
    info['complete'] = True
    manifest.write_text(json.dumps(info, indent=2) + '\n', encoding='utf-8')
    return info


def verify(output, private_online=False):
    info = json.loads((output / 'package-manifest.json').read_text(encoding='utf-8'))
    if not info.get('complete') or info['version'] != VERSION or info.get('release_profile') != (PRIVATE_PROFILE if private_online else RELEASE_PROFILE):
        raise ValueError('Incomplete launcher package')
    plan = sources(private_online)
    if set(info['files']) != set(plan) | set(GENERATED) | {LAUNCHER, DIRECT_PLAY}:
        raise ValueError('Package allowlist changed')
    build = check_build(output / 'payload/runtime/darkwatch_xbe.exe', private_online)
    runtime_sha = build['executable']['sha256']
    if info.get('online_enabled', False) != (private_online or build.get('online_enabled') is True):
        raise ValueError('Online feature admission differs from the built runtime.')
    if (info.get('runtime_sha256') != runtime_sha or
            info['files'].get('payload/runtime/darkwatch_xbe.exe') != runtime_sha):
        raise ValueError('Packaged runtime differs from the current build; assemble a new package.')
    return audit(output, info['files'], disc_hashes(output))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('assemble', 'finalize', 'verify'))
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--private-online', action='store_true')
    args = parser.parse_args()
    result = {'assemble': assemble, 'finalize': finalize, 'verify': verify}[args.action](args.output.resolve(), args.private_online)
    print(json.dumps({'action': args.action, 'package': str(args.output.resolve()),
                      'files': len(result.get('files', result))}))


if __name__ == '__main__':
    main()
