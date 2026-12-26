# Darkwatch: Darker Edition 0.9.2

**Online multiplayer is still experimental.** Player Two's hits can fail to
register. Enemies, ragdolls and campaign events can fall out of sync. Back up
your saves before testing. Authenticated Xbox Live remains unverified.

Download [Windows x64 or the native Linux AppImage](https://github.com/linkssy2/DarkwatchDarkerEdition/releases/tag/v0.9.2).
Supply your own supported Xbox disc image or extracted game files. The optional
0.7 HD texture pack remains compatible.

## Changes in 0.9.2

- Choose where the standalone Linux launcher stores your game and saves.
  You can install directly to a microSD card, copy your current game or select
  a folder you already moved.
- A complete installation moved to another drive can be verified without
  the original disc. If the drive is missing, the launcher offers to reconnect
  or select another folder.

See the [release notes](docs/RELEASE-0.9.2.md) and [credits](CREDITS.md).

## Starting on Linux

Use x86-64 Linux with SSE4.1, a Vulkan graphics driver, Python 3.9 or newer,
libcurl.so.4, libcrypto.so.3, libpng16, zlib and a C/C++ runtime compatible with
Ubuntu 22.04. Make the AppImage executable before launching it.

```sh
chmod +x Darkwatch-Linux-x64.AppImage
./Darkwatch-Linux-x64.AppImage
```

Without FUSE, run `./Darkwatch-Linux-x64.AppImage --appimage-extract-and-run`.
To update from 0.9.1, close the game and replace the AppImage. Keep the data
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
[official Russian ZIP](https://github.com/linkssy2/DarkwatchDarkerEdition/releases/download/v0.9.2/Darkwatch-Darker-Edition-0.9.2-Russian-Translation.zip)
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
