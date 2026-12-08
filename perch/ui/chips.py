"""Model chip strip — one chip per configured model, icon per model kind;
loaded = green fill, starting = amber pulse, idle = neutral, all dimmed
when swap is down. Click a chip = preload or unload intent."""

from __future__ import annotations

from gi.repository import Gtk

from perch import intents, state
from perch.ui.buttons import AckTracker, icon_button, set_dimmed, set_icon

KIND_ICONS = {
    state.ModelKind.CHAT: "perch-chat-symbolic",
    state.ModelKind.VISION: "perch-vision-symbolic",
    state.ModelKind.EMBEDDING: "perch-embed-symbolic",
    state.ModelKind.TTS: "perch-tts-symbolic",
    state.ModelKind.ASR: "perch-asr-symbolic",
}


class ModelChips(Gtk.Box):
    """Chips persist across snapshots and update in place — rebuilding
    per snapshot replaced the widget under the pointer, flickering the
    hover highlight and tooltip (verified live). A changed model set is
    the only rebuild trigger.

    The strip wraps: the panel width is fixed, so a model the row
    cannot hold starts a new row and the window grows in height only,
    never in width. Rows are plain boxes of fixed-size chips — a
    partial row keeps its chips at the standard size (a wrapping
    flow box would stretch a lone last chip to the full row width)."""

    # 8 per row: chip 32 px (30 min-width + 1 px border) + 7 gaps of 6
    # = 298 <= the 304 px of section content at the fixed 348 px panel
    PER_ROW = 8

    def __init__(self, on_intent):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self._on_intent = on_intent
        self._acks = AckTracker()
        self._chips: dict[str, Gtk.Button] = {}
        self._kinds: dict[str, state.ModelKind] = {}
        self._models: dict[str, state.ModelInfo] = {}
        self._enabled = False

    def update(self, models: tuple[state.ModelInfo, ...], enabled: bool) -> None:
        self._enabled = enabled
        if tuple(m.id for m in models) != tuple(self._chips):
            child = self.get_first_child()
            while child is not None:
                nxt = child.get_next_sibling()
                self.remove(child)
                child = nxt
            self._chips = {}
            self._kinds = {}
            row = None
            for i, m in enumerate(models):
                if i % self.PER_ROW == 0:
                    row = Gtk.Box(spacing=6)
                    self.append(row)
                btn = self._chip(m)
                self._chips[m.id] = btn
                row.append(btn)
        for m in models:
            self._models[m.id] = m
            self._update_chip(self._chips[m.id], m)
        self._acks.settle(models)

    def _chip(self, model: state.ModelInfo) -> Gtk.Button:
        btn = icon_button(KIND_ICONS[model.kind], model.id)
        btn.add_css_class("chip")
        btn.connect("clicked", lambda *_: self._clicked(model.id))
        return btn

    def _update_chip(self, btn: Gtk.Button, model: state.ModelInfo) -> None:
        tooltip = f"{model.id} — {model.state.value}"
        if btn.get_tooltip_text() != tooltip:
            btn.set_tooltip_text(tooltip)
        if model.state is state.ModelLoadState.LOADED:
            btn.add_css_class("loaded")
        else:
            btn.remove_css_class("loaded")
        if model.state is state.ModelLoadState.STARTING:
            btn.add_css_class("starting")
        elif not self._acks.active(btn):
            btn.remove_css_class("starting")
        if self._kinds.get(model.id) != model.kind:
            set_icon(btn, KIND_ICONS[model.kind])
            self._kinds[model.id] = model.kind
        set_dimmed(btn, not self._enabled)

    def _clicked(self, model_id: str) -> None:
        m = self._models.get(model_id)
        if m is None:
            return
        btn = self._chips.get(model_id)
        if btn is not None and self._enabled:
            if m.state is state.ModelLoadState.LOADED:
                # unloading: cleared when the chip stops being loaded
                self._acks.add(
                    btn,
                    lambda ms: all(
                        x.id != model_id
                        or x.state is not state.ModelLoadState.LOADED
                        for x in ms))
            else:
                # preloading: cleared when the chip leaves idle — the
                # starting state's own pulse then takes over seamlessly
                self._acks.add(
                    btn,
                    lambda ms: all(
                        x.id != model_id
                        or x.state is not state.ModelLoadState.IDLE
                        for x in ms))
        intent = (
            intents.Unload(m.id)
            if m.state is state.ModelLoadState.LOADED
            else intents.Preload(m.id)
        )
        self._on_intent(intent, self._enabled)
