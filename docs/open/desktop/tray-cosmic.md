# COSMIC session: tray render + click matrix

**Category:** desktop · **Status:** pending one script run inside a COSMIC session

## Question

Does the SNI tray icon render in COSMIC's top bar, and which click activates it
(single, double, middle)?

## What is already settled

- `cosmic-applet-status-area` implements the SNI watcher, `StatusNotifierItem`
  and `com.canonical.dbusmenu` host natively (strings-verified in the installed
  binary) — **no extension needed** on COSMIC.
- Strings suggest activate-without-menu is supported ("Error activating status
  notifier item without menu proxy: clicked" implies a click → activate path).
- If COSMIC single-click activates directly, perch gets a *better* interaction
  on COSMIC than on GNOME with the same adapter.

## How to settle

Run `python3 tests/desktop/test-tray-icon-render.py` inside a COSMIC session
(the standard Pop!_OS session). Confirm: icon renders, click semantics
(single/double/middle), and whether the `Menu` property requirement (a GNOME
trap) matters at all there. This run also settles the middle-click
(`SecondaryActivate`) question for COSMIC.

## Why it matters

The interaction spec for the tray differs per desktop if click semantics differ.
The safe bound is already fixed: the design must at minimum work under the
verified GNOME X11 semantics — anything COSMIC adds can only refine, not break,
it (`research/capabilities.md` → Platform constraints).
