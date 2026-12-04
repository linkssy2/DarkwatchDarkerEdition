# Darkwatch: Darker Edition 0.8.3

First-person body correction and launcher integration for Windows and experimental Linux/Proton.

## Changes since 0.8.2

- Corrected first-person body alignment so the Trooper's walking lean does not bring its upper torso into the camera. Crouched walking preserves the legs' native pitch and roll instead of lifting them into view. The correction uses the shared first-person body path; third-person and corpse-camera behavior are unchanged.
- Added RecompLauncher setup using your own supported Xbox ISO, with expanded characters and enhanced animations optional and off by default.
- Added RecompLauncher Play, VSync/HD HUD/frame-limit settings, and stable save/settings paths for its backup system.
- Managed installations reuse prepared files on subsequent updates without requiring the ISO again. Interrupted initial setup retains partial data before retrying.
- Disabled our launcher’s release updater only when managed by RecompLauncher, incorporating the contribution from PR #65. Standalone launcher updates remain available.
- Updated package validation for the integration files, including matching Windows and Linux copies, and enabled UTF-8 setup progress output.

## Updating

**From the standalone 0.8.2 launcher:** its updater cannot accept the new root-level integration files. Close the game, extract 0.8.3 into a new folder, and select **Use Existing Install** in the new launcher. Keep the selected old data folder in place. Alternatively, copy the complete `GameData` folder into the new package folder before launch. Keep your previous installation until you have checked your saves.

**Quiver:** the installed Quiver 3.5.1 update engine successfully applied this package layout over 0.8.2 in an isolated test. Copied saves/settings stayed byte-identical, and the new launcher used the same save directory. A normal Quiver update can be used once its catalog offers this release; a manual replacement is not required by this layout.

**RecompLauncher:** setup and updates use its own managed data folder. They do not automatically migrate a standalone installation. Original game files are not included. Expanded characters remain a fresh-install choice. Existing installations keep their content choice.

The existing optional HD texture pack remains compatible. No replacement texture pack is required.

## Verification and limits

Fresh Windows preparation passed with expanded characters both enabled and disabled, including shader preparation. Repeating managed setup without the ISO argument passed. Managed Windows startup reached the profile screen. Installer recovery, save preservation, package checks and focused body-alignment tests passed.

The Trooper correction passed focused geometry tests and the user confirmed crouched walking is fixed in the corrected Windows build. RecompLauncher's own settings/backup UI has not received end-to-end acceptance. Linux/Proton uses the same audited runtime and remains experimental; this update has no new live Linux gameplay verification.

Online co-op experiments, private checkpoint fixtures and routine diagnostics remain unavailable in the release build. No original disc assets, generated game source, saves or caches are distributed. Built with [XboxXBERecomp](https://github.com/TGP482/Xbox-XBERecomp).


