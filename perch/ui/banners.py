"""Banners, not dialogs — one-line state notices with optional logs link."""

from __future__ import annotations

from gi.repository import Gtk


def banner(kind: str, icon_name: str, text: str, on_logs=None) -> Gtk.Box:
    """`kind`: 'err' | 'warn'. `on_logs`, when given, shows a trailing
    "logs" link that opens the swap UI (the crash line's diagnostic path)."""
    box = Gtk.Box(spacing=8)
    box.add_css_class("banner")
    box.add_css_class(kind)
    icon = Gtk.Image.new_from_icon_name(icon_name)
    icon.set_valign(Gtk.Align.CENTER)
    box.append(icon)
    box.append(Gtk.Label(label=text))
    if on_logs is not None:
        spacer = Gtk.Box(hexpand=True)
        box.append(spacer)
        link = Gtk.Button.new_with_label("logs")
        link.add_css_class("flat")
        link.add_css_class("link")
        link.set_has_frame(False)
        link.set_tooltip_text("Open swap UI")
        link.connect("clicked", lambda *_: on_logs())
        box.append(link)
    return box
