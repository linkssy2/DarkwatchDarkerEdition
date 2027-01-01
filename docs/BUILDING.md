# Building from this source snapshot

This snapshot contains the maintained XboxXBERecomp integration. You must supply the supported original Xbox disc. Generated title
C++, the Xbox executable, game archives, videos and the assembled HD pack are
created locally and must not be committed or redistributed with this source.
Both player packages include compiled executables.

## Windows build requirements

- Windows x64, PowerShell 7, Git, CMake 3.25 or newer, and Ninja on `PATH`.
- Visual Studio 2022 C++ Build Tools with Clang, x64 tools and a Windows SDK.
  The native build wrapper discovers Visual Studio using `vswhere`.
- Python 3.12. The public build/import tools use the standard library.
- The exact disc revision identified in `config/xbexbe-toolchain.json` and
  `launcher/supported-disc.json`. A different revision is rejected.
- For the launcher, .NET Framework 4.8 with its C# compiler and WPF assemblies.

Use a short writable checkout path. Commands below run from its root in
PowerShell 7. These instructions describe the checked-in build closure, but a
clean-machine build of this public snapshot has not yet been validated.

## Import your disc for development

```powershell
py -3.12 -m venv .venv
.venv/Scripts/python.exe tools/intake.py extract 'C:/path/to/Darkwatch.xiso' --output game_files --analysis analysis
```

The intake command defaults to a trimmed XISO game partition at offset zero.
For a full Xbox image whose game partition is at `0x18300000`, add
`--partition-offset 0x18300000`. The end-user launcher detects these two layouts
automatically. The `.iso` or `.xiso` filename extension does not identify the
layout. Extraction reads the input and records local file hashes; it does not
alter the disc image. Raw development extraction retains the original selectors.
The launcher's import prepares War Train, Splitter selectors and character/co-op
resources locally after verifying the original files. Use that import when
testing character selection; raw extraction retains the original resources.

## Build the runtime

```powershell
./scripts/build-xbexbe.ps1
./scripts/build-xbexbe.ps1 -Release -Online
```

The first build fetches the pinned XboxXBERecomp checkout, applies
`patches/xbexbe.patch`, fetches its dependencies, generates title C++ from your
XBE, and builds the development runtime. The release build uses a separate
object/output directory and reuses those dependency source checkouts. Running
`-Release` before the first build currently fails because those checkouts do not
exist. `dependencies.lock.json` records the retained Windows dependency pins and
separate native Linux revisions.

`-Stage Recompile` regenerates title code without rebuilding the runtime.
`-Stage Symbols` records a signature-scan comparison without replacing the
maintained configuration. Do not edit generated C++ to change the port; maintain
hooks in `xbexbe/src/common/` and the configuration, or update the SDK patch.

Outputs include `build/xbexbe-release/darkwatch_xbe.exe`,
`darkwatch_hd_ui_builder.exe` and a local provenance manifest. The build also
assembles `hd-ui.pack` from your original `packfile.pck` and the approved
enhancement images. The assembled pack is private build output. The release
profile disables routine diagnostics but retains bounded fatal-error reporting.

## Build the portable launcher package

The packaging script still has build-machine provisioning assumptions. Before
running it, adjust the constants at the top of `launcher/package.py` to your
local generic dependencies:

- `PYTHON`: an unmodified embedded Python 3.12.10 x64 distribution with the
  files listed in `PYTHON_FILES`, including its license, OpenSSL and libffi.
- `VS` and `CRT`: your licensed Visual Studio installation and its x64
  `Microsoft.VC143.CRT` redistributable directory. Version 0.1 was packaged with
  MSVC redist `14.44.35112`.
- The two Visual C++ redistribution notice paths in `sources()`: provide the
  corresponding notices for your licensed redist. The retained local defaults
  reference a sibling development folder, **not another game's code or assets**.

Those generic dependency binaries are not included in the source repository.
Do not copy a neighboring game's source or payload to satisfy these paths.
The public source is therefore not yet a one-command clean-machine packager.
After provisioning and a successful release runtime build:

```powershell
./scripts/build-launcher.ps1 -Output 'C:/build-output/Darkwatch-0.9.4'
```

The output directory must not already exist. The script builds both launcher
EXEs and validates an explicit package allowlist. It includes approved
enhancement PNGs, authored Cassidy/Tala hand repaints and edited branding, while
original disc files, character archives and assembled packs are excluded. Import and shader preparation happen locally
when the player supplies their disc. Keep all package files together.

## Native Linux x86-64

The 0.9.4 launcher, game and HD UI builder run natively. To reproduce this
build, first complete the Windows runtime build above. Make its project tree
available under Linux, including `game_files/`, the matching
`build/xbexbe-release/build-manifest.json`, `xbexbe/generated/game/`, SDK
checkouts and `build/xbexbe/_deps/`. Use the same paths relative to the
project root. Keep source bytes and line endings unchanged. The native helper
verifies every shared translation file, the disc revision and the SDK patch.

Use x86-64 Linux with Clang 22, LLD, CMake 3.22+, Python 3.9+, Ninja, git, patch,
pkg-config, Vulkan, FAudio, OpenSSL, libcurl and libpng development packages.
Install SDL desktop development dependencies, patchelf and squashfs-tools.
Use a separate native build directory on a Linux filesystem. From the
project root, run

```sh
python3 -B scripts/build_native_linux.py --bootstrap --verify-only
python3 -B scripts/build_native_linux.py --jobs 4
python3 -B -m unittest discover -s tests -p 'test_native_linux*.py'
python3 -B -m unittest discover -s tests -p 'test_xbexbe_linux_audio.py'
```

Only `--bootstrap` fetches missing source checkouts. Omit it on subsequent
offline builds. The script checks the revisions in `dependencies.lock.json`
and refuses to overwrite existing modified checkouts. It runs CTest and
records the input hashes, native sources and three output hashes in
`~/darkwatch-native/build/native-inputs.json`.

The Linux runtime uses the shared TGP482 SDK with the Vulkan and SPIR-V
implementation from digitalpigskin/XboxXBERecomp. CMake applies
`patches/xbexbe-linux.patch` to build-directory copies. Linux compiles shaders
on demand and uses depth-based screen-space ambient occlusion. Results can
differ from Windows XeGTAO.

### Package the AppImage

The packager expects the Ubuntu-style x86-64 paths for FAudio, stb, SDL2,
and their license notices. Supply the x86-64
[AppImage type-2 runtime](https://github.com/AppImage/type2-runtime)
at revision `fedfad51acc2860b2916a1eef32ba4a500ff31ef` in
`~/darkwatch-native/deps/runtime-x86_64` and its LICENSE in
`~/darkwatch-native/deps/appimage-license.txt`. The packager checks both
SHA-256 pins. Use a new destination directory for every run.

```sh
python3 -B scripts/package_native_linux.py \
  --appimage-deps "$HOME/darkwatch-native/deps" \
  --destination "$HOME/darkwatch-native/package-0.9.4"
```

Verify `audit.json` against the resulting `Darkwatch-Linux-x64.AppImage`.
The fallback tarball contains the same native files and `Darkwatch.sh`.
The historical Proton wrapper in `launcher/linux/` is kept for reference.
The native setup and migration code lives in `launcher/native_linux/`.
Run the standalone launcher with no arguments to choose **Install location**.
For terminal use, pass an absolute path to a dedicated game directory.
These examples are independent alternatives. The first two need empty destinations.

```sh
./Darkwatch-Linux-x64.AppImage --prepare --game "/path/to/disc.iso" --install-dir "/path/to/new-game"
./Darkwatch-Linux-x64.AppImage --copy-install "/path/to/empty-folder"
./Darkwatch-Linux-x64.AppImage --use-install "/path/to/prepared-game"
```

Setup writes the standalone folder preference after a successful install, copy
or verification. The launcher reads it from
`$XDG_DATA_HOME/darkwatch-darker-edition-location.json`, normally under
`~/.local/share`. RecompLauncher sets its own managed path.

## Tests

For isolated launcher tests from a clean checkout, provision the Linux TOML
dependency first. The native bootstrap step above checks out the pinned
`hukkin/tomli` commit from `dependencies.lock.json` at
`third_party/tomli-linux/`. The native payload checks require its license
and Python sources even when the tests run on Windows.

The selected public tests use synthetic discs, host protocols and controlled
input state. They do not start Darkwatch or require a private gameplay capture.
From a developer shell with the native compiler on `PATH`:

```powershell
.venv/Scripts/python.exe -m unittest discover -s tests -p 'test_*.py' -v
```

The native tests need the first build's patched SDK and dependency checkouts.
Optional camera tests also use the local disc extraction and regenerated
functions. Install Python's capstone package for their disassembly checks.
Some fixtures also use the standard VS2022 Build Tools installation path;
adjust their compiler constant for a nonstandard installation. Missing tools
may cause skips: a skipped test is not verification. Launcher fixtures compile
harmless test workers and exercise WPF offscreen; they do not launch the game.

Private tests that contain original instruction windows, generated guest
function bodies or captured shader data are deliberately omitted. The public
suite does not establish full campaign fidelity, physical controller behavior,
or complete shader coverage.

## Publishing matching updates

Use the same audited source, tag, filenames and artifact bytes on both
hosts. GitHub assets must be attached to a published stable release in
`linkssy2/DarkwatchDarkerEdition` with the size and SHA-256 digest
available through the releases API. Check the GitLab asset links separately.
The standalone Windows launcher can retry interrupted transfers on the
other host only for matching releases. Linux opens the corresponding
release page. Test host failures with `tests/test_dual_release.py`.

For managed installations, include the platform-specific RecompLauncher
profile and `managed_saves.py`. Omit the optional `repo` field so either
listing can use the profile. Test managed setup, Play, settings and backups
separately from standalone updates.

### GitLab assets

Use a stable version tag such as `v0.9.4` on the source commit. Store the
player files in Git LFS under that tag's folder on the `release-assets`
branch. For each release link, use the exact filename as the link name and
pin its URL to the full asset commit. The Windows name is
`Darkwatch-Darker-Edition-0.9.4-Windows-x64.zip` for this release.
The native Linux name stays `Darkwatch-Linux-x64.AppImage`.

The standalone check reads the public releases of project `90892739`.
For newer releases it reads the Git LFS pointer from the same commit
to obtain the expected file size and SHA-256. A moving branch URL, a
different project, or a mismatched version directory will fail validation.
Confirm the links work without authentication before announcing an update.

## Russian text and subtitles

Both player packages include `launcher/russian-catalog.json`. The launcher
can fetch the separate Russian translation or verify an offline ZIP or BIN. To publish the text,
attach the exact bytes of `launcher/russian-text.zip` under the asset name
specified by the catalog. This ZIP stays in the developer source for rebuilds.
When changing the translation, set PACK_VERSION and PACK_COMMIT in the compiler.
The catalog pins the URL, size and SHA-256 of the matching release asset.
The game builds Cyrillic glyphs from the player's font artwork. English
speech and text embedded in movies remain unchanged.

Edit the 2,813 native text contexts in `tools/russian-translation.json`.
Keep the opaque IDs, substitutions, line breaks and button tokens intact.
Close a button token before punctuation, as in `^Melee^,`. The PC menu
strings are in `xbexbe/src/common/language_russian.h`. The glyph mapping is
in `russian_encoding.h` in that directory.

To regenerate the pack from an unmodified local game extraction and verify
the result, run these commands before building the launcher.

```powershell
.venv/Scripts/python.exe -B -X utf8 tools/prepare_ru_catalog.py game_files/packfile.pck
.venv/Scripts/python.exe -B -X utf8 -m unittest discover -s tests -p test_russian_catalog.py -v
```

The native context check requires `game_files/packfile.pck`. The editable
translation and ZIP parity check works without disc files.


## Character and optional texture content

`launcher/character_*.py` reconstructs the three character archives from the
verified own-disc import. `character-catalog.json` pins source resources and
prepared output identities; it contains no model, animation or voice payloads.
Living Cassidy hand repaints are separate authored enhancement images. Spectral
body and hand resources are derived locally from the supplied disc. Do not substitute
prebuilt development archives into the Windows package.

`gameplay-hd-catalog.json` identifies the optional texture download. Its pixels
are not in this source snapshot. `tools/package_gameplay_hd.py` validates and
packages separately provisioned replacements, stripping original native bytes
from the distribution format. It cannot recreate an external texture pack from
metadata alone. `xbexbe/config/gameplay_hd_assets.json` and the compiled header
contain matching/fingerprint metadata, not textures.

The maintained native address-key headers are included as metadata. Original
native body/byte regression fixtures and private acceptance recordings remain
excluded. Synthetic source tests do not establish live gameplay acceptance.

Version 0.9.2 retains the original SDK pin for translation and uses a separate
Linux platform patch. Source checks cover the exported synthetic suite and
native host fixtures. A clean-machine rebuild and a full campaign run require
separate verification.

Spanish, French, German and Italian text, mapped dialogue and compatible movie
audio are generated locally from the player's supported PAL PS2 SLES-53564 disc.
The catalogs store size/hash metadata and project-authored text corrections.
No original PS2 text tables, ISO, executable, resource archives, speech or movies
are included. `tools/prepare_ptbr_catalog.py` can prepare the reviewed Brazilian
Portuguese adaptation from the pinned fan-mod input and the user's discs.
Its exact translated-text-only ZIP is also included for launcher packaging,
with attribution and provenance. It contains no original English table or media.

The existing five-part 0.7 optional HD download remains compatible. Existing
users can keep it. The current release build excludes development-only activation
paths and defaults diagnostics to off. Use the `-Release -Online` command shown
above for player packages.

## Fresh-install content choice

Original playable characters/models/animations are the default. Enable the
expanded characters, enhanced models and animations checkbox before a fresh
import to prepare that content. Existing installations preserve their choice;
switching content profiles requires a separate fresh installation. Optional HD
gameplay textures are separate from this choice.

Version 0.9.2 original-only installations remain first-person and use original
playable models and animations. Campaign/co-op skip the expanded character
picker; versus retains the original Troopers. Enhanced preparation preserves
the approved model/animation output hashes. Preparation workers keep resource
bytes outside serialized metadata and verify their original checksums after
reconstruction. Completed archives must still match their approved checksums.
