# Darkwatch: Darker Edition 0.9.1

**Online multiplayer is still experimental.** Player Two's hits can fail to
register. Enemies, ragdolls and campaign events can fall out of sync. Back up
your saves before testing. Authenticated Xbox Live remains unverified.

Download [Windows x64 or the native Linux AppImage](https://github.com/linkssy2/DarkwatchDarkerEdition/releases/tag/v0.9.1).
Supply your own supported Xbox disc image or extracted game files. The optional
0.7 HD texture pack remains compatible.

## Changes in 0.9.1

- Linux has a native x86-64 launcher and Vulkan game. Neither requires Wine or Proton.
- Original-character System Link co-op can load The Wrong Train with both players.
  Lobby rules now display readable separators. The guest can press Enter or
  Space on Ready without accidentally leaving the lobby.
- Cyrillic font rendering has been improved. The Russian translation can now be
  installed from a local file or downloaded in the launcher.

See the [release notes](docs/RELEASE-0.9.1.md) and [credits](CREDITS.md).

## Starting on Linux

Use x86-64 Linux with SSE4.1, a Vulkan graphics driver, Python 3.9 or newer,
libcurl.so.4, libcrypto.so.3, libpng16, zlib and a C/C++ runtime compatible with
Ubuntu 22.04. Make the AppImage executable before launching it.

```sh
chmod +x Darkwatch-Linux-x64.AppImage
./Darkwatch-Linux-x64.AppImage
```

Without FUSE, run `./Darkwatch-Linux-x64.AppImage --appimage-extract-and-run`.
For a fresh installation choose your disc image or extracted folder, choose
whether to install expanded characters, and select **Prepare Game**.

**Moving from 0.9.0** — Standalone users should close the old game, start the
AppImage and choose **Import previous install** before preparing a fresh install.
Select the old installation or its active `GameData` folder and choose **Copy
Game and Saves**. Provide the original ISO or extracted files if you previously
used the ISO directly. The importer requires an empty destination. Keep the old
installation until you have verified your profiles in-game.

RecompLauncher manages its own game data. Update the existing entry and choose
**Play**, then **Build Now** if prompted. The standalone launcher uses
`$XDG_DATA_HOME/darkwatch-darker-edition`, normally
`~/.local/share/darkwatch-darker-edition`.

## Languages

Close the game before installing a language. For offline Russian setup use the
[official Russian ZIP](https://github.com/linkssy2/DarkwatchDarkerEdition/releases/download/v0.9.1/Darkwatch-Darker-Edition-0.9.1-Russian-Translation.zip)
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
