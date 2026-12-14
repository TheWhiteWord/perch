"""Popover composition: card-room header, state banners, then the two
independent sections (swap down never blanks ComfyUI and vice versa).

A banner can be dismissed (the swap crash line's X): view state over
server truth — the activity log stays upstream's record, the panel
just stops repeating an acknowledged failure. The dismissal keys on
the error's own text, so a different failure still shows; it lives
for the panel's session only."""

from __future__ import annotations

import dataclasses

from gi.repository import GLib, Gtk

from perch import intents, state
from perch.ui.banners import banner
from perch.ui.card_room import CardRoom
from perch.ui.section_comfy import ComfySection
from perch.ui.section_swap import SwapSection


class Panel(Gtk.Box):
    def __init__(self, on_intent, on_layout_change=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.add_css_class("panel")
        self._on_intent = on_intent
        self._on_layout_change = on_layout_change
        self._card = CardRoom()
        self.append(self._card)
        self._banners = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.append(self._banners)
        self._swap = SwapSection(on_intent)
        self.append(self._swap)
        self._comfy = ComfySection(on_intent)
        self.append(self._comfy)
        # dismissed crash lines (view state) and the snapshot behind the
        # current paint — the dismiss X repaints from it immediately
        self._dismissed = set()
        self._last_snap = None
        # every child of the card keeps a 12px end inset — the card's
        # end padding is zero (.panel) so the comfy records scroll can
        # ride the section box's edge; the sections take the inset as
        # a margin so their rounded boxes sit symmetric in the card
        for child in (self._card, self._banners, self._swap, self._comfy):
            child.set_margin_end(12)
        if on_layout_change is not None:
            # expander toggles change the content height; notify at toggle
            # start and follow the animation frame by frame, so the shell
            # sizes the window in step instead of one jump at the end
            self._ticking = False
            for revealer in self._revealers():
                revealer.connect("notify::reveal-child", self._on_reveal_started)

    def _on_reveal_started(self, _revealer, _pspec) -> None:
        if self._on_layout_change is not None:
            self._on_layout_change()
        if not self._ticking:
            self._ticking = True
            self.add_tick_callback(self._tick)

    def _tick(self, _widget, _frame_clock) -> bool:
        if self._on_layout_change is not None:
            self._on_layout_change()
        if all(
            r.get_reveal_child() == r.get_child_revealed() for r in self._revealers()
        ):
            self._ticking = False
            # the transition's measure is only final after this
            # frame's allocation pass — one last push on idle, or the
            # window keeps the last mid-animation height
            if self._on_layout_change is not None:
                GLib.idle_add(self._on_layout_change)
            return GLib.SOURCE_REMOVE
        return GLib.SOURCE_CONTINUE

    def _revealers(self):
        found = []

        def walk(widget):
            if isinstance(widget, Gtk.Revealer):
                found.append(widget)
            child = widget.get_first_child()
            while child is not None:
                walk(child)
                child = child.get_next_sibling()

        walk(self)
        return found

    def update(self, snap: state.Snapshot) -> None:
        self._last_snap = snap
        swap = self._acknowledged(snap.swap)
        # "active work" for the card-room color: a render in progress or a
        # model loading — loaded-but-idle stays grey
        active = snap.comfy.job_id is not None or any(
            m.state is state.ModelLoadState.STARTING for m in swap.models
        )
        self._card.update(snap.card, active)

        child = self._banners.get_first_child()
        while child is not None:
            nxt = child.get_next_sibling()
            self._banners.remove(child)
            child = nxt
        for b in self._swap_banners(swap):
            self._banners.append(b)

        self._swap.update(swap)
        self._comfy.update(snap.comfy)

    def _acknowledged(self, snap: state.SwapSnapshot) -> state.SwapSnapshot:
        """The view's word over the log's: a crash line dismissed with
        its X stays hidden — the section light and the banner both
        read this filtered copy, so the panel shows the real state
        (up, nothing loaded) instead of the acknowledged failure. A
        failure with different text is a new notice and shows."""
        if snap.last_error is not None and snap.last_error in self._dismissed:
            return dataclasses.replace(snap, last_error=None)
        return snap

    def _dismiss_error(self, text: str) -> None:
        self._dismissed.add(text)
        # the next push re-renders anyway; this makes the X feel
        # immediate — the click itself repaints with the same truth
        if self._last_snap is not None:
            self.update(self._last_snap)

    def _swap_banners(self, snap: state.SwapSnapshot):
        # a down server is a normal state, not an event: the red light
        # and the Start button say it, and a banner would beg for an
        # action the panel does not offer. Banners are for what needs
        # explaining while the server is up (there is no separate
        # request-failed-while-up signal today: intents fired while
        # down are dimmed no-ops)
        if not snap.reachable:
            return
        if snap.paused:
            yield banner("warn", "perch-paused-banner-symbolic", "inference stopped")
        elif snap.last_error and not any(
            m.state is state.ModelLoadState.LOADED for m in snap.models
        ):
            # empty is never rendered as all-good — the why lives in the logs;
            # the X acknowledges the failure and clears the line (view state)
            yield banner("warn", "perch-warning-symbolic", snap.last_error,
                         on_logs=lambda: self._on_intent(intents.OpenSwapUi(), True),
                         on_close=lambda: self._dismiss_error(snap.last_error))
