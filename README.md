# Darkwatch: Darker Edition 0.9.0 source

**Online multiplayer is still experimental.** Joining players may see hits
fail to register. Campaign events, enemies and ragdolls can fall out of sync.
Back up your saves before testing. Authenticated Xbox Live remains unverified.

Download the [Windows or experimental Linux/Proton build](https://github.com/linkssy2/DarkwatchDarkerEdition/releases/tag/v0.9.0).
Both packages use the same Windows game runtime. New players need their own
supported Xbox disc image or extracted game files. Existing installations can
update through the launcher. The optional 0.7 HD pack remains compatible.

## Changes in 0.9.0

- Russian menus, in-game text and subtitles are available as an optional
  download from the launcher. Cyrillic letters use the game's own font artwork.
- Single-player Gunslinger supports cheats. Unlock All Chapters opens Gunslinger
  from Extras. Unlock Concept Art shows the 17 gallery entries until you
  turn it off or exit. Deadeye clears of The Right Train now qualify for
  the Showdown Animatic.
- The game prepares several graphics pipelines during level loading to reduce
  first-use stutter. Other changes cover audio recovery, pitch handling,
  file reads, thread waits, graphics resource handling and gamma updates.
- Setup retries shader preparation once if startup exits silently and reports
  more specific failures. Enhanced character preparation can recover from a
  worker decoding error while retaining archive checks.

See the [release notes](docs/RELEASE-0.9.0.md) and
[credits](CREDITS.md).

## Languages

With the game closed, use **Manage → Download and Install Russian** on
Windows and select **Русский** under **Game Language**. On Linux use
**Manage installation → Download and Install Russian**, then **Language →
Русский**. Enable **Графика → Субтитры** for dialogue with subtitle cues.
The launcher downloads the [separate language ZIP](https://github.com/linkssy2/DarkwatchDarkerEdition/releases/download/v0.9.0/Darkwatch-Darker-Edition-0.9.0-Russian-Translation.zip) from GitHub and verifies the file before installation. After that you can play offline.
The optional pack leaves voice recordings, text embedded in movies, the
launcher interface and the separate account Guide unchanged.

Для установки закройте игру, откройте **Manage**, нажмите **Download and Install
Russian** и выберите **Русский** в списке **Game Language**. Чтобы видеть
реплики, включите **Субтитры** в меню **Графика**. Озвучка остаётся английской.

The Brazilian Portuguese adaptation also provides text only. For Spanish,
French, German and Italian, import text, dialogue and compatible movie voices
locally from your supported PAL PS2 disc.

## Building

Start with the [build instructions](docs/BUILDING.md) and
[code map](docs/CODE_MAP.md). The player runtime uses
`./scripts/build-xbexbe.ps1 -Release -Online` after the initial dependency build.
This snapshot contains the host integration and pinned SDK patch. It excludes
the original game files, generated game C++, installed HD pack, saves,
caches and private captures. Supply your own supported disc to regenerate
title code locally. Source checks alone do not establish a clean-machine
rebuild or full multilingual campaign coverage.
