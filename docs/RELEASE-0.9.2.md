# Darkwatch: Darker Edition 0.9.2

**Online multiplayer is still experimental.** Player Two's shots can fail to register. Enemies, ragdolls, campaign events and cutscenes can fall out of sync. Authenticated Xbox Live and internet invites remain unverified. Back up your saves before testing.

## Steam Deck and Linux storage

The standalone Linux launcher now lets you choose where to store the game and saves. Moving the AppImage alone leaves the installed data in its current folder.

- **New install** — Choose **Install location → Browse**, select your drive, check the suggested folder and choose **Use for new install**. Prepare the game from your Xbox disc image or extracted files.
- **Move an existing game** — Close the game, open the launcher and choose **Install location → Browse**. Select an empty destination and choose **Copy game and saves**. The launcher verifies the copy before switching. Check your profile on the new drive before removing the old copy to free disk space. The copies are independent.
- **Already moved the files** — Choose **Use existing game** in the folder containing `native-linux-ready.json`. An intact installation needs no ISO.

The launcher remembers your choice. If the drive is unavailable, reconnect it and choose **Use existing game**. Links to the entire data folder are also supported. Keep individual archives and saves inside that folder.

## Updating from 0.9.1

- **Standalone Linux** — Close the game and replace the previous AppImage. Make the new file executable before opening it.
- **RecompLauncher** — Update the existing entry and use its library location. RecompLauncher continues to manage the data directory.
- **Windows** — Use the launcher updater or extract the Windows ZIP over your closed installation. Keep your GameData folder. Windows launcher controls and gameplay are unchanged.

## Optional Russian text

The Russian translation remains a separate download. Both launchers accept the official translation ZIP or its extracted `language_text.bin`. Use **Manage → Install Russian From File** on Windows or **Russian text → Install from file** on Linux. Voices remain in English.
