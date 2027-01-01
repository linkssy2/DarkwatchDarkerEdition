# Darkwatch: Darker Edition 0.9.3

This release moves standalone update checks and Russian text downloads to
GitLab. Both platforms keep their 0.9.2 game runtime. You still need your
own supported Xbox copy of Darkwatch.

## Upgrading from 0.9.2

**Download the new launcher manually once.** Older launchers cannot find
GitLab releases. Close the game and launcher and back up your saves first.

- **Standalone Windows** — Extract the entire Windows ZIP over the existing
  launcher folder. Keep `GameData` and `assets`. Start
  `Darkwatch Darker Edition.exe`. The launcher checks GitLab on startup.
  You can retry with **Check for updates**. **Install update** downloads
  and verifies a newer package before applying it.
- **Linux and Steam Deck** — Replace the old AppImage, make it executable,
  and leave your game and save folders in place. Select **Check for updates**
  to find a newer AppImage. When available, **Open GitLab release** takes
  you to the download page. You can also run
  `./Darkwatch-Linux-x64.AppImage --check-updates`.
- **RecompLauncher** — Keep your existing library entry. The manager handles
  its own installations and updates.

The Russian translation remains optional. Both launchers can fetch it from
GitLab or install the verified translation ZIP from a local file. Existing
translations and HD textures do not need to be reinstalled.

**Online multiplayer is still experimental.** Player Two's hits may fail
to register. Enemies, ragdolls and campaign events can fall out of sync.
Authenticated Xbox Live and internet invites remain unverified.
