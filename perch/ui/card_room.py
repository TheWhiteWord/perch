"""The card-room header: VRAM ring gauge with "X.X of 16" inside, plus a
thin device-wide usage bar. Grey by default; yellow while work is
actively running (a render in progress or a model loading) or when the
card passes 85% — usage alone never draws attention, activity does.
A stale reading dims the ring and swaps the label — an explicit rendered
state, never silence."""

from __future__ import annotations

import math

import cairo
from gi.repository import Gtk

from perch.state import CardReading

_STROKE = 6.0
# the mockup's fill-warning (#fbb315) — same yellow the tray ring uses
_YELLOW = (0.984, 0.702, 0.082)


class CardRoom(Gtk.Box):
    def __init__(self):
        super().__init__(spacing=14)

        ring = Gtk.DrawingArea()
        ring.set_content_width(84)
        ring.set_content_height(84)
        ring.set_valign(Gtk.Align.CENTER)
        ring.set_draw_func(self._draw_ring)
        self._ring = ring

        self._used_label = Gtk.Label(label="0.0")
        self._used_label.add_css_class("card-value")
        self._of_label = Gtk.Label(label="of 16")
        self._of_label.add_css_class("detail")
        center = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        center.append(self._used_label)
        center.append(self._of_label)
        center.set_halign(Gtk.Align.CENTER)
        center.set_valign(Gtk.Align.CENTER)

        overlay = Gtk.Overlay()
        overlay.set_child(ring)
        overlay.add_overlay(center)

        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        side.set_valign(Gtk.Align.CENTER)
        side.set_hexpand(True)
        self._status = Gtk.Label(label="card room")
        self._status.set_halign(Gtk.Align.START)
        self._status.add_css_class("detail")
        self._bar = Gtk.ProgressBar()
        self._bar.add_css_class("vbar")
        self._bar.set_valign(Gtk.Align.CENTER)
        side.append(self._status)
        side.append(self._bar)

        self.append(overlay)
        self.append(side)
        self._card: CardReading | None = None
        self._active = False

    def update(self, card: CardReading, active: bool) -> None:
        """`active`: work in progress (render running or model loading)."""
        self._card = card
        self._active = active
        self._used_label.set_text(f"{card.used_gib:.1f}")
        self._of_label.set_text(f"of {card.total_gib:.0f}")
        frac = min(card.used_gib / card.total_gib, 1.0) if card.total_gib else 0.0
        self._bar.set_fraction(frac)
        hi = active or frac > 0.85
        if hi:
            self._bar.add_css_class("hi")
        else:
            self._bar.remove_css_class("hi")
        self._status.set_text("card reading stale" if card.stale else "card room")
        self._ring.queue_draw()

    def _draw_ring(self, _area, cr: cairo.Context, width: int, height: int) -> None:
        card = self._card
        if card is None or width <= 0 or height <= 0:
            return
        fg = self.get_color()  # follows the theme (light/dark)
        alpha = 0.35 if card.stale else 1.0
        cx, cy = width / 2, height / 2
        r = min(cx, cy) - _STROKE / 2
        frac = min(card.used_gib / card.total_gib, 1.0) if card.total_gib else 0.0
        hi = self._active or frac > 0.85

        cr.set_line_width(_STROKE)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.arc(cx, cy, r, 0.0, 2 * math.pi)
        cr.set_source_rgba(fg.red, fg.green, fg.blue, 0.10 * alpha)
        cr.stroke()

        if frac > 0.0:
            if hi:
                cr.set_source_rgba(*_YELLOW, alpha)
            else:
                cr.set_source_rgba(fg.red, fg.green, fg.blue, 0.55 * alpha)
            cr.arc(cx, cy, r, -math.pi / 2, -math.pi / 2 + frac * 2 * math.pi)
            cr.stroke()
