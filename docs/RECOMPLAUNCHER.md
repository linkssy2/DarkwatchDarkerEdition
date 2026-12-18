# RecompLauncher integration

Both release archives include a root `recomplauncher.json` and entry script.
RecompLauncher runs the packaged Python on Windows and through Proton on Linux.
The integration reuses the standalone launcher's ISO validation, transactional
preparation, content verification and shader preparation.

Setup asks for the supported original Xbox Darkwatch ISO. Expanded characters,
enhanced models and animations are optional and off by default. This is a fresh
installation choice; subsequent preparation preserves the installed choice.
Original game files are never distributed with the package.

For HD gameplay textures, select the optional texture archive during setup.
Choose the complete ZIP or the first `.zip.001` with all parts in the same
folder. Preparation imports the game first, then verifies and installs the
pack. If a part is missing, restore it and retry setup or clear the optional
input. Enable **HD Textures** in Graphics. For existing managed installs,
use RecompLauncher launch options once with `--install-hd-textures "FULL_PATH"`
and remove the option afterward. The standalone launcher uses separate data.

Managed data lives under `RECOMPLAUNCHER_DATA/GameData`. A fixed managed version
directory keeps settings and saves at stable paths for the external launcher's
settings editor and backup system. Backups cover the HDD save directory and
settings TOML, not prepared game archives. Settings currently expose VSync,
HD HUD and frame limit; other settings remain available in the game.

Preparation can repeat without the ISO after a successful import. It verifies
the existing installation and applies bundled content/runtime updates when
needed. The completion marker is written only after success. An interrupted
initial import is retained under `preserved-user-data` before retry; saves from
that partial installation are copied into the replacement.

The managed entry point refuses to run without the external data directory.
It does not migrate a standalone installation or silently change its saves.
Normal standalone installs retain their existing directory layout and updater.
When `RECOMPLAUNCHER=1`, release checking/downloading is disabled in our launcher
so RecompLauncher owns package updates. Interrupted updater recovery is retained.

## Upgrade compatibility

The published 0.8.2 standalone updater rejects additional root files. Therefore
it cannot automatically install a package containing this manifest. A manual
package replacement (keeping GameData) or a separately planned compatibility
transition is required for that first upgrade. The new updater accepts older
packages and verifies the new integration files, including identical root and
Windows-subdirectory copies in Linux archives. Do not claim seamless 0.8.2
in-app upgrading when publishing this layout.

## Verification

Focused tests: `test_recomplauncher.py`, `test_launcher_setup.py`,
`test_release_check.py`, `test_release_download.py`, `test_release_update.py`,
`test_launcher_ui.py`, `test_linux_launcher.py`, `test_linux_package.py`.
The official JSON schema is retained with test evidence under
`analysis/recomplauncher-issue66`. Synthetic transaction tests are separate from
real-disc preparation, Windows runtime acceptance, and Linux/Proton acceptance.
RecompLauncher's Developer tools can add the extracted package as a local build
for final setup, settings and save-backup acceptance without publishing.

## Quiver compatibility check (2026-12-03)

The installed Quiver 3.5.1 updater successfully applied the new archive over an
isolated 0.8.2 installation. Ten copied real save/settings/metadata files and
four other user-file fixtures retained identical hashes. The new launcher still
resolves the original active save directory. Quiver's actual asset matcher
accepts the established Windows-x64 release naming across a version increment.
The standalone 0.8.2 updater limitation above does not apply to this tested Quiver
path. A new published version and catalog asset are still required before users
can receive it through Quiver. The next release's live catalog flow, Quiver 4.0
runtime, and Linux were not tested. See analysis/quiver-update-20261203.
