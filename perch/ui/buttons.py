"""Flat icon-buttons — the panel's action-button pattern, shared by both
sections (the only addition to the planned tree; both sections need the
same sizing and dim-not-disable behavior)."""

from __future__ import annotations

from gi.repository import Gtk


def icon_button(icon_name: str, tooltip: str) -> Gtk.Button:
    btn = Gtk.Button()
    btn.add_css_class("flat")
    btn.add_css_class("ib")
    btn.set_tooltip_text(tooltip)
    btn.set_has_frame(False)
    btn.set_child(Gtk.Image.new_from_icon_name(icon_name))
    return btn


def set_icon(btn: Gtk.Button, icon_name: str) -> None:
    btn.set_child(Gtk.Image.new_from_icon_name(icon_name))


def set_dimmed(btn: Gtk.Button, dimmed: bool) -> None:
    if dimmed:
        btn.add_css_class("dimmed")
    else:
        btn.remove_css_class("dimmed")
