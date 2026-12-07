"""Banners, not dialogs — one-line state notices with optional logs link."""

from __future__ import annotations

from gi.repository import Gtk, Pango


def banner(kind: str, icon_name: str, text: str, on_logs=None,
           link_label: str = "logs",
           link_tooltip: str = "Open swap UI") -> Gtk.Box:
    """`kind`: 'err' | 'warn'. `on_logs`, when given, shows a trailing
    link (label/tooltip overridable) — the crash line's diagnostic path
    and the failed-start log link both use it."""
    box = Gtk.Box(spacing=8)
    box.add_css_class("banner")
    box.add_css_class(kind)
    icon = Gtk.Image.new_from_icon_name(icon_name)
    icon.set_valign(Gtk.Align.CENTER)
    box.append(icon)
    # one line, ellipsized at the panel width — a long error message
    # otherwise grows the window past the screen (verified live); the
    # full text rides the tooltip, the logs link carries the detail
    label = Gtk.Label(label=text)
    label.set_ellipsize(Pango.EllipsizeMode.END)
    label.set_xalign(0.0)
    label.set_hexpand(True)
    label.set_tooltip_text(text)
    box.append(label)
    if on_logs is not None:
        spacer = Gtk.Box(hexpand=True)
        box.append(spacer)
        link = Gtk.Button.new_with_label(link_label)
        link.add_css_class("flat")
        link.add_css_class("link")
        link.set_has_frame(False)
        link.set_tooltip_text(link_tooltip)
        link.connect("clicked", lambda *_: on_logs())
        box.append(link)
    return box
