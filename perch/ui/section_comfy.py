"""The ComfyUI section: light + queue dots, the same power-toggle pattern
(Start when stopped, Stop when running), restart, cancel (shown only
while a job runs), free VRAM, open ComfyUI, the collapsed "More"
expander (last-job line + version), and an in-section amber notice
for the two states that need explaining: a live-but-broken server and
a failed panel-initiated start (the notice links to the captured
log)."""

from __future__ import annotations

from gi.repository import Gtk

from perch import intents, state
from perch.ui.banners import banner
from perch.ui.buttons import AckTracker, icon_button, set_dimmed, set_icon
from perch.ui.lights import indicator_light, update_light, queue_dots

_SECTION_ICON = "perch-image-symbolic"


class ComfySection(Gtk.Box):
    def __init__(self, on_intent):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.add_css_class("sec")
        self._on_intent = on_intent
        self._acks = AckTracker()
        self._enabled = {"power": True, "restart": False, "cancel": False,
                         "free": False, "open_ui": False, "start_log": False}

        row = Gtk.Box(spacing=8)  # same rhythm as swap: the button columns align
        section_icon = Gtk.Image.new_from_icon_name(_SECTION_ICON)
        section_icon.set_pixel_size(18)
        row.append(section_icon)
        self._light = indicator_light("idle")
        row.append(self._light)
        self._status_extra = Gtk.Box(spacing=4)  # queue dots or "starting…"
        self._status_extra.set_valign(Gtk.Align.CENTER)
        row.append(self._status_extra)
        row.append(Gtk.Box(hexpand=True))

        self._power = icon_button("perch-stop-symbolic", "Stop ComfyUI")
        self._power.add_css_class("power")
        self._power.connect("clicked", lambda *_: self._power_clicked())
        row.append(self._power)

        self._restart = icon_button("perch-restart-symbolic", "Restart")
        self._restart.connect("clicked", lambda *_: self._restart_clicked())
        row.append(self._restart)

        self._cancel = icon_button("perch-cancel-symbolic", "Cancel current job")
        self._cancel.connect("clicked", lambda *_: self._cancel_clicked())
        self._cancel.set_visible(False)
        row.append(self._cancel)

        self._free = icon_button("perch-free-symbolic", "Free VRAM")
        self._free.connect("clicked", lambda *_: self._free_clicked())
        row.append(self._free)

        self._open_ui = icon_button("perch-open-external-symbolic", "Open ComfyUI")
        self._open_ui.connect("clicked", lambda *_: self._fire("open_ui", intents.OpenComfyUi()))
        row.append(self._open_ui)

        self._expand = icon_button("perch-expand-symbolic", "More")
        self._expand.connect("clicked", lambda *_: self._toggle())
        row.append(self._expand)
        self.append(row)

        # section notices — never a global banner (one section's failure
        # never blanks the other): a live-but-broken server, or a failed
        # panel-initiated start whose captured log holds the why
        self._notice = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.append(self._notice)

        # the "More" expander: the honest last-job line plus the version
        # — detail info lives in the detail layer
        self._revealer = Gtk.Revealer()
        self._revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        more = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self._last_job = Gtk.Label(label="")
        self._last_job.add_css_class("detail")
        self._last_job.set_halign(Gtk.Align.START)
        more.append(self._last_job)
        self._version = Gtk.Label(label="ComfyUI")
        self._version.add_css_class("detail")
        self._version.set_halign(Gtk.Align.START)
        more.append(self._version)
        self._revealer.set_child(more)
        self.append(self._revealer)
        self._job_id = None

    def update(self, snap: state.ComfySnapshot) -> None:
        stopped = not snap.running
        busy = snap.job_id is not None
        broken = snap.running and snap.last_error is not None

        # same light language as swap: red = down, amber = starting or
        # live-but-broken, solid green pulse = a job rendering, green
        # ring = up and idle
        if snap.pending is state.Pending.STARTING:
            update_light(self._light, "starting")
        elif stopped:
            update_light(self._light, "err")
        elif broken:
            update_light(self._light, "warn")
        elif busy:
            update_light(self._light, "busy")
        else:
            update_light(self._light, "up")

        for child in self._children(self._notice):
            self._notice.remove(child)
        if broken:
            self._notice.append(banner(
                "warn", "perch-warning-symbolic", snap.last_error
            ))
        elif snap.start_log is not None:
            # a panel-initiated start that timed out — the captured log
            # is the only why-did-it-fail surface; cleared by the
            # provider when the server is up
            self._notice.append(banner(
                "warn", "perch-terminal-symbolic", "start failed",
                on_logs=lambda: self._fire("start_log", intents.OpenComfyLog()),
                link_label="start log",
                link_tooltip="Open the captured start log",
            ))
            self._enabled["start_log"] = True
        else:
            self._enabled["start_log"] = False

        # queue dots while a job runs; a panel-initiated start shows
        # nothing extra — the amber starting light carries the window
        for child in self._children(self._status_extra):
            self._status_extra.remove(child)
        if snap.running and busy:
            self._status_extra.append(queue_dots(snap.queue_depth))

        set_icon(self._power, "perch-start-symbolic" if stopped else "perch-stop-symbolic")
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

        if snap.last_job:
            self._last_job.set_text(f"last job used {snap.last_job}")
            self._last_job.set_visible(True)
        else:
            self._last_job.set_visible(False)
        self._version.set_text(f"ComfyUI {snap.version}" if snap.version else "ComfyUI")
        self._acks.settle(snap)
        # an in-flight action pulses the section light amber until a
        # snapshot confirms it landed — the same pulse the button shows
        if self._acks.any_active():
            update_light(self._light, "starting")

    def _power_clicked(self) -> None:
        if self._stopped:
            self._fire_ack(
                "power", self._power, lambda s: s.running, intents.ComfyStart())
        else:
            self._fire_ack(
                "power", self._power, lambda s: not s.running, intents.ComfyStop())

    def _restart_clicked(self) -> None:
        # first leg clears it (the stop); the start's pending window
        # covers the rest
        self._fire_ack(
            "restart", self._restart, lambda s: not s.running,
            intents.ComfyRestart())

    def _cancel_clicked(self) -> None:
        jid = self._job_id
        self._fire_ack(
            "cancel", self._cancel, lambda s: s.job_id != jid,
            intents.CancelJob(jid))

    def _free_clicked(self) -> None:
        # the release is async (~1 s) and lands in the card reading,
        # not the section snapshot — a short pulse, timeout-cleared
        self._fire_ack("free", self._free, lambda s: False, intents.Free(),
                       timeout_s=2.5)

    def _fire(self, name: str, intent) -> None:
        self._on_intent(intent, self._enabled.get(name, False))

    def _fire_ack(self, name: str, btn, condition, intent,
                  timeout_s: float | None = None) -> None:
        """Emit with the in-flight amber pulse — enabled clicks only (a
        wrong-state click is a logged no-op and stays silent)."""
        enabled = self._enabled.get(name, False)
        if enabled:
            self._acks.add(btn, condition, timeout_s)
            update_light(self._light, "starting")
        self._on_intent(intent, enabled)

    @staticmethod
    def _children(box: Gtk.Box):
        child = box.get_first_child()
        while child is not None:
            yield child
            child = child.get_next_sibling()

    def _toggle(self) -> None:
        reveal = not self._revealer.get_reveal_child()
        self._revealer.set_reveal_child(reveal)
        set_icon(self._expand, "perch-collapse-symbolic" if reveal else "perch-expand-symbolic")
