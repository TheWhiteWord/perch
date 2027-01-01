# perch icon set

24 GNOME symbolic icons, one full-colour app icon, tray-ring notes.

## Install

1. Copy `icons/*.svg` into `perch/icons/`.
2. Rewire the lookup constants to the new keys (table below).
3. Copy `app/hicolor/` into the hicolor icon theme your `.desktop`
   launcher uses (e.g. `~/.local/share/icons/hicolor/`), then run
   `gtk-update-icon-cache ~/.local/share/icons/hicolor`. The icon name
   is `perch`; rename `perch.svg` / `perch.png` if your app id differs.

## Format

- 16x16 viewBox, one path, `fill="#bebebe"`, `fill-rule="evenodd"`
  (cancel-all is the one nonzero exception: its diagonal crosses the
  ring, which evenodd would punch holes through)
- Strokes are expanded to real filled outlines: GTK forces `fill` on every
  path when recolouring, so stroke-only art would render as solid blobs
- Stroke weight 1.5 (chevrons, close and the banner pause 1.75), round caps and joins
- Glyphs sit on the 16 grid with a ~1.2 px margin; no gradients or colour

## Key map (old -> new)

| New key | Replaces | Glyph |
|---|---|---|
| perch-cpu | hand-drawn | chip |
| perch-image | image-x-generic | picture frame |
| perch-start | media-playback-start | play |
| perch-stop | media-playback-stop | rounded square |
| perch-pause | media-playback-pause | two bars |
| perch-unload-all | edit-clear-all | eraser |
| perch-free | edit-clear | brush |
| perch-open-external | window-new | arrow out of box |
| perch-restart | view-refresh | circular arrows |
| perch-cancel | process-stop | X in circle |
| perch-cancel-all | new | slashed circle (hand-drawn; tabler `ban` proportions) |
| perch-expand | pan-down | chevron down |
| perch-collapse | pan-up | chevron up |
| perch-close | window-close | X (heavier, crisp at ~24 px) |
| perch-chat | hand-drawn | speech bubble |
| perch-vision | camera-photo | eye |
| perch-embed | hand-drawn | node graph |
| perch-tts | audio-volume-high | speaker with waves |
| perch-asr | audio-input-microphone | microphone |
| perch-unreachable | network-offline | broken plug |
| perch-paused-banner | media-playback-pause | pause (own file, slightly heavier for ~13 px) |
| perch-warning | dialog-warning | triangle with mark |
| perch-terminal | utilities-terminal | prompt `>_` |
| perch-settings | preferences-system-symbolic | gear (tabler settings) |

All files are named `perch-<name>-symbolic.svg`.

## Contents

- `icons/` the 23 symbolic icons
- `app/` full-colour app icon: `hicolor/scalable/apps/perch.svg`, PNGs at
  256/128/64/48/32, and `perch-512-master.svg`
- `tray-ring/` geometry and palette notes plus a reference render
- `preview/icon-sheet.png` all icons at 16 px and enlarged, dark and light
- `tools/` the generator, to retune weights or swap a glyph and re-run:
  `python3 tools/generate_icons.py <tabler outline dir> icons`
  (needs `shapely`, `svgelements`; `cairosvg` and `pillow` for the sheet)

## Licence

Glyph shapes derive from Tabler Icons (MIT, (c) Pawel Kuna), converted and
re-weighted for the 16 grid. The licence text is in `LICENSE-tabler-icons.txt`;
keep it with the icons. The app icon is original artwork.
