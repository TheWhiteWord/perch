"""App wiring — the only place providers and UI meet. The live hub
feeds the panel (both sections live: swap, ComfyUI); the full mock
remains available for UI work: `PERCH_PROVIDER=mock`. Intents execute
here at the boundary, never in `ui/`: both executor halves are live
(`executors/swap.py`, `executors/comfy.py`)."""

from __future__ import annotations

import ctypes
import ctypes.util
import os
import signal
import sys
import threading
from pathlib import Path

from gi.repository import Adw, GdkX11, GLib, Gtk

from perch import intents
from perch.executors import comfy as comfy_exec
from perch.executors import swap as swap_exec
from perch.provider import Provider
from perch.provider_hub import ProviderHub
from perch.provider_mock import MockProvider
from perch.tray import TrayItem
from perch.ui.panel import Panel

_APP_ID = "org.perch.Panel"
_WINDOW_WIDTH = 348  # the mockup's 320px popover + window padding
_ICONS_DIR = Path(__file__).resolve().parent / "icons"
_STYLE = Path(__file__).resolve().parent / "ui" / "style.css"

# Placement under the session's top bar, right edge of the primary
# monitor (next to the tray icon that opens the panel). GNOME's WM
# ignores spec positioning requests (_NET_MOVERESIZE_WINDOW, tested);
# a plain XMoveWindow configure request on the client is honored.
_TOP_BAR_H = 32  # this session's GNOME panel height (mutter places at y=32)
_EDGE_MARGIN = 6
# The pre-map claim: mutter places every newly mapped window itself
# (its cascade — visibly wrong, then corrected) unless the client marks
# the position as its own. Setting USPosition in WM_NORMAL_HINTS before
# the map suppresses the WM placement, so the window first APPEARS in
# the right place (verified live — the alternative was left-then-jump).
_US_POSITION = 1  # XSizeHints.flags: USPosition
# The move is still re-issued for ~1.5 s after every present as the
# safety net: the WM can reposition despite the claim, and the window
# width settles only after the first layout.
_POSITION_RETRY_MS = 100
_POSITION_ATTEMPTS = 15
# A WM move may only start once the pointer has actually travelled:
# drag-begin fires on every plain press, and begin_move grabs the
# pointer — swallowing the release, killing every single click on the
# panel (verified live). Below this travel a press stays a click.
_DRAG_THRESHOLD_PX = 8

_xlib = None


class _XSizeHints(ctypes.Structure):
    _fields_ = (
        ("flags", ctypes.c_long),
        ("x", ctypes.c_int), ("y", ctypes.c_int),
        ("width", ctypes.c_int), ("height", ctypes.c_int),
        ("min_width", ctypes.c_int), ("min_height", ctypes.c_int),
        ("max_width", ctypes.c_int), ("max_height", ctypes.c_int),
        ("width_inc", ctypes.c_int), ("height_inc", ctypes.c_int),
        ("min_aspect_x", ctypes.c_int), ("min_aspect_y", ctypes.c_int),
        ("max_aspect_x", ctypes.c_int), ("max_aspect_y", ctypes.c_int),
        ("base_width", ctypes.c_int), ("base_height", ctypes.c_int),
        ("win_gravity", ctypes.c_int),
    )


def _x11_move(xid: int, x: int, y: int) -> None:
    global _xlib
    if _xlib is None:
        lib = ctypes.CDLL(ctypes.util.find_library("X11"))
        lib.XOpenDisplay.restype = ctypes.c_void_p
        lib.XMoveWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_int]
        lib.XSetWMNormalHints.argtypes = [
            ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(_XSizeHints)]
        _xlib = lib
    dpy = _xlib.XOpenDisplay(None)
    _xlib.XMoveWindow(dpy, xid, x, y)
    hints = _XSizeHints()
    hints.flags = _US_POSITION
    hints.x, hints.y = x, y
    _xlib.XSetWMNormalHints(dpy, xid, ctypes.byref(hints))
    _xlib.XFlush(dpy)


class PerchApp(Adw.Application):
    def __init__(self, provider: Provider, start_hidden: bool = False):
        super().__init__(application_id=_APP_ID)
        self._provider = provider
        self._start_hidden = start_hidden
        self._panel = None
        self._size_watch = 0
        self._natural_seen = None
        self._nudged = False
        self._window_anim = None
        self._window = None
        self._tray = None

    def do_activate(self) -> None:  # noqa: N802 — PyGObject vfunc naming
        window = Gtk.ApplicationWindow(application=self)
        window.set_title("perch")
        window.set_default_size(_WINDOW_WIDTH, -1)
        # popover-style shell: no titlebar (a floating close X instead),
        # the panel drawn as a translucent rounded card over the desktop
        window.set_decorated(False)
        # never user-resizable — and the WM then refuses to tile it: a
        # drag toward a screen edge half-tiles the window, and the panel
        # stretched to fill it (verified live). The size still follows
        # the content (banners, disclosures)
        window.set_resizable(False)

        display = window.get_display()
        Gtk.IconTheme.get_for_display(display).add_search_path(str(_ICONS_DIR))

        css = Gtk.CssProvider()
        css.load_from_path(str(_STYLE))
        Gtk.StyleContext.add_provider_for_display(
            display, css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

        self._panel = Panel(self._on_intent, self._size_to_content)
        close = Gtk.Button()
        close.add_css_class("panel-close")
        close.add_css_class("flat")
        close.set_has_frame(False)
        close.set_tooltip_text("Close")
        close.set_icon_name("perch-close-symbolic")
        close.set_halign(Gtk.Align.END)
        close.set_valign(Gtk.Align.START)
        close.set_margin_top(4)
        # the card sits 12px inside the window's end side (.panel's
        # margin) — the button aligns with the CARD's edge, not the
        # window's, or its outer half paints over the transparent
        # shadow margin and reads as cut off
        close.set_margin_end(16)
        close.connect("clicked", lambda *_: window.close())

        overlay = Gtk.Overlay()
        overlay.set_child(self._panel)
        overlay.add_overlay(close)
        window.set_child(overlay)
        # the app lives in the tray: closing the panel hides it, the app
        # keeps observing (it is never the thing that stops the machine)
        window.connect("close-request", self._on_close_request)
        # visibility is the comfy poll cadence signal (1 s open, 5 s not)
        window.connect("notify::visible", self._on_visibility)
        # pre-map position claim: runs between X-window creation and
        # the first map — mutter then skips its own placement
        window.connect("realize", self._on_window_realize)
        # drag anywhere on the card to move the window — a native WM
        # move via Gdk.Toplevel.begin_move (mutter's own drag, smooth).
        # The position is per-open only: it is never persisted, and the
        # realize hook re-claims the default top-right on every reopen.
        drag = Gtk.GestureDrag()
        drag.connect("drag-begin", self._on_drag_begin)
        drag.connect("drag-update", self._on_drag_update)
        self._panel.add_controller(drag)
        self._window = window
        # --hidden (the autostart observer): only the tray ring comes
        # up — the panel is summoned by double-click like anywhere
        # else, and positioning runs on that first present
        if not self._start_hidden:
            window.present()
        self.hold()
        self._tray = TrayItem(
            on_activate=self._show_panel, on_secondary=self._show_panel,
            on_quit=self._quit,
        )
        self._provider.start(self._on_snapshot)
        self._schedule_top_right()

    def _on_window_realize(self, window) -> None:
        surface = window.get_surface()
        if not isinstance(surface, GdkX11.X11Surface):
            return  # Wayland: the compositor positions
        geo = window.get_display().get_primary_monitor().get_geometry()
        width = window.get_width() or _WINDOW_WIDTH
        _x11_move(surface.get_xid(),
                  geo.x + geo.width - width - _EDGE_MARGIN,
                  geo.y + _TOP_BAR_H)

    def _on_drag_begin(self, gesture, start_x: float, start_y: float) -> None:
        # record only — never begin_move here: drag-begin fires on every
        # plain press, and the WM grab it starts would swallow the
        # release (no button would ever click). The move starts on real
        # travel, in drag-update.
        self._drag_start = (start_x, start_y)
        self._drag_button = gesture.get_current_button()
        self._drag_moving = False

    def _on_drag_update(self, gesture, offset_x: float, offset_y: float) -> None:
        window = self._window
        if window is None or self._drag_moving:
            return
        if abs(offset_x) < _DRAG_THRESHOLD_PX and abs(offset_y) < _DRAG_THRESHOLD_PX:
            return  # still inside click territory
        self._drag_moving = True
        # the user owns the position from here: stop the retry loop so
        # it does not yank the window back mid-drag
        self._position_attempts = _POSITION_ATTEMPTS + 1
        sx, sy = self._drag_start
        coords = self._panel.translate_coordinates(
            window, sx + offset_x, sy + offset_y)
        surface = window.get_surface()
        if coords is None or surface is None:
            return
        # offset = the pointer's CURRENT position in window coords, so
        # the grab starts with the window exactly where it is (no jump)
        surface.begin_move(
            gesture.get_current_event_device(), self._drag_button,
            coords[0], coords[1], gesture.get_current_event_time(),
        )

    def _schedule_top_right(self) -> None:
        self._position_attempts = 0
        GLib.timeout_add(_POSITION_RETRY_MS, self._position_top_right)

    def _position_top_right(self) -> bool:
        window = self._window
        if window is None or not window.get_visible():
            return GLib.SOURCE_REMOVE
        surface = window.get_surface()
        if not isinstance(surface, GdkX11.X11Surface):
            return GLib.SOURCE_REMOVE  # Wayland: the compositor positions
        self._position_attempts += 1
        if self._position_attempts > _POSITION_ATTEMPTS:
            return GLib.SOURCE_REMOVE
        monitor = window.get_display().get_primary_monitor()
        geo = monitor.get_geometry()
        width = window.get_width() or _WINDOW_WIDTH
        xid = surface.get_xid()
        x = geo.x + geo.width - width - _EDGE_MARGIN
        _x11_move(xid, x, geo.y + _TOP_BAR_H)
        return GLib.SOURCE_CONTINUE

    def _on_close_request(self, _window) -> bool:
        _window.hide()
        return True

    def _on_visibility(self, window, _pspec) -> None:
        if isinstance(self._provider, ProviderHub):
            self._provider.set_panel_visible(window.get_visible())

    def _show_panel(self) -> None:
        if self._window is not None:
            self._window.present()
            self._schedule_top_right()

    def _quit(self) -> None:
        # defer: this runs inside the D-Bus Event handler — the
        # invocation must reply before the teardown yanks the
        # connection objects it lives on (a synchronous quit here
        # blocked the reply, verified live)
        GLib.idle_add(self._quit_now)

    def _quit_now(self) -> bool:
        # tray-menu Quit (and nothing else) stops perch itself; spawned
        # services are setsid — they keep running. Provider threads are
        # daemons and die with the process: calling provider.stop() on
        # the live main loop closes the SSE response while its reader
        # thread is blocked in it — a BufferedReader deadlock
        # (verified live). Same for unregistering the tray objects
        # inside the dispatch window (GDBus deadlock, verified live),
        # and for a do_shutdown chain-up override (hang, verified
        # live): quit() + process exit release everything.
        if self._window is not None:
            self._window.hide()
        self.quit()
        return GLib.SOURCE_REMOVE

    def _on_snapshot(self, snap) -> None:
        if self._panel is not None:
            self._panel.update(snap)
        if self._tray is not None:
            self._tray.update(snap)
        # content changed — the window must follow the panel's natural
        # height in BOTH directions (see _size_to_content)
        self._size_to_content()

    def _size_to_content(self) -> None:
        """GTK4 windows keep whatever size the WM last confirmed:
        neither shrinking NOR growing is re-requested once a size is
        acked. So the window is actively pushed toward the panel's
        natural height on every content change — but in one clean
        step per direction:

        GROWTH is pushed the moment it is seen (here, per frame
        during a revealer's expansion) — the WM stalls growth
        otherwise, leaving the window short of its content.

        SHRINKS wait for the natural height to settle first: right
        after a collapse the panel's measure cascades upward for a
        few layout passes (the squeezed sections re-measure taller),
        and pushing each intermediate value walks the window down in
        visible stages — the end-of-collapse juggle."""
        window, panel = self._window, self._panel
        if window is None or panel is None or not window.get_visible():
            return
        # any content change invalidates a shrink in flight
        self._cancel_window_anim()
        width = panel.get_width()
        if width <= 1:
            width = -1
        _mi, natural, _, _ = panel.measure(Gtk.Orientation.VERTICAL, width)
        if (natural and natural > panel.get_height() + 1
                and natural < panel.get_height() + 80):
            # growth, pushed live so the content is never clipped by a
            # lagging window — but a measure spike (records populate
            # mid-reveal) is not growth: pushing it overshoots the
            # window and pops it back; the animator lands the move
            window.set_default_size(_WINDOW_WIDTH, natural)
        # the settle watcher runs the shrink half
        self._natural_seen = None
        self._nudged = False
        if self._size_watch == 0:
            self._size_watch = GLib.timeout_add(40, self._size_settle)

    def _size_settle(self) -> bool:
        window, panel = self._window, self._panel
        if window is None or panel is None or not window.get_visible():
            self._size_watch = 0
            return GLib.SOURCE_REMOVE
        width = panel.get_width()
        if width <= 1:
            width = -1
        _mi, natural, _, _ = panel.measure(Gtk.Orientation.VERTICAL, width)
        if not natural:
            self._size_watch = 0
            return GLib.SOURCE_REMOVE
        if natural != self._natural_seen:
            # the natural height is still moving — wait for it
            self._natural_seen = natural
            return GLib.SOURCE_CONTINUE
        if (self._nudged is False and natural < panel.get_height() - 2
                and window.get_height() > natural + 28):
            # the measure is stable but stale: the squeezed sections
            # re-measure taller only once an allocation pass runs, so
            # force one with a 2px shrink — invisible, and the natural
            # that follows is the true settled height
            self._nudged = True
            window.set_default_size(
                _WINDOW_WIDTH, max(1, window.get_height() - 2))
            return GLib.SOURCE_CONTINUE
        # stable: finish the move animated, one small step per WM
        # application (~110ms each — the WM serialises resize
        # requests, so pushing faster only coalesces into one big
        # visible jump, the very stretch this avoids)
        self._size_watch = 0
        self._animate_window(natural)
        return GLib.SOURCE_REMOVE

    def _animate_window(self, natural: int) -> None:
        """A size change applied in one big WM step shows the
        compositor a frame or two of stale content stretched into
        the new geometry — icons and bars visibly distort. Walking
        the height over in small steps keeps the compositor within a
        few pixels at all times. The default size maps one-to-one to
        the window height (floored by the content's minimum), so the
        interpolation runs in window heights; the panel's margin
        (constant) bridges the natural height to the window's."""
        window, panel = self._window, self._panel
        chrome = window.get_height() - panel.get_height()
        start = window.get_height()
        target = natural + chrome
        if abs(start - target) <= 4:
            window.set_default_size(_WINDOW_WIDTH, natural)
            return
        # ~2.5ms of animation per pixel: a full expander is ~0.5s,
        # the WM applies one step per ~110ms — steps stay ~35px
        duration_us = max(250_000, abs(target - start) * 2_500)
        t0 = None
        last_push = None

        def tick(_widget, frame_clock) -> bool:
            nonlocal t0, last_push
            now = frame_clock.get_frame_time()
            if t0 is None:
                t0 = now
            if last_push is None or now - last_push >= 33_000:
                # one visible WM step per compositor frame pair — a
                # burst of resize requests gets coalesced into a
                # single jump again
                last_push = now
                p = min(1.0, (now - t0) / duration_us)
                # linear: the WM applies steps at its own ~110ms
                # cadence — eased motion concentrates the change in
                # the first applied step, one big visible stretch
                value = round(start + (target - start) * p)
                window.set_default_size(
                    _WINDOW_WIDTH, natural if p >= 1.0 else value)
                if p >= 1.0:
                    self._window_anim = None
                    return GLib.SOURCE_REMOVE
            return GLib.SOURCE_CONTINUE

        self._cancel_window_anim()
        self._window_anim = window.add_tick_callback(tick)

    def _cancel_window_anim(self) -> None:
        if self._window_anim is not None and self._window is not None:
            self._window.remove_tick_callback(self._window_anim)
        self._window_anim = None

    def _on_intent(self, intent, enabled: bool) -> None:
        note = "" if enabled else " (disabled in this state)"
        print(f"intent: {intent}{note}", flush=True)
        if not enabled:
            return
        action = self._executor_for(intent)
        if action is not None:
            # never on the main loop: HTTP and subprocess work blocks GTK
            threading.Thread(target=action, daemon=True).start()

    def _executor_for(self, intent):
        """Both sections' intents execute live. Only enabled intents
        reach here (the UI filters the rest)."""
        if isinstance(intent, intents.SwapStart):
            return lambda: swap_exec.start_daemon(self._set_swap_pending)
        if isinstance(intent, intents.SwapStop):
            return swap_exec.stop_daemon
        if isinstance(intent, intents.Preload):
            return lambda: swap_exec.preload(intent.id)
        if isinstance(intent, intents.Unload):
            return lambda: swap_exec.unload(intent.id)
        if isinstance(intent, intents.UnloadAll):
            return swap_exec.unload_all
        if isinstance(intent, intents.PauseAll):
            return swap_exec.pause_all
        if isinstance(intent, intents.Resume):
            return swap_exec.resume
        if isinstance(intent, intents.OpenSwapUi):
            return swap_exec.open_swap_ui
        if isinstance(intent, intents.ComfyStart):
            return lambda: comfy_exec.start(
                self._set_comfy_pending, self._set_comfy_start_log
            )
        if isinstance(intent, intents.ComfyStop):
            return self._comfy_stop
        if isinstance(intent, intents.ComfyRestart):
            return self._comfy_restart
        if isinstance(intent, intents.OpenComfyUi):
            return comfy_exec.open_comfy_ui
        if isinstance(intent, intents.OpenComfyLog):
            return comfy_exec.open_comfy_log
        if isinstance(intent, intents.OpenRenderOutput):
            return lambda: comfy_exec.open_render_output(
                intent.filename, intent.subfolder)
        if isinstance(intent, intents.CancelJob):
            return lambda: comfy_exec.cancel_job(intent.id)
        if isinstance(intent, intents.CancelAllJobs):
            return comfy_exec.cancel_all_jobs
        if isinstance(intent, intents.Free):
            return comfy_exec.free
        return None

    def _comfy_stop(self) -> None:
        result = comfy_exec.stop()
        if result is not None:
            self._set_comfy_note(result[1])

    def _comfy_restart(self) -> None:
        result = comfy_exec.restart(
            self._set_comfy_pending, self._set_comfy_start_log
        )
        if result is not None:
            self._set_comfy_note(result[1])

    def _set_swap_pending(self, pending) -> None:
        if isinstance(self._provider, ProviderHub):
            self._provider.set_swap_pending(pending)

    def _set_comfy_pending(self, pending) -> None:
        if isinstance(self._provider, ProviderHub):
            self._provider.set_comfy_pending(pending)

    def _set_comfy_note(self, note: str | None) -> None:
        if isinstance(self._provider, ProviderHub):
            self._provider.set_comfy_note(note)

    def _set_comfy_start_log(self, path: str | None) -> None:
        if isinstance(self._provider, ProviderHub):
            self._provider.set_comfy_start_log(path)


def main() -> None:
    # dev convenience: Ctrl+C terminates (with the tray the app outlives
    # the window; SIGTERM is the designed stop path)
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    if os.environ.get("PERCH_PROVIDER") == "mock":
        provider: Provider = MockProvider()
    else:
        provider = ProviderHub()
    app = PerchApp(provider, start_hidden="--hidden" in sys.argv)
    sys.exit(app.run(None))
