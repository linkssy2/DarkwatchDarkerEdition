# Credits

- **digitalpigskin** contributed the portable Vulkan and SPIR-V runtime used for native Linux.
- **Beat** suggested improving Cyrillic smoothing and installing Russian translations from local files.
- [**Xarishark**](https://github.com/Xarishark) contributed Windows RecompLauncher disc checks, XISO support and launch details in [PR #80](https://github.com/linkssy2/DarkwatchDarkerEdition/pull/80).

- **NeroNight** reported the disappearing Showdown Animatic after a Deadeye clear.
- **TGP482 and Joshhhuaaa** contributed the upstream XboxXBERecomp improvements
  selected for this release.
- **Darkwatch: Darker Edition** prepared the optional Russian text and subtitle
  adaptation. Its catalog includes context identifiers and translated text.
  The player's copy supplies the font artwork and English voice recordings.

- **[@Fr0stban3](https://github.com/Fr0stban3)** suggested more visible blood effects in [#63](https://github.com/linkssy2/DarkwatchDarkerEdition/issues/63).

- **[@Alcostrider](https://github.com/Alcostrider)** suggested the changes in #71–76 and supplied the keyboard and mouse crosshair, precise hits, jump-cancel look, Coyote controls and hit marker patches. The submitted patch headers credit Claude. Ground Pound rebinding was their suggestion in #73.
- **[@shadowcla02](https://github.com/shadowcla02)** suggested displaying field of view in degrees in #77.


- **[XeGTAO — Intel](https://github.com/GameTechDev/XeGTAO):** the MIT-licensed
  ambient-occlusion implementation, adapted for the game's Direct3D 12 renderer.
  Its pinned source and license are retained with the runtime patch.

- **[@brandonsoto](https://github.com/brandonsoto):** Steam Deck and live Linux
  testing, with feedback helping improve the Linux/Proton experience.

- **[Kawaii Physics — pafuhana1213](https://github.com/pafuhana1213/KawaiiPhysics):**
  the optional private secondary-motion prototype adapts the MIT-licensed solver
  from [KawaiiPhysics-SB](https://github.com/VelouriasMoon/KawaiiPhysics-SB).
  Attribution and scope are recorded in `docs/KAWAII_PROTOTYPE.md`; the license is
  retained in `licenses/KawaiiPhysics.txt`.

- **[BitJager-dev](https://github.com/BitJager-dev/DarkwatchDarkerEdition/tree/linux-umu-no-steam/launcher/linux/umu):** Linux gameplay testing and umu-launcher setup notes that informed the optional no-Steam launcher integration. See [issue #53](https://github.com/linkssy2/DarkwatchDarkerEdition/issues/53).

- **[XboxXBERecomp — TGP482](https://github.com/TGP482/Xbox-XBERecomp):** the
  static recompilation toolchain and Direct3D 12 runtime powering Darker Edition.
  The exact revision and maintained patch are recorded in the source snapshot.
- **[xboxrecomp — sp00nz](https://github.com/sp00nznet/xboxrecomp):** the earlier
  investigation and host foundation. Legacy translated output and dependencies
  are not part of this current-runtime release.
- **SDL3, Dear ImGui, toml++, Zydis/Zycore and runtime dependencies:** original
  notices are retained under `licenses/` and in the Windows package.
- **Proton, Wine and their contributors:** the experimental Linux launcher uses
  a player-supplied Proton installation. Proton and Wine are not bundled here.
- **Darkwatch's creators and rights holders:** original game content and marks
  remain theirs. This unofficial project does not grant a license to the game.

The user supplies the original supported disc. Launcher artwork and approved HD
restorations are documented in `launcher/assets/SOURCES.md`; they are not claimed
as freely licensed original game artwork.

Character adaptations and optional texture matching are prepared locally from
the supported disc. Original models, animations and voices remain the property
of their creators and are excluded from this source and the launcher download.

Spanish, French, German and Italian language data is imported locally from
the player's supported PAL PS2 disc, with project-authored compatibility and
presentation corrections. Original disc language tables, voices and movies are
not distributed in this source snapshot.

The included optional Brazilian Portuguese text adaptation credits HNNEWGAMES
v1.1. See `licenses/PORTUGUESE-TRANSLATION.txt` and
`launcher/portuguese-catalog.json` for provenance and attribution. The original
fan patch supplied no explicit redistribution license; no Portuguese dubbing
or original English text table is included.
