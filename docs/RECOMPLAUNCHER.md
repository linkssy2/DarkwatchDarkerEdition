# RecompLauncher integration

Both the Windows ZIP and the native Linux AppImage supply a RecompLauncher manifest. Windows uses the packaged Python environment for setup and launch. On Linux, the AppImage launches the native Vulkan game without Wine or Proton.

## Set up the game

1. Supply your own supported Xbox copy of Darkwatch. Windows accepts `.iso` and `.xiso` images and checks for `default.xbe` before preparation. Linux also accepts a folder of extracted files. Preparation verifies the game files on both platforms.
2. Choose whether to install expanded characters, enhanced models and animations. The default is the original characters and animations. This choice applies to fresh installations. Updates preserve it.
3. If you have the optional HD gameplay texture pack, select the ZIP or the first `.zip.001` file. Keep all the parts in the same directory. If any part is missing, restore it or clear the optional input and retry. Enable **HD Textures** in Graphics.
4. Select **Play** and choose **Build Now** if prompted. After successful import, the managed installation can run without the source image. Play starts the game directly.

Thanks to [Xarishark](https://github.com/Xarishark) for the Windows manifest improvements in [PR #80](https://github.com/linkssy2/DarkwatchDarkerEdition/pull/80), including the XISO picker, disc check, system requirements, Play behavior and logs folder.

## Updates and saves

RecompLauncher owns updates for managed installations. Update the existing library entry to reuse its prepared files, settings and saves. If you still see the old version, refresh the catalog and check again.

The managed version directory is `{data}/GameData/versions/00000000000000000000000000000066`. Both manifests register the `hdd` directory and `darkwatch_xbe_settings.toml` for backups. The settings editor exposes VSync, HD HUD and frame limit. Additional graphics and control settings are available in the game.

The **Install location** option belongs to the standalone Linux launcher.
For managed copies, set storage in RecompLauncher. The native launcher ignores
the standalone preference on managed launches.

The 0.9.0 Linux Proton package and the new AppImage use different layouts. A managed update keeps the same data directory. If you previously used the standalone Proton package, follow the [standalone migration instructions](../README.md#starting-on-linux) before setting up a new installation. Keep your old files until you've checked your saved profiles.

## Verification

The 0.9.1 Windows tests exercised the packaged manifest commands with a supported XISO and an unrelated Xbox image. On Linux, a private RecompLauncher feed exercised a clean installation and a managed upgrade from 0.9.0 through saved gameplay under WSL with software Vulkan.
