"""Model chip grid — one chip per configured model, icon per model kind;
loaded = green fill, starting = amber pulse, idle = neutral, all dimmed
when swap is down. Click a chip = preload or unload intent."""

from __future__ import annotations

from gi.repository import Gtk

from perch import intents, state
from perch.ui.buttons import icon_button, set_dimmed, set_icon

KIND_ICONS = {
    state.ModelKind.CHAT: "perch-chat-symbolic",
    state.ModelKind.VISION: "camera-photo-symbolic",
    state.ModelKind.EMBEDDING: "perch-embed-symbolic",
    state.ModelKind.TTS: "audio-volume-high-symbolic",
    state.ModelKind.ASR: "audio-input-microphone-symbolic",
}


class ModelChips(Gtk.Box):
    """Rebuilt from every snapshot — stateless, no panel-side memory."""

    def __init__(self, on_intent):
        super().__init__(spacing=6, homogeneous=True)
        self._on_intent = on_intent

    def update(self, models: tuple[state.ModelInfo, ...], enabled: bool) -> None:
        child = self.get_first_child()
        while child is not None:
            nxt = child.get_next_sibling()
            self.remove(child)
            child = nxt
        for m in models:
            self.append(self._chip(m, enabled))

    def _chip(self, model: state.ModelInfo, enabled: bool) -> Gtk.Button:
        btn = icon_button(
            KIND_ICONS[model.kind], f"{model.id} — {model.state.value}")
        btn.add_css_class("chip")
        if model.state is state.ModelLoadState.LOADED:
            btn.add_css_class("loaded")
        elif model.state is state.ModelLoadState.STARTING:
            btn.add_css_class("starting")
        set_icon(btn, KIND_ICONS[model.kind])
        set_dimmed(btn, not enabled)
        intent = (
            intents.Unload(model.id)
            if model.state is state.ModelLoadState.LOADED
            else intents.Preload(model.id)
        )
        btn.connect("clicked", lambda *_: self._on_intent(intent, enabled))
        return btn
