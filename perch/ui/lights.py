"""Indicator lights and queue-depth dots — state as color, not words."""

from __future__ import annotations

from gi.repository import Gtk

# on = green filled (models in memory / job rendering), up = hollow green
# (server up, nothing loaded), idle = hollow, warn = amber, err = red
# (server down), busy = green with a slow pulse (the only animation),
# starting = amber pulse
_KINDS = ("on", "up", "idle", "warn", "err", "busy", "starting")


def indicator_light(kind: str) -> Gtk.Box:
    w = Gtk.Box()
    # center it: an empty box defaults to valign FILL and stretches to
    # the full row height — the light would render as a vertical capsule
    w.set_valign(Gtk.Align.CENTER)
    w.add_css_class("light")
    w.add_css_class(kind)
    return w


def update_light(light: Gtk.Box, kind: str) -> None:
    assert kind in _KINDS
    for k in _KINDS:
        light.remove_css_class(k)
    light.add_css_class(kind)


def queue_dots(depth: int) -> Gtk.Box:
    box = Gtk.Box(spacing=4)
    for _ in range(depth):
        dot = Gtk.Box()
        dot.add_css_class("qdot")
        box.append(dot)
    return box
