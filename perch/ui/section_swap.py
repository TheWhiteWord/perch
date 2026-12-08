"""The llama-swap section: light, power toggle (Start when the daemon is
down, Stop when it is running), pause/resume, unload-all, open swap UI,
and the collapsed "Models" expander (chips + version line)."""

from __future__ import annotations

from gi.repository import Gtk

from perch import intents, state
from perch.ui import chips
from perch.ui.buttons import AckTracker, icon_button, set_dimmed, set_icon
from perch.ui.lights import indicator_light, update_light

_SECTION_ICON = "perch-cpu-symbolic"


class SwapSection(Gtk.Box):
    def __init__(self, on_intent):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.add_css_class("sec")
        self._on_intent = on_intent
        self._acks = AckTracker()
        self._enabled = {"power": True, "pause": False, "unload_all": False,
                         "open_ui": False}
        self._paused = False

        row = Gtk.Box(spacing=8)
        section_icon = Gtk.Image.new_from_icon_name(_SECTION_ICON)
        section_icon.set_pixel_size(18)
        row.append(section_icon)
        self._light = indicator_light("idle")
        row.append(self._light)
        row.append(Gtk.Box(hexpand=True))

        self._power = icon_button("perch-stop-symbolic", "Stop llama-swap")
        self._power.add_css_class("power")
        self._power.connect("clicked", lambda *_: self._power_clicked())
        row.append(self._power)

        self._pause = icon_button("perch-pause-symbolic", "Stop all inference")
        self._pause.connect("clicked", lambda *_: self._pause_clicked())
        row.append(self._pause)

        self._unload_all = icon_button(
            "perch-unload-all-symbolic", "Unload all (also embedding)")
        self._unload_all.connect("clicked", lambda *_: self._unload_all_clicked())
        row.append(self._unload_all)

        self._open_ui = icon_button("perch-open-external-symbolic", "Open swap UI")
        self._open_ui.connect("clicked", lambda *_: self._fire("open_ui", intents.OpenSwapUi()))
        row.append(self._open_ui)

        self._expand = icon_button("perch-expand-symbolic", "Models")
        self._expand.connect("clicked", lambda *_: self._toggle_models())
        row.append(self._expand)
        # the section box keeps a 12px end margin (panel.py, symmetric
        # in the card); every child keeps the section's content inset
        row.set_margin_end(10)
        self.append(row)

        # the Models expander: chips plus the version line — the
        # version is detail info, it lives in the detail layer
        self._chips = chips.ModelChips(on_intent)
        self._version = Gtk.Label(label="llama-swap")
        self._version.add_css_class("detail")
        self._version.set_halign(Gtk.Align.START)
        expander = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        expander.append(self._chips)
        expander.append(self._version)
        self._models_revealer = Gtk.Revealer()
        self._models_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self._models_revealer.set_margin_end(10)
        self._models_revealer.set_child(expander)
        self.append(self._models_revealer)

    def update(self, snap: state.SwapSnapshot) -> None:
        down = not snap.reachable
        any_loaded = any(m.state is state.ModelLoadState.LOADED for m in snap.models)
        self._paused = snap.paused

        # the light reads the server, the load, or the trouble:
        # red = down, amber = paused or empty-with-error, solid green
        # = models in memory, green ring = up with nothing loaded
        if down:
            update_light(self._light, "err")
        elif snap.paused:
            update_light(self._light, "warn")
        elif snap.last_error and not any_loaded:
            update_light(self._light, "warn")
        elif any_loaded:
            update_light(self._light, "on")
        else:
            update_light(self._light, "up")

        # power toggle: the single home of the daemon lifecycle pair
        set_icon(self._power, "perch-start-symbolic" if down else "perch-stop-symbolic")
        self._power.set_tooltip_text("Start llama-swap" if down else "Stop llama-swap")
        self._enabled["power"] = True
        self._down = down

        if snap.paused:
            set_icon(self._pause, "perch-start-symbolic")
            self._pause.set_tooltip_text("Resume")
            self._enabled["pause"] = not down
        else:
            set_icon(self._pause, "perch-pause-symbolic")
            self._pause.set_tooltip_text("Stop all inference")
            self._enabled["pause"] = not down

        self._enabled["unload_all"] = not down
        set_dimmed(self._unload_all, down)
        self._enabled["open_ui"] = not down
        set_dimmed(self._open_ui, down)

        self._chips.update(snap.models, enabled=not down)
        self._version.set_text(f"llama-swap {snap.version}" if snap.version else "llama-swap")
        self._acks.settle(snap)
        # an in-flight action pulses the section light amber until a
        # snapshot confirms it landed — the same pulse the button shows
        if self._acks.any_active():
            update_light(self._light, "starting")

    def _power_clicked(self) -> None:
        if self._down:
            self._fire_ack(
                "power", self._power, lambda s: s.reachable, intents.SwapStart())
        else:
            self._fire_ack(
                "power", self._power, lambda s: not s.reachable, intents.SwapStop())

    def _pause_clicked(self) -> None:
        if self._paused:
            self._fire_ack(
                "pause", self._pause, lambda s: not s.paused, intents.Resume())
        else:
            self._fire_ack(
                "pause", self._pause, lambda s: s.paused, intents.PauseAll())

    def _unload_all_clicked(self) -> None:
        self._fire_ack(
            "unload_all", self._unload_all,
            lambda s: not any(
                m.state is state.ModelLoadState.LOADED for m in s.models),
            intents.UnloadAll())

    def _fire(self, name: str, intent) -> None:
        self._on_intent(intent, self._enabled.get(name, False))

    def _fire_ack(self, name: str, btn, condition, intent) -> None:
        """Emit with the in-flight amber pulse — enabled clicks only (a
        wrong-state click is a logged no-op and stays silent)."""
        enabled = self._enabled.get(name, False)
        if enabled:
            self._acks.add(btn, condition)
            update_light(self._light, "starting")
        self._on_intent(intent, enabled)

    def _toggle_models(self) -> None:
        reveal = not self._models_revealer.get_reveal_child()
        self._models_revealer.set_reveal_child(reveal)
        set_icon(self._expand, "perch-collapse-symbolic" if reveal else "perch-expand-symbolic")
