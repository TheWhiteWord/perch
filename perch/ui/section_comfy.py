"""The ComfyUI section: light + queue dots, the same power-toggle pattern
(Start when stopped, Stop when running), restart, cancel (shown only
while a job runs), free VRAM, open ComfyUI, the collapsed "More"
expander with the honest last-job line, and the logs disclosure — home
of the captured-start-log link that appears after a failed
panel-initiated start."""

from __future__ import annotations

from gi.repository import Gtk

from perch import intents, state
from perch.ui.banners import banner
from perch.ui.buttons import icon_button, set_dimmed, set_icon
from perch.ui.lights import indicator_light, update_light, queue_dots

_SECTION_ICON = "image-x-generic-symbolic"


class ComfySection(Gtk.Box):
    def __init__(self, on_intent):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.add_css_class("sec")
        self._on_intent = on_intent
        self._enabled = {"power": True, "restart": False, "cancel": False,
                         "free": False, "open_ui": False}

        row = Gtk.Box(spacing=6)  # tighter than swap: two more buttons can show here
        section_icon = Gtk.Image.new_from_icon_name(_SECTION_ICON)
        section_icon.set_pixel_size(18)
        row.append(section_icon)
        self._light = indicator_light("idle")
        row.append(self._light)
        self._status_extra = Gtk.Box(spacing=4)  # queue dots or "starting…"
        self._status_extra.set_valign(Gtk.Align.CENTER)
        row.append(self._status_extra)
        row.append(Gtk.Box(hexpand=True))

        self._power = icon_button("media-playback-stop-symbolic", "Stop ComfyUI")
        self._power.add_css_class("power")
        self._power.connect("clicked", lambda *_: self._power_clicked())
        row.append(self._power)

        self._restart = icon_button("view-refresh-symbolic", "Restart")
        self._restart.connect("clicked", lambda *_: self._fire("restart", intents.ComfyRestart()))
        row.append(self._restart)

        self._cancel = icon_button("process-stop-symbolic", "Cancel current job")
        self._cancel.connect("clicked", lambda *_: self._fire("cancel", intents.CancelJob(self._job_id)))
        self._cancel.set_visible(False)
        row.append(self._cancel)

        self._free = icon_button("edit-clear-symbolic", "Free VRAM")
        self._free.connect("clicked", lambda *_: self._fire("free", intents.Free()))
        row.append(self._free)

        self._open_ui = icon_button("window-new-symbolic", "Open ComfyUI")
        self._open_ui.connect("clicked", lambda *_: self._fire("open_ui", intents.OpenComfyUi()))
        row.append(self._open_ui)

        self._logs_toggle = icon_button("utilities-terminal-symbolic", "Logs")
        self._logs_toggle.connect("clicked", lambda *_: self._toggle_logs())
        row.append(self._logs_toggle)

        self._expand = icon_button("pan-down-symbolic", "More")
        self._expand.connect("clicked", lambda *_: self._toggle())
        row.append(self._expand)
        self.append(row)

        # live-but-broken: an HTTP answer from a running server that is
        # not a healthy ComfyUI — section-scoped, never a global banner
        # (one section's failure never blanks the other)
        self._error = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.append(self._error)

        # the version/logs footer opens on its own, like swap's —
        # ComfyUI's own UI is the log surface perch links to. A failed
        # panel-initiated start surfaces here too: the only link to
        # the captured log that holds the why
        self._logs_revealer = Gtk.Revealer()
        self._logs_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        footer = Gtk.Box(spacing=8)
        self._version = Gtk.Label(label="ComfyUI")
        self._version.add_css_class("detail")
        footer.append(self._version)
        footer.append(Gtk.Box(hexpand=True))
        self._start_log_link = Gtk.Button.new_with_label("start log")
        self._start_log_link.add_css_class("flat")
        self._start_log_link.add_css_class("link")
        self._start_log_link.set_has_frame(False)
        self._start_log_link.set_tooltip_text("Open the captured start log")
        self._start_log_link.set_visible(False)
        self._start_log_link.connect(
            "clicked", lambda *_: self._fire("start_log", intents.OpenComfyLog())
        )
        footer.append(self._start_log_link)
        self._logs_link = Gtk.Button.new_with_label("logs")
        self._logs_link.add_css_class("flat")
        self._logs_link.set_has_frame(False)
        self._logs_link.set_tooltip_text("Open ComfyUI")
        self._logs_link.connect("clicked", lambda *_: self._fire("open_ui", intents.OpenComfyUi()))
        footer.append(self._logs_link)
        self._logs_revealer.set_child(footer)
        self.append(self._logs_revealer)

        self._revealer = Gtk.Revealer()
        self._revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self._last_job = Gtk.Label(label="")
        self._last_job.add_css_class("detail")
        self._last_job.set_halign(Gtk.Align.START)
        self._revealer.set_child(self._last_job)
        self.append(self._revealer)
        self._job_id = None

    def update(self, snap: state.ComfySnapshot) -> None:
        stopped = not snap.running
        busy = snap.job_id is not None
        broken = snap.running and snap.last_error is not None

        if snap.pending is state.Pending.STARTING:
            update_light(self._light, "starting")
        elif stopped:
            update_light(self._light, "idle")
        elif broken:
            update_light(self._light, "warn")
        elif busy:
            update_light(self._light, "busy")
        else:
            update_light(self._light, "on")

        for child in self._children(self._error):
            self._error.remove(child)
        if broken:
            self._error.append(banner(
                "warn", "dialog-warning-symbolic", snap.last_error
            ))

        # queue dots while a job runs; "starting…" only for a start the
        # panel itself initiated
        for child in self._children(self._status_extra):
            self._status_extra.remove(child)
        if snap.pending is state.Pending.STARTING:
            label = Gtk.Label(label="starting…")
            label.add_css_class("detail")
            self._status_extra.append(label)
        elif snap.running and busy:
            self._status_extra.append(queue_dots(snap.queue_depth))

        set_icon(self._power, "media-playback-start-symbolic" if stopped else "media-playback-stop-symbolic")
        self._power.set_tooltip_text("Start ComfyUI" if stopped else "Stop ComfyUI")
        self._enabled["power"] = True
        self._stopped = stopped

        self._enabled["restart"] = not stopped
        set_dimmed(self._restart, stopped)
        self._job_id = snap.job_id
        self._cancel.set_visible(busy)  # the one shown-only-while-running control
        self._enabled["cancel"] = not stopped
        self._enabled["free"] = not stopped
        set_dimmed(self._free, stopped)
        self._enabled["open_ui"] = not stopped
        set_dimmed(self._open_ui, stopped)

        self._enabled["open_ui"] = not stopped
        set_dimmed(self._open_ui, stopped)
        set_dimmed(self._logs_link, stopped)
        # the failed-start log link: visible only while a panel-initiated
        # start's captured log is the active diagnostic (cleared when
        # the server is up — the provider owns that transition)
        self._start_log_link.set_visible(snap.start_log is not None)
        self._enabled["start_log"] = snap.start_log is not None

        if snap.last_job:
            self._last_job.set_text(f"last job used {snap.last_job}")
            self._last_job.set_visible(True)
        else:
            self._last_job.set_visible(False)
        self._version.set_text(f"ComfyUI {snap.version}" if snap.version else "ComfyUI")

    def _power_clicked(self) -> None:
        intent = intents.ComfyStart() if self._stopped else intents.ComfyStop()
        self._fire("power", intent)

    def _fire(self, name: str, intent) -> None:
        self._on_intent(intent, self._enabled.get(name, False))

    @staticmethod
    def _children(box: Gtk.Box):
        child = box.get_first_child()
        while child is not None:
            yield child
            child = child.get_next_sibling()

    def _toggle(self) -> None:
        reveal = not self._revealer.get_reveal_child()
        self._revealer.set_reveal_child(reveal)
        set_icon(self._expand, "pan-up-symbolic" if reveal else "pan-down-symbolic")

    def _toggle_logs(self) -> None:
        # the terminal icon stays put — the reveal itself shows the state
        self._logs_revealer.set_reveal_child(
            not self._logs_revealer.get_reveal_child()
        )
