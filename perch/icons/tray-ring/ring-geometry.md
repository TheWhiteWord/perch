# Tray ring — geometry and palette

The ring in the preview is unchanged; these are the exact values to match
(see `tray-ring-states.svg` for a visual reference, left to right:
normal, paused / crashed-empty, swap unreachable, stale reading).

- viewBox 64, centre (32, 32), radius 24, stroke width 8, round caps
- Arc starts at 12 o'clock, runs clockwise; length = VRAM used / total
- Track: same colour as the arc at 25% opacity (full circle underneath)
- Colours: normal = neutral white (follows the panel foreground),
  warning `#fbb315`, error `#c83839`
- Stale reading: whole ring at 40% opacity
- Arc is also drawn amber above ~85% VRAM in the panel's large ring
  (the tray ring only changes colour for paused / crashed-empty / unreachable,
  as in your current drawing code)
