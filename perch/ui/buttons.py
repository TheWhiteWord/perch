"""Flat icon-buttons — the panel's action-button pattern, shared by both
sections (the only addition to the planned tree; both sections need the
same sizing and dim-not-disable behavior)."""

from __future__ import annotations

import time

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


class AckTracker:
    """Click acknowledgment for actions that take time to land: the
    acting button pulses amber from the click until a snapshot confirms
    the action (its condition over the section snapshot), or a timeout
    — the honest ceiling, since some actions render only after the next
    sweep (a stop stays "running" until the reachability poll flips).
    Pure input feedback: it never changes what state is displayed."""

    def __init__(self, timeout_s: float = 10.0):
        self._timeout_s = timeout_s
        self._acks: dict[int, tuple[float, Gtk.Button, object]] = {}

    def add(self, btn: Gtk.Button, condition, timeout_s: float | None = None) -> None:
        deadline = time.monotonic() + (timeout_s or self._timeout_s)
        self._acks[id(btn)] = (deadline, btn, condition)
        btn.add_css_class("starting")

    def active(self, btn: Gtk.Button) -> bool:
        return id(btn) in self._acks

    def any_active(self) -> bool:
        """True while any action is still in flight — the section light
        pulses amber for the whole window, matching the button."""
        return bool(self._acks)

    def settle(self, snap) -> None:
        now = time.monotonic()
        for key in list(self._acks):
            deadline, btn, condition = self._acks[key]
            if condition(snap) or now >= deadline:
                btn.remove_css_class("starting")
                del self._acks[key]
