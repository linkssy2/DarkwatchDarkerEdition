# Darkwatch: Darker Edition 0.9.1

**Online multiplayer is still experimental.** Player Two's hits can fail to register. Enemies, ragdolls, campaign events and cutscenes can fall out of sync. Authenticated Xbox Live and internet invites remain unverified. Back up your saves before testing.

## What changed

- Linux now has a native x86-64 launcher and Vulkan game in one AppImage. Both run without Wine or Proton.
- Fixed a loading stall in System Link co-op on The Wrong Train when both players use the original characters. Versus lobby settings now use readable separators. Enter and Space on Ready no longer disconnect the guest.
- Smoothed the Russian menu lettering and added offline Russian installation on Windows and Linux. Thanks to Beat for suggesting both improvements.
- Windows RecompLauncher now recognizes `.xiso` as well as `.iso`, checks for `default.xbe` and explains what Play does, what the game requires and where to find logs. Thanks to [Xarishark](https://github.com/Xarishark) for [PR #80](https://github.com/linkssy2/DarkwatchDarkerEdition/pull/80).

## Install or update

Supply your own supported Xbox disc image or extracted files. Keep a backup of your current installation until you have checked your profiles.

- **Windows** — Use the launcher's updater or extract the Windows x64 ZIP. If you use RecompLauncher, update the existing entry there.
- **Native Linux** — Download `Darkwatch-Linux-x64.AppImage`, run `chmod +x Darkwatch-Linux-x64.AppImage`, then start it. If FUSE is unavailable, run `./Darkwatch-Linux-x64.AppImage --appimage-extract-and-run`.
- **Moving from standalone Linux 0.9.0** — The old Proton launcher can't perform this conversion automatically. Close the old game. Before preparing a fresh installation, open the AppImage and choose **Import previous install**. Select the old installation or its active `GameData` folder, then **Copy Game and Saves**. If you played directly from an ISO, supply the ISO or extracted game files again. The destination must be empty.
- **Linux with RecompLauncher** — Update the existing entry, select **Play** and choose **Build Now** if prompted. RecompLauncher manages the game data.

## Optional Russian translation

Close the game. Use the launcher's download option or choose the separate **Russian Translation ZIP** from this release. Both launchers also accept the official `language_text.bin` extracted from that ZIP. You don't need to copy files into the game directory.

- **Windows** — Choose **Manage → Install Russian From File**, then **Game Language → Русский**.
- **Linux** — Choose **Russian text → Install from file** or drop the ZIP or BIN onto the prepared launcher. Installation selects Russian.

Для установки без интернета выберите архив перевода или файл `language_text.bin`. В Windows откройте **Manage → Install Russian From File**, затем выберите **Русский** в списке **Game Language**. В Linux выберите **Russian text → Install from file**. Субтитры включаются в разделе **Графика → Субтитры**. Озвучка остаётся английской.
