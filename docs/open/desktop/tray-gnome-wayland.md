# GNOME Wayland: tray render check

**Category:** desktop · **Status:** pending one script run in a GNOME Wayland session

## Question

Does the tray icon render in a GNOME Wayland session?

## What is already settled

- Same extension (`gnome-shell-extension-appindicator` 58), same code path — the
  extension runs inside gnome-shell and is display-server agnostic; nothing in
  perch changes (GTK4 is Wayland-native, SNI is pure D-Bus).
- Render verified live on GNOME 46 / X11 (user-confirmed); confidence for
  Wayland is already high.

## How to settle

Run `python3 tests/desktop/test-tray-icon-render.py` in a GNOME Wayland session
once. Also exercises middle-click (`SecondaryActivate`) if tried.

## Why it matters

Closes the last render matrix cell for the tray adapter. Not a blocker: the
adapter's property surface (`Menu` exposed, `Activate` wired) is identical.
