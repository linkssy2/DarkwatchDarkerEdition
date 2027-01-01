# Darkwatch: Darker Edition 0.9.4

## Launcher updates and save recovery

- Standalone Windows and native Linux launchers check GitHub and GitLab for the newest compatible stable release. If one service is unavailable, the other can still provide updates.
- Windows can restart an interrupted download from the other host when the version, filename, size and SHA-256 agree. Conflicting packages stop the update.
- Native Linux opens an available release page for the new AppImage. Replace the old AppImage and keep your data folder.
- RecompLauncher handles updates for managed installs. Its Windows and Linux profiles work with either release listing. Save backups cover game saves and settings and exclude the console account image.
- When restoring an older managed backup, the launcher recovers nested saves and keeps conflicting copies separately. See [managed installation and saves](RECOMPLAUNCHER.md).

## Updating

Back up saves and settings first. On Windows 0.9.3, check for updates or extract the entire new ZIP over your closed standalone installation. Keep `GameData` and `assets`. If an older launcher cannot find the release, update manually. On Linux, mark the new AppImage executable. In RecompLauncher, update your existing library entry.

The Russian translation remains a separate optional download. The existing 0.7 HD texture pack still works. Supply your own supported Xbox game files.

## Online multiplayer is still early

Player Two's hits can fail to register. Enemies, ragdolls, cutscenes and campaign events can fall out of sync. Authenticated Xbox Live remains unverified.
