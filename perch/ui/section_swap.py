"""The llama-swap section: light, power toggle (Start when the daemon is
down, Stop when it is running), pause/resume, unload-all, open swap UI,
and the collapsed "Models" expander (chips + version/logs footer)."""

from __future__ import annotations

from gi.repository import Gtk

from perch import intents, state
from perch.ui import chips
from perch.ui.buttons import icon_button, set_dimmed, set_icon
from perch.ui.lights import indicator_light, update_light

_SECTION_ICON = "perch-cpu-symbolic"


class SwapSection(Gtk.Box):
    def __init__(self, on_intent):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.add_css_class("sec")
        self._on_intent = on_intent
        self._enabled = {"power": True, "pause": False, "unload_all": False,
                         "open_ui": False, "logs": False}
        self._paused = False

        row = Gtk.Box(spacing=8)
        section_icon = Gtk.Image.new_from_icon_name(_SECTION_ICON)
        section_icon.set_pixel_size(18)
        row.append(section_icon)
        self._light = indicator_light("idle")
        row.append(self._light)
        row.append(Gtk.Box(hexpand=True))

        self._power = icon_button("media-playback-stop-symbolic", "Stop llama-swap")
        self._power.add_css_class("power")
        self._power.connect("clicked", lambda *_: self._power_clicked())
        row.append(self._power)

        self._pause = icon_button("media-playback-pause-symbolic", "Stop all inference")
        self._pause.connect("clicked", lambda *_: self._pause_clicked())
        row.append(self._pause)

        self._unload_all = icon_button(
            "edit-clear-all-symbolic", "Unload all (also embedding)")
        self._unload_all.connect("clicked", lambda *_: self._fire("unload_all", intents.UnloadAll()))
        row.append(self._unload_all)

        self._open_ui = icon_button("window-new-symbolic", "Open swap UI")
        self._open_ui.connect("clicked", lambda *_: self._fire("open_ui", intents.OpenSwapUi()))
        row.append(self._open_ui)

        self._logs_toggle = icon_button("utilities-terminal-symbolic", "Logs")
        self._logs_toggle.connect("clicked", lambda *_: self._toggle_logs())
        row.append(self._logs_toggle)

        self._expand = icon_button("pan-down-symbolic", "Models")
        self._expand.connect("clicked", lambda *_: self._toggle_models())
        row.append(self._expand)
        self.append(row)

        # two independent disclosures: the model chips, and the
        # version/logs footer — the user decides each
        self._chips = chips.ModelChips(on_intent)
        self._models_revealer = Gtk.Revealer()
        self._models_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self._models_revealer.set_child(self._chips)
        self.append(self._models_revealer)

        self._logs_revealer = Gtk.Revealer()
        self._logs_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        footer = Gtk.Box(spacing=8)
        self._version = Gtk.Label(label="llama-swap")
        self._version.add_css_class("detail")
        footer.append(self._version)
        footer.append(Gtk.Box(hexpand=True))
        self._logs = Gtk.Button.new_with_label("logs")
        self._logs.add_css_class("flat")
        self._logs.set_has_frame(False)
        self._logs.set_tooltip_text("Open swap UI")
        self._logs.connect("clicked", lambda *_: self._fire("logs", intents.OpenSwapUi()))
        footer.append(self._logs)
        self._logs_revealer.set_child(footer)
        self.append(self._logs_revealer)

    def update(self, snap: state.SwapSnapshot) -> None:
        down = not snap.reachable
        any_loaded = any(m.state is state.ModelLoadState.LOADED for m in snap.models)
        self._paused = snap.paused

        if down:
            update_light(self._light, "err")
        elif snap.paused:
            update_light(self._light, "warn")
        elif snap.last_error and not any_loaded:
            update_light(self._light, "warn")
        elif any_loaded:
            update_light(self._light, "on")
        else:
            update_light(self._light, "idle")

        # power toggle: the single home of the daemon lifecycle pair
        set_icon(self._power, "media-playback-start-symbolic" if down else "media-playback-stop-symbolic")
        self._power.set_tooltip_text("Start llama-swap" if down else "Stop llama-swap")
        self._enabled["power"] = True
        self._down = down

        if snap.paused:
            set_icon(self._pause, "media-playback-start-symbolic")
            self._pause.set_tooltip_text("Resume")
            self._enabled["pause"] = not down
        else:
            set_icon(self._pause, "media-playback-pause-symbolic")
            self._pause.set_tooltip_text("Stop all inference")
            self._enabled["pause"] = not down

        self._enabled["unload_all"] = not down
        set_dimmed(self._unload_all, down)
        self._enabled["open_ui"] = not down
        set_dimmed(self._open_ui, down)
        self._enabled["logs"] = not down
        set_dimmed(self._logs, down)

        self._chips.update(snap.models, enabled=not down)
        self._version.set_text(f"llama-swap {snap.version}" if snap.version else "llama-swap")

    def _power_clicked(self) -> None:
        intent = intents.SwapStart() if self._down else intents.SwapStop()
        self._fire("power", intent)

    def _pause_clicked(self) -> None:
        intent = intents.Resume() if self._paused else intents.PauseAll()
        self._fire("pause", intent)

    def _fire(self, name: str, intent) -> None:
        self._on_intent(intent, self._enabled.get(name, False))

    def _toggle_models(self) -> None:
        reveal = not self._models_revealer.get_reveal_child()
        self._models_revealer.set_reveal_child(reveal)
        set_icon(self._expand, "pan-up-symbolic" if reveal else "pan-down-symbolic")

    def _toggle_logs(self) -> None:
        reveal = not self._logs_revealer.get_reveal_child()
        self._logs_revealer.set_reveal_child(reveal)
        set_icon(self._logs_toggle, "pan-up-symbolic" if reveal else "pan-down-symbolic")
