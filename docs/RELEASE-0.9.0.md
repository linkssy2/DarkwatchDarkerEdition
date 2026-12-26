## Darkwatch: Darker Edition 0.9.0

**Online multiplayer is still experimental.** Expect bugs in campaign events, enemy and ragdoll synchronization, hit registration for joining players, and session stability. Keep a backup of your saves before testing online play.

### Languages

- Added an optional Russian translation for menus, in-game text and subtitles, with Cyrillic lettering styled to match the game. With the game closed, open Manage on Windows or Manage installation on Linux. Choose **Download and Install Russian**, then select **Русский** under Language. The launcher downloads and verifies the [separate translation ZIP](https://github.com/linkssy2/DarkwatchDarkerEdition/releases/download/v0.9.0/Darkwatch-Darker-Edition-0.9.0-Russian-Translation.zip). After installation you can play offline. Spoken dialogue and text embedded in videos remain unchanged.

### Gunslinger and Extras

- Cheats now work in single-player Gunslinger. Unlock All Chapters also opens Gunslinger through Extras, with its usual chapter selection, difficulty and scoring.
- Added Unlock Concept Art for all 17 gallery entries. Turning it off restores your earned unlocks. Movies are unchanged.
- Fixed the Showdown Animatic disappearing after completing The Right Train on Deadeye.

### Performance, audio and stability

- Moved work for several graphics pipelines to level loading to reduce first-use stutters. Improved D3D12 resource handling and synchronized gamma updates.
- Improved audio device recovery and pitch handling, and fixed issues in file reads and thread waits.
- Improved shader preparation during setup. The launcher retries a silent startup exit once and reports more specific errors if preparation fails.

### Downloads

Use the Windows x64 ZIP or the experimental Linux/Proton archive for your platform. Existing installations can update through the launcher. New installations require your own supported Xbox disc image or extracted game files. The source ZIP is for developers.
