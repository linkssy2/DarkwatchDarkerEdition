# Darkwatch 0.8.7 hotfix

Fixed [#78](https://github.com/linkssy2/DarkwatchDarkerEdition/issues/78), a startup crash that could show “Darkwatch stopped unexpectedly” when an ISO or extracted game files had missing or pre-2001 timestamps.

The game now treats those dates as January 1, 2001. The fix leaves the original files, ISO and save dates unchanged. Existing 0.8.6 installations can update in place without reimporting the game.

Thanks to [@GuiReboucas](https://github.com/GuiReboucas) for reporting the crash and providing the error log.

**Online multiplayer is still experimental.** Player Two's hits may fail to register. Enemy deaths, ragdolls, events and cutscenes can fall out of sync. Back up saves before testing. Authenticated Xbox Live, invites and internet play remain unverified.
