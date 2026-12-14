"""The ComfyUI section: light, the power-toggle pattern (Start when
stopped, Stop when running), restart, cancel (shown only while a job
runs), free VRAM (swapped to cancel-the-batch while a queue waits
behind the run), open ComfyUI, the collapsed "More" expander, and an
in-section amber notice for the two server states that need explaining
(a live-but-broken server, a failed panel-initiated start linking to
the captured log).

The main panel always shows the render bars — grey while idle or
stopped, the green job bar with the thin amber step bar under it while
a job generates (elapsed alone in the line when the job's progress is
private to its submitting client; the bars stay honestly grey). Under
them, while a batch waits, the queue box: one dot per batch entry in
submission order — the running job ringed, finished dots settled to
green or red until the batch drains — wrapping to another row instead
of ever widening the window.

The "More" expander holds the records list — every render the server
still remembers, newest on top, as objects composed of the frozen bar
(green = completed, red = failed or cancelled) and the outcome's text:
completed keeps its steps, duration, the saved output's file name and
true pixel size, and the requested checkpoint line plus a small picture
icon that opens the render's saved output; failed/cancelled show only
the red status word, the exception (or the steps it died at) on hover.
Five whole records fit; the wheel pages by one entry. The per-row X
and the clear button hide records and delete their cached preview
copies (view state over server truth — a ComfyUI restart empties the
list for real). No pause state exists: upstream has no pause mechanism,
and none is invented."""

from __future__ import annotations

import time

import math

import cairo
from gi.repository import GLib, Gtk, Pango

from perch import intents, state
from perch.ui.banners import banner
from perch.ui.buttons import AckTracker, icon_button, set_dimmed, set_icon
from perch.ui.lights import indicator_light, update_light

_SECTION_ICON = "perch-image-symbolic"
_RING_PX = 13  # 1px stroke, 2px breathing space, 7px dot, mirrored


class _RingDot(Gtk.Overlay):
    """The running dot's ring, drawn rather than a CSS border. The
    renderer cuts a border into four pieces; when the radius makes
    the shape a circle those pieces meet exactly at the cardinal
    points and their antialiased edges double-brighten at each meet.
    One stroked circle path has no joins at all. The stroke colour
    still lives in the stylesheet (.b-ring's color, inherited)."""

    def __init__(self, dot: Gtk.Widget):
        super().__init__()
        self.add_css_class("b-ring")
        self.set_halign(Gtk.Align.CENTER)
        self.set_valign(Gtk.Align.CENTER)
        area = Gtk.DrawingArea()
        area.set_content_width(_RING_PX)
        area.set_content_height(_RING_PX)
        area.set_draw_func(self._draw)
        self.set_child(area)
        dot.set_halign(Gtk.Align.CENTER)
        dot.set_valign(Gtk.Align.CENTER)
        self.add_overlay(dot)

    @staticmethod
    def _draw(area: Gtk.DrawingArea, cr: cairo.Context,
              width: int, height: int) -> None:
        cr.set_line_width(1.0)
        rgba = area.get_color()
        cr.set_source_rgba(rgba.red, rgba.green, rgba.blue, rgba.alpha)
        cr.arc(width / 2, height / 2, width / 2 - 0.5, 0, 2 * math.pi)
        cr.stroke()


class ComfySection(Gtk.Box):
    def __init__(self, on_intent):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.add_css_class("sec")
        self._on_intent = on_intent
        self._acks = AckTracker()
        self._enabled = {"power": True, "restart": False, "cancel": False,
                         "cancel_all": False, "free": False, "open_ui": False,
                         "start_log": False}

        # the section box keeps a 12px end margin (panel.py) so it sits
        # symmetric in the card; the records scroll still rides the
        # section box's edge (.sec has no end padding) — every other
        # child keeps the section's content inset
        row = Gtk.Box(spacing=8)  # same rhythm as swap: the button columns align
        row.set_margin_end(10)
        section_icon = Gtk.Image.new_from_icon_name(_SECTION_ICON)
        section_icon.set_pixel_size(18)
        row.append(section_icon)
        self._light = indicator_light("idle")
        row.append(self._light)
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
        # the free slot doubles as cancel-the-batch: while renders sit
        # in the queue, freeing VRAM is not the useful verb — stopping
        # the whole batch is (the single cancel keeps the running job)
        self._cancel_all = icon_button(
            "perch-cancel-all-symbolic", "Cancel the batch and clear the queue")
        self._cancel_all.connect("clicked", lambda *_: self._cancel_all_clicked())
        self._cancel_all.set_visible(False)
        row.append(self._cancel_all)

        self._open_ui = icon_button("perch-open-external-symbolic", "Open ComfyUI")
        self._open_ui.connect("clicked", lambda *_: self._fire("open_ui", intents.OpenComfyUi()))
        row.append(self._open_ui)

        self._expand = icon_button("perch-expand-symbolic", "More")
        self._expand.connect("clicked", lambda *_: self._toggle())
        row.append(self._expand)
        self.append(row)

        # the live block, in the main panel — always present: the two
        # bars, grey when nothing renders, green over amber while a job
        # runs; the queue box (only when a batch waits) sits under them
        # and the steps/timer line, so a batch expands downward instead
        # of pushing the bars apart
        # the two bars plus the elapsed line, always shown: grey while
        # idle or stopped, the running job's fill while it generates
        self._progress_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        self._progress_box.set_margin_end(10)
        self._bar_job = Gtk.ProgressBar()
        self._bar_job.add_css_class("pbar")
        self._bar_job.set_hexpand(True)
        self._progress_box.append(self._bar_job)
        self._bar_steps = Gtk.ProgressBar()
        self._bar_steps.add_css_class("pbar")
        self._bar_steps.add_css_class("steps")
        self._bar_steps.set_hexpand(True)
        self._progress_box.append(self._bar_steps)
        self._progress_line = Gtk.Label(label="")
        self._progress_line.add_css_class("detail")
        self._progress_line.set_halign(Gtk.Align.START)
        self._progress_box.append(self._progress_line)
        self.append(self._progress_box)
        # the queue box, under the bars and the line: appearing expands
        # the section downward — the bars never move when a batch forms
        self._queue_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self._queue_box.add_css_class("queue-box")
        self._queue_flow = Gtk.FlowBox()
        # not homogeneous: every dot takes its natural width — a
        # homogeneous cell is as wide as the ringed child, which reads
        # as air between the plain dots
        self._queue_flow.set_homogeneous(False)
        self._queue_flow.set_selection_mode(Gtk.SelectionMode.NONE)
        # the FlowBox's minimum width must fit a realistic batch on
        # one line: GTK measures the window's minimum height at the
        # content's MINIMUM width, where a min-of-1 lets every dot
        # stack into a column — the batch's height inflating the
        # window's floor ~48px above its content, so every shrink
        # undershot and popped back up. Fifteen dots ≈ 220px, well
        # inside the panel; a deeper queue still wraps at real width.
        self._queue_flow.set_min_children_per_line(15)
        # rows wrap at the bars' width — a deep queue never widens
        # the window, it takes another line of dots
        self._queue_flow.set_max_children_per_line(30)
        self._queue_flow.set_row_spacing(1)
        self._queue_flow.set_column_spacing(1)
        # the window's minimum height is measured at the panel's
        # MINIMUM width, where a FlowBox stacks its children into a
        # column — 7 dots tall here, inflating the window's floor 48px
        # above its content so every shrink undershot and popped back.
        # One dot row is the floor: real wrapping still grows.
        self._queue_flow.set_size_request(-1, _RING_PX)
        self._queue_box.append(self._queue_flow)
        self._queue_box.set_visible(False)
        self._queue_box.set_margin_end(10)
        self.append(self._queue_box)

        # section notices — never a global banner (one section's failure
        # never blanks the other): a live-but-broken server, or a failed
        # panel-initiated start whose captured log holds the why
        self._notice = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self._notice.set_margin_end(10)
        self.append(self._notice)

        # the "More" expander: the records list plus the version
        self._revealer = Gtk.Revealer()
        self._revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        more = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        # render records, newest first: server truth (`/api/jobs`
        # terminal rows) plus what the panel observed of each render —
        # the X and the clear button only hide rows (view state); the
        # list itself is never panel-owned
        self._dismissed = set()
        self._last_snap = None
        # whole-entry paging: every record row is the same height, and
        # the viewport is exactly five pitches tall, so no entry is
        # ever half-visible; the wheel steps one entry per notch and
        # rail drags snap to the nearest full entry when they settle
        self._rec_pitch = 50
        self._rec_snap_id = None
        records_area = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self._records_scroll = Gtk.ScrolledWindow()
        self._records_scroll.add_css_class("records-scroll")
        self._records_scroll.set_policy(
            Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self._records_scroll.set_propagate_natural_height(True)
        # five whole records fit before the list starts to scroll
        self._records_scroll.set_max_content_height(5 * self._rec_pitch)
        self._records_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        # the records scroll is the one child that rides the panel
        # card's edge; the scrollbar overlays the rows, so they keep a
        # 12px end gutter for the X buttons
        self._records_box.set_margin_end(12)
        self._records_scroll.set_child(self._records_box)
        records_area.append(self._records_scroll)
        wheel = Gtk.EventControllerScroll.new(
            Gtk.EventControllerScrollFlags.DISCRETE)
        # capture on the parent: the wheel is stepped before the
        # scrolled window's own smooth handling can split an entry
        wheel.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        wheel.connect("scroll", self._records_wheel)
        records_area.add_controller(wheel)
        self._records_scroll.get_vadjustment().connect(
            "value-changed", self._records_moved)
        more.append(records_area)
        self._records_area = records_area
        # the bottom line: the version at the left, the clear-records
        # eraser at its level on the right — no title row; the list
        # explains itself
        footer = Gtk.Box(spacing=6)
        footer.set_margin_end(10)
        self._version = Gtk.Label(label="ComfyUI")
        self._version.add_css_class("detail")
        self._version.set_halign(Gtk.Align.START)
        footer.append(self._version)
        footer.append(Gtk.Box(hexpand=True))
        self._clear_records = Gtk.Button()
        self._clear_records.set_icon_name("perch-unload-all-symbolic")
        self._clear_records.add_css_class("flat")
        self._clear_records.add_css_class("rec-clear")
        self._clear_records.set_has_frame(False)
        self._clear_records.set_tooltip_text("Hide every record")
        self._clear_records.connect("clicked", lambda *_: self._clear_clicked())
        footer.append(self._clear_records)
        more.append(footer)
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

        # the queue lives in the main-panel box now; a panel-initiated
        # start shows nothing extra — the amber starting light carries
        # the window (the status area keeps whatever the pending-start
        # notice put there)
        self._render_batch(snap)

        set_icon(self._power, "perch-start-symbolic" if stopped else "perch-stop-symbolic")
        self._power.set_tooltip_text("Start ComfyUI" if stopped else "Stop ComfyUI")
        self._enabled["power"] = True
        self._stopped = stopped

        self._enabled["restart"] = not stopped
        set_dimmed(self._restart, stopped)
        self._job_id = snap.job_id
        self._cancel.set_visible(busy)  # the one shown-only-while-running control
        self._enabled["cancel"] = not stopped
        # free VRAM and cancel-the-batch share one slot: the batch
        # verb takes it while anything still waits behind the run
        batch = busy and snap.queue_depth > 0
        self._free.set_visible(not batch)
        self._cancel_all.set_visible(batch)
        self._enabled["free"] = not stopped
        set_dimmed(self._free, stopped)
        self._enabled["cancel_all"] = not stopped
        set_dimmed(self._cancel_all, stopped)
        self._enabled["open_ui"] = not stopped
        set_dimmed(self._open_ui, stopped)

        self._set_progress(snap, busy)
        self._last_snap = snap
        self._render_records()
        self._version.set_text(f"ComfyUI {snap.version}" if snap.version else "ComfyUI")
        self._acks.settle(snap)
        # an in-flight action pulses the section light amber until a
        # snapshot confirms it landed — the same pulse the button shows
        if self._acks.any_active():
            update_light(self._light, "starting")

    def _set_progress(self, snap: state.ComfySnapshot, busy: bool) -> None:
        """The main-panel bars, always present: grey while idle or
        stopped, filled while a job runs. The fill joins only when
        the /ws observer is actually receiving this job's events —
        private progress (browser-submitted jobs) degrades to grey
        bars plus the elapsed line, never a faked fill. Snapshots
        land at 1 Hz while the panel is open, so the elapsed line
        ticks with them."""
        progress = snap.progress if busy else None
        if progress is not None:
            self._bar_job.set_fraction(min(progress.fraction, 1.0))
            self._bar_steps.set_fraction(
                min(progress.steps_done / progress.steps_total, 1.0)
                if progress.steps_total else 0.0)
            steps = f"step {progress.steps_done}/{progress.steps_total}"
        else:
            # the honest grey: no observer truth, no fill
            self._bar_job.set_fraction(0.0)
            self._bar_steps.set_fraction(0.0)
            steps = None
        elapsed = self._elapsed(snap.job_started_ms) if busy else None
        if steps is not None and elapsed is not None:
            self._progress_line.set_text(f"{steps} · {elapsed}")
        elif steps is not None:
            self._progress_line.set_text(steps)
        elif elapsed is not None:
            self._progress_line.set_text(f"{elapsed} elapsed")
        else:
            self._progress_line.set_text("")
        self._progress_line.set_visible(
            self._progress_line.get_text() != "")

    def _render_batch(self, snap: state.ComfySnapshot) -> None:
        """The queue box: one dot per batch entry, oldest submission
        first — the running job ringed, finished dots settled to
        their outcome colour, pending ones neutral. Visible only
        while a batch is actually waiting (more than one entry);
        a deep queue wraps to another row of dots instead of ever
        widening the window. The box rebuilds only when the batch
        actually changed — the 1 Hz snapshots are mostly identical."""
        batch = snap.batch
        show = len(batch) > 1
        self._queue_box.set_visible(show)
        if not show:
            self._batch_shown = ()
            return
        if tuple(batch) == getattr(self, "_batch_shown", ()):
            return
        self._batch_shown = tuple(batch)
        for child in list(self._queue_flow):
            self._queue_flow.remove(child)
        for dot in batch:
            self._queue_flow.append(self._batch_dot(dot))

    @staticmethod
    def _batch_dot(dot: state.JobDot) -> Gtk.Widget:
        """One queue entry: a 7px coloured dot. The FlowBox's
        homogeneous cells are as tall as the ringed child — centering
        keeps every dot its own size instead of filling the cell as a
        rounded square. The running one carries the light outer ring
        with breathing space."""
        inner = Gtk.Box()
        inner.add_css_class("b-dot")
        inner.set_halign(Gtk.Align.CENTER)
        inner.set_valign(Gtk.Align.CENTER)
        status = ("b-ok" if dot.status == "completed"
                  else "b-err" if dot.status in ("failed", "cancelled")
                  else "b-run" if dot.status == "running"
                  else "b-pend")
        inner.add_css_class(status)
        if dot.status != "running":
            return inner
        return _RingDot(inner)

    @staticmethod
    def _elapsed(started_ms: int | None) -> str | None:
        """create_time is the submitter's wall clock — same machine as
        the panel, so the difference is the honest run time."""
        if started_ms is None:
            return None
        seconds = max(0, int((time.time() * 1000 - started_ms) / 1000))
        h, rem = divmod(seconds, 3600)
        m, s = divmod(rem, 60)
        return (f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}")

    def _render_records(self) -> None:
        """The records list: newest terminal render on top, older ones
        pushed down; the X and the clear button hide ids (view state —
        the list itself is what the server still remembers)."""
        snap = self._last_snap
        for child in self._children(self._records_box):
            self._records_box.remove(child)
        visible = [rec for rec in snap.records
                   if rec.id not in self._dismissed]
        self._records_area.set_visible(bool(visible))
        self._clear_records.set_visible(len(visible) > 1)
        for rec in visible:
            self._records_box.append(self._record_row(rec))

    def _record_row(self, rec: state.JobRecord) -> Gtk.Box:
        """One terminal render as an object: the frozen bar (green =
        completed, red = failed/cancelled) and the outcome's text —
        completed: the small green output icon, steps, run duration,
        the saved output's file name and pixel size, and the
        requested checkpoint; failed/cancelled: the red status word,
        the details on hover."""
        # spacing 0 and the trough centered in the X button's height:
        # the row reads as bar-then-text with no dead band between
        row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        # a faint rounded box per record, so each render reads as one
        # distinct entry (the section's own card-in-card language)
        row.add_css_class("rec-row")
        bar_row = Gtk.Box(spacing=6)
        bar = Gtk.ProgressBar()
        # completed and failed read as full bars — the render is over,
        # not "40% done"; a cancel keeps the fraction it actually
        # reached (rec.fraction, honest 0.0 when never observed)
        full = rec.status in ("completed", "failed")
        bar.set_fraction(1.0 if full else min(rec.fraction, 1.0))
        bar.add_css_class("pbar")
        bar.add_css_class("rec")
        bar.add_css_class("ok" if rec.status == "completed" else "err")
        bar.set_hexpand(True)
        # the bar row is as tall as the X button (18px); without this
        # the 6px trough pins to the top of that taller allocation
        bar.set_valign(Gtk.Align.CENTER)
        bar_row.append(bar)
        dismiss = Gtk.Button()
        dismiss.set_icon_name("perch-close-symbolic")
        dismiss.add_css_class("flat")
        dismiss.add_css_class("rec-x")
        dismiss.set_has_frame(False)
        dismiss.set_tooltip_text("Hide this record")
        dismiss.connect("clicked", lambda *_: self._dismiss(rec))
        bar_row.append(dismiss)
        row.append(bar_row)

        info = self._fmt_duration(rec.duration_s)
        parts = []
        if rec.steps is not None:
            parts.append(f"{rec.steps[0]}/{rec.steps[1]} steps")
        if info is not None:
            parts.append(info)
        if rec.output is not None:
            # the saved output's own name (extension intact) and its
            # true pixel size, right after the run duration — what the
            # icon opens, named like it sits on disk
            parts.append(rec.output[0])
            if rec.dims is not None:
                parts.append(f"{rec.dims[0]}\u00d7{rec.dims[1]}")
        if rec.model is not None:
            parts.append(rec.model)
        joined = " · ".join(parts)

        if rec.status in ("failed", "cancelled"):
            # the outcome is the text: the red bar already says it, the
            # word says it again; what the row hides (the exception, or
            # the steps it died at) surfaces on hover
            word = Gtk.Label(label=rec.status)
            word.add_css_class("rec-err")
            word.add_css_class("rec-line")
            word.set_halign(Gtk.Align.START)
            row.set_tooltip_text(rec.error or joined or rec.status)
            row.append(word)
            return row

        line = Gtk.Box(spacing=4)
        line.add_css_class("rec-line")
        if rec.output is not None:
            # the section's own picture icon, small: the render's
            # saved output, one click from the default viewer
            open_btn = Gtk.Button()
            icon = Gtk.Image.new_from_icon_name(_SECTION_ICON)
            icon.set_pixel_size(14)
            open_btn.set_child(icon)
            open_btn.add_css_class("flat")
            open_btn.add_css_class("rec-open")
            open_btn.set_has_frame(False)
            open_btn.set_tooltip_text("Open the render's output image")
            filename, subfolder, _type = rec.output
            open_btn.connect(
                "clicked", lambda *_: self._on_intent(
                    intents.OpenRenderOutput(filename, subfolder), True))
            line.append(open_btn)
        label = Gtk.Label(label=joined if parts else rec.status)
        label.add_css_class("detail")
        label.set_halign(Gtk.Align.START)
        label.set_ellipsize(Pango.EllipsizeMode.END)
        # the full line on hover — the row ellipsizes long file names
        label.set_tooltip_text(joined or rec.status)
        line.append(label)
        row.append(line)
        return row

    def _dismiss(self, rec: state.JobRecord) -> None:
        """Hide the row and take the cached preview with it — the X is
        the owner's goodbye; view state and cache leave together. The
        record itself stays server truth, only unseen."""
        self._dismissed.add(rec.id)
        if rec.output is not None:
            self._on_intent(
                intents.DropRenderOutput((rec.output[0],)), True)
        self._render_records()

    def _records_wheel(self, ctrl, dx: float, dy: float) -> bool:
        """One wheel notch = one whole record, never a partial view:
        the value lands on the entry grid by construction."""
        adj = self._records_scroll.get_vadjustment()
        step = self._rec_pitch * (dy if abs(dy) >= abs(dx) else -dx)
        self._rec_set(adj, adj.get_value() + step)
        return True  # stop: the scrolled window's smooth wheel never runs

    def _records_moved(self, adj) -> None:
        """A rail drag (or any outside nudge) lands wherever it lands;
        when it settles, the view snaps to the nearest full entry."""
        if self._rec_snap_id is not None:
            GLib.Source.remove(self._rec_snap_id)
        self._rec_snap_id = GLib.timeout_add(120, self._records_snap, adj)

    def _records_snap(self, adj) -> bool:
        self._rec_snap_id = None
        self._rec_set(adj, round(adj.get_value() / self._rec_pitch)
                      * self._rec_pitch)
        return GLib.SOURCE_REMOVE

    def _rec_set(self, adj, value: float) -> None:
        upper = max(adj.get_upper() - adj.get_page_size(), 0.0)
        adj.set_value(min(max(value, 0.0), upper))

    def _clear_clicked(self) -> None:
        snap = self._last_snap
        if snap is not None:
            self._dismissed.update(rec.id for rec in snap.records)
            # the eraser is every X at once: the rows hide and their
            # cached previews go too
            names = tuple(rec.output[0] for rec in snap.records
                          if rec.output is not None)
            if names:
                self._on_intent(intents.DropRenderOutput(names), True)
        self._render_records()

    @staticmethod
    def _fmt_duration(seconds: int | None) -> str | None:
        """Run duration from the row's execution times — static, so no
        ticking: under a minute reads as seconds."""
        if seconds is None:
            return None
        if seconds < 60:
            return f"{seconds}s"
        h, rem = divmod(seconds, 3600)
        m, s = divmod(rem, 60)
        return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"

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

    def _cancel_all_clicked(self) -> None:
        # the pulse settles when the queue is fully drained — the next
        # snapshot shows no running job and nothing pending
        self._fire_ack(
            "cancel_all", self._cancel_all,
            lambda s: s.job_id is None and s.queue_depth == 0,
            intents.CancelAllJobs(), timeout_s=6.0)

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
    def _children(box: Gtk.Box) -> list:
        """The box's children as a list — a generator breaks under
        remove-while-iterating (an unparented child has no siblings,
        so the walk stops after the first removal)."""
        children = []
        child = box.get_first_child()
        while child is not None:
            children.append(child)
            child = child.get_next_sibling()
        return children

    def _toggle(self) -> None:
        reveal = not self._revealer.get_reveal_child()
        self._revealer.set_reveal_child(reveal)
        set_icon(self._expand, "perch-collapse-symbolic" if reveal else "perch-expand-symbolic")
