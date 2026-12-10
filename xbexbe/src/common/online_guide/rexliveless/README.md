# RexLiveless UI adaptation for Darkwatch: Darker Edition

Upstream: https://github.com/SolarCookies/RexLiveless
Revision: 885cab97685306890e28e174b33371b2453895a4

This is extracted upstream implementation, not a visual recreation. `ui.inc`
retains upstream typography, font baking, glyphs, shadows and drawing helpers.
`draw.inc` retains blade layout, ring, header, hints and sign-in drawing.
`draw_list.inc` retains row rendering, selection, clipping and eased scrolling.
`guide_common.h` retains page/list state and easing. The Selawik fonts are
embedded unmodified with their SIL Open Font License in OFL.txt.

Host/service changes: XB Online page builders and device sign-in, ImGui input
instead of RexGlue XAM hooks, local per-profile gamerpic choices where the account API supplies no
picture, and no RexGlass or downloaded theme images. Achievement rows use the
XB Online profile API. `achievement_toasts.inc` adapts the pinned
`guide_popups.cpp` achievement capsule, trophy, colors and animation; clicking
the popup or pressing F10 opens the Guide achievements page. Its profile link
opens XB Online. Existing awards establish a baseline without replaying popups.
Game statistics and unrelated SDK pages remain omitted.
Original author/source attribution is retained in the compiled Guide credits.

The upstream README invites embedding the Guide, but this pinned repository has
no root code LICENSE file. No license is invented or replaced by the font's OFL.
The project owner subsequently confirmed redistribution permission for this
integration in the release-preparation conversation. That confirmation clears the
project's redistribution blocker; it does not assert a general upstream license.
Retain attribution and third-party notices. Publication remains separately
authorized. The reference implementation is retained in the neighboring Urban Chaos project
under scripts/rexliveless; Darkwatch-specific adaptation is documented in
docs/XREVIVE-INTEGRATION.md.

Local Guide gamerpics use the pinned repository's nine 256x256 images,
box-filtered to64x64 for the UI atlas. Upstream credits u/EKAJ13:
https://www.reddit.com/r/xboxone/comments/6fovrc/ive_been_recreating_some_of_the_old_xbox_360/
These choices are stored locally and never update XB Online account pictures.
No avatar upload/database service or account API was transplanted.

The local picker also accepts a custom PNG, JPG or BMP (up to16MiB,4096×4096).
The file chooser and WIC decode run off the rendering thread. Images are center
cropped and fitted to64×64 RGBA; only those pixels are saved, without source paths
or metadata. The original file is untouched. Custom choices use bounded sidecars
beside guide-pictures.json, and replacing a choice removes its old unreferenced
image. A failed import or save keeps the previous choice. Every header image is
cropped to the same circular boundary; custom textures use the runtime's fenced
D3D12 UI texture slots rather than mutating the uploaded font atlas.
