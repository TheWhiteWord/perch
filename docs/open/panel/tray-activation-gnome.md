# GNOME tray activation — D-Bus menu or double-click?

**Category:** panel · **Status:** UI spec decision pending; the adapter supports
both either way

## The situation (verified, GNOME 46 / X11, `gnome-shell-extension-appindicator` 58)

- **Single left-click is dead** unless a D-Bus menu is attached; with one, the
  menu opens after the double-click timeout.
- **Double-click → `Activate`** (verified live: window opened).
- Right-click toggles the menu; middle-click is `SecondaryActivate`
  (source-verified).
- Trap: the item must expose a `Menu` property or GNOME silently drops it within
  seconds (the adapter must expose it regardless of this decision).

## Options

1. **Ship a minimal `com.canonical.dbusmenu` server** (~150 extra lines): single
   click opens a small menu, e.g. "Open perch" → window. Classic tray UX; also
   the only way to get right-click semantics.
2. **Accept double-click activation**, no menu. Zero extra code.

## Why it matters

It shapes the tray's whole interaction on GNOME (the verified surface). On
COSMIC the same adapter likely gets single-click activation for free —
`docs/open/desktop/tray-cosmic.md` settles that and may inform this choice.
