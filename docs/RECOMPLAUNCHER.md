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

Both profiles use the same save order. Relative to
`{data}/GameData/versions/00000000000000000000000000000066`, the first slot
backs up `hdd/E` and the second backs up `darkwatch_xbe_settings.toml`.
The settings editor includes VSync, HD HUD and the frame limit.

An older backup may restore a second `E` inside `hdd/E`. On managed setup or
Play, the launcher moves missing saves into place. It keeps conflicting
containers and any restored `partition0.img` account image in separate
`hdd/preserved-restore-*` folders outside the save slot. Keep those folders
until you have checked your profiles. Restored trees must be ordinary files
and folders without symbolic links.

Neither platform pins the optional `repo` field. This lets the same package
work with either release listing. The manager controls updates when it
starts the game. Standalone copies check GitHub and GitLab independently.

The **Install location** option belongs to the standalone Linux launcher.
For managed copies, set storage in RecompLauncher. The native launcher ignores
the standalone preference on managed launches.

The 0.9.0 Linux Proton package and the new AppImage use different layouts. A managed update keeps the same data directory. If you previously used the standalone Proton package, follow the [standalone migration instructions](../README.md#starting-on-linux) before setting up a new installation. Keep your old files until you've checked your saved profiles.

## Verification

Check the manifest in each built package against the
[RecompLauncher SDK](https://github.com/elripalda/RecompLauncher/blob/main/docs/ADD-SUPPORT.md).
Exercise game input validation, direct Play, settings changes and save recovery
with a disposable data folder. A local test cannot verify cloud sync or the
public catalog score.
