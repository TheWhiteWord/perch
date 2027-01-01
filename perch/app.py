"""App wiring — the only place providers and UI meet. The live hub
feeds the panel (both sections live: swap, ComfyUI); the full mock
remains available for UI work: `PERCH_PROVIDER=mock`. Intents execute
here at the boundary, never in `ui/`: both executor halves are live
(`executors/swap.py`, `executors/comfy.py`).

The demo harness (`--demo`, `make demo` — `tests/README.md` → Live
panel demo) runs the same panel beside the installed app, isolated:
its own D-Bus id, no tray icon (closing the window ends it), and
intents as printed no-ops unless `PERCH_DEMO_LIVE_INTENTS` opts into
real execution — state work can never stop the machine's services."""

from __future__ import annotations

import ctypes
import ctypes.util
import os
import signal
import sys
import threading
from pathlib import Path

from gi.repository import Adw, GdkX11, GLib, Gtk

from perch import config, intents
from perch.executors import comfy as comfy_exec
from perch.executors import swap as swap_exec
from perch.provider import Provider
from perch.provider_hub import ProviderHub
from perch.provider_mock import MockProvider
from perch.tray import TrayItem
from perch.ui.panel import Panel
from perch.ui.settings import SettingsPopover, SettingsSnapshot

_APP_ID = "org.perch.Panel"
_APP_ID_DEMO = "org.perch.PanelDemo"  # --demo: beside the installed app
_WINDOW_WIDTH = 348  # the mockup's 320px popover + window padding
_SETTINGS_CARD_WIDTH = 340  # measured settings card width + slack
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


def _xlib_load():
    global _xlib
    if _xlib is not None:
        return _xlib
    lib = ctypes.CDLL(ctypes.util.find_library("X11"))
    lib.XOpenDisplay.restype = ctypes.c_void_p
    lib.XMoveWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_int]
    lib.XSetWMNormalHints.argtypes = [
        ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(_XSizeHints)]
    lib.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
    lib.XDefaultRootWindow.restype = ctypes.c_ulong
    lib.XTranslateCoordinates.argtypes = [
        ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_int, ctypes.c_int,
        ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_ulong)]
    lib.XFlush.argtypes = [ctypes.c_void_p]
    _xlib = lib
    return lib


def _x11_move(xid: int, x: int, y: int) -> None:
    lib = _xlib_load()
    dpy = lib.XOpenDisplay(None)
    lib.XMoveWindow(dpy, xid, x, y)
    hints = _XSizeHints()
    hints.flags = _US_POSITION
    hints.x, hints.y = x, y
    lib.XSetWMNormalHints(dpy, xid, ctypes.byref(hints))
    lib.XFlush(dpy)


def _x11_window_pos(xid: int) -> tuple[int, int]:
    """Absolute root-relative position of a client window (X11 only)."""
    lib = _xlib_load()
    dpy = lib.XOpenDisplay(None)
    root = lib.XDefaultRootWindow(dpy)
    x, y = ctypes.c_int(), ctypes.c_int()
    child = ctypes.c_ulong()
    lib.XTranslateCoordinates(dpy, xid, root, 0, 0,
                              ctypes.byref(x), ctypes.byref(y), ctypes.byref(child))
    lib.XFlush(dpy)
    return x.value, y.value


class PerchApp(Adw.Application):
    def __init__(self, provider: Provider, start_hidden: bool = False,
                 demo: bool = False):
        # the demo's own id: D-Bus single-instance isolation, so it
        # runs beside the installed app instead of summoning it
        super().__init__(application_id=_APP_ID_DEMO if demo else _APP_ID)
        self._provider = provider
        self._start_hidden = start_hidden
        self._demo = demo
        self._panel = None
        self._window = None
        self._tray = None

    def do_activate(self) -> None:  # noqa: N802 — PyGObject vfunc naming
        window = Gtk.ApplicationWindow(application=self)
        window.set_title("perch — demo" if self._demo else "perch")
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

        self._panel = Panel(self._on_intent, self._shrink_to_content)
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

        settings_button = Gtk.Button()
        settings_button.add_css_class("panel-settings")
        settings_button.add_css_class("flat")
        settings_button.set_has_frame(False)
        settings_button.set_tooltip_text("Settings")
        settings_button.set_icon_name("perch-settings-symbolic")
        settings_button.set_halign(Gtk.Align.END)
        settings_button.set_valign(Gtk.Align.START)
        settings_button.set_margin_top(4)
        # 16px close inset + 24px button + 8px gap: the gear sits just
        # left of the X, not on top of it
        settings_button.set_margin_end(48)
        settings_button.connect("clicked", self._on_settings_clicked)
        overlay.add_overlay(settings_button)
        self._settings = SettingsPopover(settings_button, self._save_settings)
        overlay.add_overlay(close)
        window.set_child(overlay)
        if self._demo:
            # the demo must never be mistakable for the installed app:
            # an amber DEMO pill centered at the card's top — clear of
            # the ring gauge (top-left) and the close button (top-
            # right); the tooltip carries what it is running (state
            # source, no-op intents)
            tag = Gtk.Label(label="DEMO")
            tag.add_css_class("demo-tag")
            tag.set_halign(Gtk.Align.CENTER)
            tag.set_valign(Gtk.Align.START)
            tag.set_margin_top(4)
            source = (os.environ.get("PERCH_MOCK_FILE")
                      or os.environ.get("PERCH_MOCK_STATE") or "cycle")
            live = os.environ.get("PERCH_DEMO_LIVE_INTENTS") is not None
            tag.set_tooltip_text(
                f"Demo instance — state: {source}, intents "
                f"{'live' if live else 'logged no-ops'}; closing the "
                f"window ends the demo")
            overlay.add_overlay(tag)
        # the app lives in the tray: closing the panel hides it, the app
        # keeps observing (it is never the thing that stops the machine)
        window.connect("close-request", self._on_close_request)        # visibility is the comfy poll cadence signal (1 s open, 5 s not)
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
        if self._demo:
            # window-only: the installed app owns the tray ring, and
            # without hold() closing the window is the designed way out
            pass
        else:
            self.hold()
            self._tray = TrayItem(
                on_activate=self._show_panel, on_secondary=self._show_panel,
                on_show=lambda ts: self._present_panel(ts),
                on_hide=self._hide_panel, on_front=self._raise_panel,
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
        if self._demo:
            return False  # no tray to keep it alive: closing ends the demo
        _window.hide()
        return True

    def _show_panel(self, timestamp: int | None = None) -> None:
        # Activate / middle-click: open when hidden; when visible but
        # buried, raise (the menu's Show is the open path only — its
        # label and the extra items follow the panel's state)
        if self._window is not None and self._window.get_visible():
            self._raise_panel()
        else:
            self._present_panel(timestamp)

    def _present_panel(self, timestamp: int | None = None) -> None:
        """Open from hidden — a fresh map is its own event, so the
        compositor places it on top (the timestamp, the menu host's
        own click time, makes it exact where it counts, X11)."""
        if self._window is None:
            return
        if timestamp is not None:
            self._window.present_with_time(timestamp)
        else:
            self._window.present()
        self._schedule_top_right()

    def _hide_panel(self) -> None:
        if self._window is not None:
            self._window.hide()

    def _raise_panel(self, timestamp: int | None = None) -> None:
        """Bring a buried panel to the front, in place. Wayland grants
        a client no right to steal focus: a bare present() from a
        D-Bus call gets the "perch is ready" attention demand, and
        remapping (hide + present) raises but resets the compositor's
        placement (both verified live). The one activation right is
        the xdg-activation token the tray host mints per click and
        pushes over D-Bus; redeemed as the window's startup-id,
        present() raises in place (verified live on this session).
        Hosts that push no token get the X11 path: the click's own
        timestamp, which X11 honors directly."""
        if self._window is None:
            return
        token = (self._tray.take_activation_token()
                 if self._tray is not None else None)
        surface = self._window.get_surface()
        if token is not None and surface is not None and \
                not isinstance(surface, GdkX11.X11Surface):
            surface.set_startup_id(token)
            self._window.present()
            # the activate request is sent inside present(); a spent
            # token would be replayed by every later present, so clear
            # it — with "" through the surface API: a NULL clear via
            # Gtk.Window runs GTK's startup_id_is_fake() on NULL and
            # segfaults (verified live: python3 segfault at 0 in libc)
            surface.set_startup_id("")
        elif timestamp is not None:
            self._window.present_with_time(timestamp)
        else:
            self._window.present()

    def _on_visibility(self, window, _pspec) -> None:
        visible = window.get_visible()
        if isinstance(self._provider, ProviderHub):
            self._provider.set_panel_visible(visible)
        # the tray menu's items follow the panel's state
        if self._tray is not None:
            self._tray.set_panel_visible(visible)

    def _on_settings_clicked(self, _button: Gtk.Button | None = None) -> None:
        self._settings.refresh(self._settings_snapshot())
        window = self._window
        width = (window.get_width() if window is not None else 0) or _WINDOW_WIDTH
        self._settings.place_beside(width, self._settings_side())
        self._settings.popup()

    def _settings_side(self) -> Gtk.PositionType:
        """The card opens BESIDE the panel, on the side with room on the
        panel's own monitor: at the screen's right edge that is the
        panel's left, with space to the right it is the panel's right."""
        window = self._window
        if window is None:
            return Gtk.PositionType.LEFT
        surface = window.get_surface()
        if not isinstance(surface, GdkX11.X11Surface):
            # Wayland: the compositor owns the panel's position; its home
            # is the top-right corner, so the card goes to its left
            return Gtk.PositionType.LEFT
        x, _y = _x11_window_pos(surface.get_xid())
        display = window.get_display()
        monitor = display.get_monitor_at_surface(surface)
        if monitor is None:
            monitors = display.get_monitors()
            if monitors.get_n_items() > 0:
                monitor = monitors.get_item(0)
        if monitor is None:
            return Gtk.PositionType.LEFT
        geo = monitor.get_geometry()
        room_right = geo.x + geo.width - (x + window.get_width())
        if room_right >= _SETTINGS_CARD_WIDTH:
            return Gtk.PositionType.RIGHT
        return Gtk.PositionType.LEFT

    def _settings_snapshot(self) -> SettingsSnapshot:
        raw_swap = config.read_swap_settings()
        try:
            swap = config.resolve_swap()
            swap_values = (
                str(swap.directory),
                str(swap.binary),
                str(swap.config),
                str(swap.log),
            )
            swap_errors: tuple[str, ...] = ()
        except config.ConfigError as e:
            swap_values = tuple(
                raw_swap.get(key, "")
                for key in ("swap_dir", "swap_binary", "swap_config", "swap_log")
            )
            swap_errors = (f"{e.key}: {e.message}",)

        raw_comfy = config.read_comfy_settings()
        comfy_values: dict[str, str] = {}
        comfy_errors: list[str] = []
        for key in ("comfy_launcher", "comfy_cli", "comfy_venv"):
            try:
                value = getattr(config, key)()
            except config.ConfigError as e:
                comfy_values[key] = raw_comfy.get(key, "")
                comfy_errors.append(f"{e.key}: {e.message}")
                continue
            comfy_values[key] = str(value) if value is not None else ""

        return SettingsSnapshot(
            swap_dir=swap_values[0],
            swap_binary=swap_values[1],
            swap_config=swap_values[2],
            swap_log=swap_values[3],
            comfy_launcher=comfy_values.get("comfy_launcher", ""),
            comfy_cli=comfy_values.get("comfy_cli", ""),
            comfy_venv=comfy_values.get("comfy_venv", ""),
            errors=swap_errors + tuple(comfy_errors),
        )

    def _save_settings(
        self,
        directory: str,
        launcher: str,
        cli: str,
    ) -> tuple[bool, str]:
        if not directory:
            return False, "swap_dir is required"
        try:
            config.write_swap_paths(directory=directory)
            config.update_config_keys({
                "comfy_launcher": launcher or None,
                "comfy_cli": cli or None,
            })
        except (config.ConfigError, ValueError, OSError) as e:
            return False, str(e)
        self._settings.refresh(self._settings_snapshot(), "Saved.")
        return True, "Saved."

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
        # content may have shrunk (banners gone) — GTK windows never
        # shrink on their own once the WM has confirmed a size
        self._shrink_to_content()

    def _shrink_to_content(self) -> None:
        """GTK4 windows keep whatever size the WM last confirmed —
        neither direction is re-requested on its own. After content
        changes, size the window to the panel's natural height, both
        ways: shrinking (banners gone, an expander closed) and
        growing (an expander opened — without the push the window
        stalls short of its content)."""
        window, panel = self._window, self._panel
        if window is None or panel is None or not window.get_visible():
            return
        width = panel.get_width()
        if width <= 1:
            width = -1
        _mi, natural, _, _ = panel.measure(Gtk.Orientation.VERTICAL, width)
        if natural and abs(window.get_height() - natural) > 1:
            window.set_default_size(_WINDOW_WIDTH, natural)

    def _on_intent(self, intent, enabled: bool) -> None:
        note = "" if enabled else " (disabled in this state)"
        if self._demo and os.environ.get("PERCH_DEMO_LIVE_INTENTS") is None:
            # state work must never stop the machine's services: the
            # click is logged, nothing executes. The env opts into real
            # execution for the tests that need the side effects.
            print(f"demo intent: {intent}{note}", flush=True)
            return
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
        if isinstance(intent, intents.DropRenderOutput):
            return lambda: comfy_exec.drop_render_output(intent.filenames)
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
    app = PerchApp(provider, start_hidden="--hidden" in sys.argv,
                   demo="--demo" in sys.argv)
    if "--demo" in sys.argv:
        # the first log line: what this instance is, what feeds it,
        # and whether clicks execute — everything needed to tell it
        # apart from the installed app when reading a log or a ps
        source = (os.environ.get("PERCH_MOCK_FILE")
                  or os.environ.get("PERCH_MOCK_STATE") or "cycle")
        live = os.environ.get("PERCH_DEMO_LIVE_INTENTS") is not None
        print(f"demo: id={_APP_ID_DEMO} state={source} "
              f"intents={'live' if live else 'no-op'}", flush=True)
    sys.exit(app.run(None))
