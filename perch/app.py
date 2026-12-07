"""App wiring — the only place providers and UI meet. Stage 1: the mock
provider feeds the panel; intents are received and logged, never executed
(executors land in Stage 2/3)."""

from __future__ import annotations

import sys
from pathlib import Path

from gi.repository import Adw, Gtk

from perch.provider import Provider
from perch.provider_mock import MockProvider
from perch.ui.panel import Panel

_APP_ID = "org.perch.Panel"
_WINDOW_WIDTH = 348  # the mockup's 320px popover + window padding
_ICONS_DIR = Path(__file__).resolve().parent / "icons"
_STYLE = Path(__file__).resolve().parent / "ui" / "style.css"


class PerchApp(Adw.Application):
    def __init__(self, provider: Provider):
        super().__init__(application_id=_APP_ID)
        self._provider = provider
        self._panel = None

    def do_activate(self) -> None:  # noqa: N802 — PyGObject vfunc naming
        window = Gtk.ApplicationWindow(application=self)
        window.set_title("perch")
        window.set_default_size(_WINDOW_WIDTH, -1)
        # popover-style shell: no titlebar (a floating close X instead),
        # the panel drawn as a translucent rounded card over the desktop
        window.set_decorated(False)

        display = window.get_display()
        Gtk.IconTheme.get_for_display(display).add_search_path(str(_ICONS_DIR))

        css = Gtk.CssProvider()
        css.load_from_path(str(_STYLE))
        Gtk.StyleContext.add_provider_for_display(
            display, css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

        self._panel = Panel(self._on_intent)
        close = Gtk.Button()
        close.add_css_class("panel-close")
        close.add_css_class("flat")
        close.set_has_frame(False)
        close.set_tooltip_text("Close")
        close.set_icon_name("window-close-symbolic")
        close.set_halign(Gtk.Align.END)
        close.set_valign(Gtk.Align.START)
        close.set_margin_top(4)
        close.set_margin_end(4)
        close.connect("clicked", lambda *_: window.close())

        overlay = Gtk.Overlay()
        overlay.set_child(self._panel)
        overlay.add_overlay(close)
        window.set_child(overlay)
        window.present()
        self._provider.start(self._on_snapshot)

    def _on_snapshot(self, snap) -> None:
        if self._panel is not None:
            self._panel.update(snap)

    def _on_intent(self, intent, enabled: bool) -> None:
        note = "" if enabled else " (disabled in this state)"
        print(f"intent: {intent}{note}", flush=True)


def main() -> None:
    app = PerchApp(MockProvider())
    sys.exit(app.run(None))
