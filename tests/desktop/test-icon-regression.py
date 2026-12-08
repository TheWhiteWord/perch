#!/usr/bin/env python3
"""Manual regression probe: every icon surface resolves in all mock states.

After any icon rewiring (keys, files, search path), run from the repo
root inside the desktop session:

    python3 tests/desktop/test-icon-regression.py

Checks, per mock state (the eight PERCH_MOCK_STATE cells) and over the
whole panel tree — both "Models" and "More" expanded, so every surface
that state can show is in the tree:

  - every Gtk.Image with an icon name resolves in the icon theme
    (perch/icons/ is added as a search path exactly like app.py does)
  - every Gtk.Button carries an icon (own icon-name or a child image)
    or a non-empty text label (the banner "logs"/"start log" links)
  - additionally, all 22 perch-*-symbolic keys resolve at all, which
    covers the close button (app.py) and keys a state doesn't show

Expected output: one PASS line per state listing the icons it uses,
then "icon regression: PASS". Any missing icon prints FAIL and the
script exits 1.
"""

import sys
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gtk  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from perch import provider_mock  # noqa: E402
from perch.ui.panel import Panel  # noqa: E402

STATES = ("normal", "preloading", "down", "paused", "crash", "render",
          "comfy-starting", "comfy-start-failed")

ICONS_DIR = Path(__file__).resolve().parents[2] / "perch" / "icons"
ALL_KEYS = sorted(p.stem for p in ICONS_DIR.glob("perch-*-symbolic.svg"))


def walk(widget):
    yield widget
    child = widget.get_first_child()
    while child is not None:
        yield from walk(child)
        child = child.get_next_sibling()


def button_icon(button):
    """The icon name a button carries, or None."""
    if button.props.icon_name:
        return button.props.icon_name
    child = button.get_child()
    if isinstance(child, Gtk.Image) and child.props.icon_name:
        return child.props.icon_name
    return None


def main():
    if Gdk.Display.get_default() is None:
        print("FAIL: no display — run inside the desktop session")
        return 1
    theme = Gtk.IconTheme.get_for_display(Gdk.Display.get_default())
    theme.add_search_path(str(ICONS_DIR))

    failures = []

    for key in ALL_KEYS:
        if not theme.has_icon(key):
            failures.append(f"theme cannot resolve {key}")

    for name in STATES:
        snap = provider_mock._state(name)
        panel = Panel(lambda *_: None)
        panel.update(snap)
        for revealer in (w for w in walk(panel) if isinstance(w, Gtk.Revealer)):
            revealer.set_reveal_child(True)

        icons = set()
        for w in walk(panel):
            if isinstance(w, Gtk.Image):
                icon = w.props.icon_name
                if icon and not theme.has_icon(icon):
                    failures.append(f"{name}: image icon {icon} does not resolve")
                if icon:
                    icons.add(icon)
            elif isinstance(w, Gtk.Button):
                icon = button_icon(w)
                if icon:
                    if not theme.has_icon(icon):
                        failures.append(f"{name}: button icon {icon} does not resolve")
                    icons.add(icon)
                elif not (w.get_child() is not None and isinstance(w.get_child(), Gtk.Label)
                         and w.get_child().get_label()):
                    failures.append(f"{name}: button without icon or label "
                                    f"(tooltip: {w.get_tooltip_text()!r})")
        print(f"PASS {name}: {len(icons)} icons: {', '.join(sorted(icons))}")

    if failures:
        print("icon regression: FAIL")
        for f in failures:
            print(f"  - {f}")
        return 1
    print(f"icon regression: PASS ({len(ALL_KEYS)} perch keys, {len(STATES)} states)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
