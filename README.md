# Darkwatch: Darker Edition 0.9.4

**Online multiplayer is still experimental.** Player Two's hits can fail to
register. Enemies, ragdolls and campaign events can fall out of sync. Back up
your saves before testing. Authenticated Xbox Live remains unverified.

Get the Windows x64 ZIP or native Linux AppImage from
[GitLab](https://gitlab.com/linkssy4/darkwatch-darker-edition/-/releases)
or [GitHub](https://github.com/linkssy2/DarkwatchDarkerEdition/releases).
Check the version on the release page. Supply your own supported Xbox disc
image or extracted game files. The 0.7 HD texture pack remains compatible.

## Updating

Back up your saves and settings before updating. Standalone launchers from
0.9.4 check both hosts. If one is unavailable, the other can still offer a
compatible update. A mismatch in size or SHA-256 for the same release stops
the update.

- **Windows** — Use **Check for updates** and **Install update**. If your old
  launcher cannot find the update, close the launcher and game and extract the
  complete ZIP into the existing 0.9.x folder. Keep `GameData` and `assets`.
- **Native Linux and Steam Deck** — Open the release page from **Check for
  updates**, download the new AppImage, verify it against `SHA256SUMS.txt`,
  replace the old AppImage and make it executable. Keep your data folder.
- **RecompLauncher** — Update the existing library entry. Managed installations
  leave updates to RecompLauncher. See [setup and backups](docs/RECOMPLAUNCHER.md).

See the [release notes](docs/RELEASE-0.9.4.md) and [credits](CREDITS.md).

## Starting on Linux

Use x86-64 Linux with SSE4.1, a Vulkan graphics driver, Python 3.9 or newer,
libcurl.so.4, libcrypto.so.3, libpng16, zlib and a C/C++ runtime compatible with
Ubuntu 22.04. Make the AppImage executable before launching it.

```sh
chmod +x Darkwatch-Linux-x64.AppImage
./Darkwatch-Linux-x64.AppImage
```

Without FUSE, run `./Darkwatch-Linux-x64.AppImage --appimage-extract-and-run`.
To update from native 0.9.1 or 0.9.2, close the game and replace the AppImage. Keep the data
folder and your saves. No import is needed for an existing native installation.

**Choosing storage** — In the standalone launcher, choose **Install location**
during setup or from the Play screen. Browse to the drive or drop a folder
into the window. Check the full path before continuing. You can also type it.

- **Use for new install** selects an empty folder for a fresh game. Choose your
  disc image or extracted folder, decide whether to install expanded characters
  and select **Prepare Game**.
- **Copy game and saves** copies the current game to an empty folder and
  verifies it before switching. The original stays intact. Check your profiles
  in the new location before removing the old copy to free up space.
- **Use existing game** checks a folder you already moved. Select the one
  containing `native-linux-ready.json`. If the drive is disconnected, reconnect
  it and choose this option again.

Keep the drive connected while playing. No symbolic link is required. An
existing link to the whole data folder can still be used. Keep the individual
archives and saves together inside that folder.

**Moving from 0.9.0** — Standalone users should close the old game, start the
AppImage and choose **Import previous install** before preparing a fresh install.
Select the old installation or its active `GameData` folder and choose **Copy
Game and Saves**. Provide the original ISO or extracted files if you previously
used the ISO directly. The importer requires an empty destination. Keep the old
installation until you have verified your profiles in-game.

RecompLauncher manages its own game data. Update the existing entry and choose
**Play**, then **Build Now** if prompted. By default the standalone launcher uses
`$XDG_DATA_HOME/darkwatch-darker-edition`, normally
`~/.local/share/darkwatch-darker-edition`.

## Languages

Close the game before installing a language. For offline Russian setup use the
[official Russian ZIP](https://gitlab.com/linkssy4/darkwatch-darker-edition/-/raw/cf8ed7dfa21f22c853bfee6f7961060a2dfc0982/v0.9.2/Darkwatch-Darker-Edition-0.9.2-Russian-Translation.zip?inline=false)
or its extracted `language_text.bin`. The launcher verifies the translation.

- **Windows** — In **Manage**, choose **Install Russian From File** or
  **Download and Install Russian**. Select **Русский** under **Game Language**.
- **Native Linux** — Under **Russian text**, choose **Install from file** or
  **Download and install**. From a terminal, pass the official ZIP or BIN path
  to `./Darkwatch-Linux-x64.AppImage --install-russian "/path/to/language_text.bin"`.

Enable **Графика → Субтитры** for dialogue with subtitle cues. The translation
keeps the original voices, text embedded in movies, launcher and account Guide.

Для установки без интернета закройте игру и выберите официальный ZIP-архив
перевода или файл `language_text.bin`. В Windows откройте **Manage → Install
Russian From File**, затем выберите **Русский** в списке **Game Language**.
В Linux выберите **Russian text → Install from file**. Субтитры можно включить
в разделе **Графика → Субтитры**. Озвучка остаётся английской.

Brazilian Portuguese is also a text translation. Spanish, French, German and
Italian can use text, dialogue and compatible movie voices imported from your
supported PAL PS2 disc.

## Building

Follow the [build instructions](docs/BUILDING.md) and [code map](docs/CODE_MAP.md).
Both platforms use the same Xbox translation generated locally from the
supported disc. The repository excludes original game data, generated game code,
assembled texture packs, caches, saves and captures.
