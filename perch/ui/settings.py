"""Settings: the paths the user can choose; everything else is derived.

Swap_dir is required. ComfyUI launcher/CLI are editable when they are not
at the conventional locations; the venv is derived from the CLI (or auto-
discovered) when the app cannot find it. Saving writes those keys to the
TOML config through the app, which owns I/O; this class only holds the
form and reports the result.
"""

from __future__ import annotations

from dataclasses import dataclass

from gi.repository import Gtk


@dataclass(frozen=True)
class SettingsSnapshot:
    swap_dir: str = ""
    swap_binary: str = ""
    swap_config: str = ""
    swap_log: str = ""
    comfy_launcher: str = ""
    comfy_cli: str = ""
    comfy_venv: str = ""
    errors: tuple[str, ...] = ()


class SettingsPopover:
    def __init__(self, on_save) -> None:
        self._on_save = on_save
        self._snapshot = SettingsSnapshot()
        self._window = Gtk.Window()
        self._window.set_decorated(False)
        self._window.set_resizable(False)
        self._window.set_default_size(380, -1)
        self._window.connect("close-request", lambda _w: self._window.hide() or False)
        self._build(self._window)
        self.refresh(self._snapshot)

    def _build(self, window: Gtk.Window) -> None:
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        content.add_css_class("settings-popover")
        content.set_margin_top(12)
        content.set_margin_bottom(12)
        content.set_margin_start(14)
        content.set_margin_end(14)
        window.set_child(content)

        title = Gtk.Label(label="Settings")
        title.add_css_class("settings-title")
        title.set_xalign(0)
        content.append(title)

        hint = Gtk.Label(
            label="Only swap_dir, comfy_launcher and comfy_cli are editable; "
            "the app derives the rest."
        )
        hint.add_css_class("detail")
        hint.set_xalign(0)
        hint.set_wrap(True)
        hint.set_wrap_mode(Gtk.WrapMode.WORD)
        content.append(hint)

        swap_dir = self._entry()
        self._swap_dir = swap_dir
        content.append(self._section(
            "llama-swap",
            [
                ("swap_dir (required)", swap_dir,
                 "The directory holding llama-swap and config.yaml."),
            ],
        ))

        comfy_launcher = self._entry()
        comfy_cli = self._entry()
        self._comfy_launcher = comfy_launcher
        self._comfy_cli = comfy_cli
        content.append(self._section(
            "ComfyUI",
            [
                ("comfy_launcher", comfy_launcher,
                 "Auto-discovered when blank; set only if it is not in "
                 "~/.local/bin or PATH."),
                ("comfy_cli", comfy_cli,
                 "Auto-discovered when blank; the venv is derived from it."),
            ],
        ))

        self._errors = Gtk.Label()
        self._errors.add_css_class("settings-error")
        self._errors.set_xalign(0)
        self._errors.set_justify(Gtk.Justification.LEFT)
        self._errors.set_visible(False)
        content.append(self._errors)

        self._status = Gtk.Label()
        self._status.add_css_class("settings-status")
        self._status.set_xalign(0)
        content.append(self._status)

        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        actions.set_halign(Gtk.Align.END)
        cancel = Gtk.Button(label="Cancel")
        cancel.connect("clicked", lambda _button: self.popdown())
        save = Gtk.Button(label="Save")
        save.add_css_class("suggested-action")
        save.connect("clicked", self._save_clicked)
        actions.append(cancel)
        actions.append(save)
        content.append(actions)

    def popup(self) -> None:
        self._window.present()

    def popdown(self) -> None:
        self._window.hide()

    @property
    def popover(self) -> Gtk.Window:
        return self._window

    def _entry(self, *, editable: bool = True) -> Gtk.Entry:
        entry = Gtk.Entry()
        entry.set_hexpand(True)
        entry.set_width_chars(36)
        entry.set_editable(editable)
        entry.add_css_class("settings-entry")
        return entry

    def _section(
        self, title: str, rows: list[tuple[str, Gtk.Widget, str]]
    ) -> Gtk.Box:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.add_css_class("settings-section")
        heading = Gtk.Label(label=title)
        heading.add_css_class("settings-heading")
        heading.set_xalign(0)
        box.append(heading)
        for label, widget, helper in rows:
            row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            caption = Gtk.Label(label=label)
            caption.add_css_class("settings-label")
            caption.set_xalign(0)
            row.append(caption)
            row.append(widget)
            if helper:
                detail = Gtk.Label(label=helper)
                detail.add_css_class("detail")
                detail.set_xalign(0)
                detail.set_wrap(True)
                detail.set_wrap_mode(Gtk.WrapMode.WORD)
                row.append(detail)
            box.append(row)
        return box

    def refresh(self, snapshot: SettingsSnapshot, status: str = "") -> None:
        self._snapshot = snapshot
        self._swap_dir.set_text(snapshot.swap_dir)
        self._comfy_launcher.set_text(snapshot.comfy_launcher)
        self._comfy_cli.set_text(snapshot.comfy_cli)
        if snapshot.errors:
            self._errors.set_text("\n".join(snapshot.errors))
            self._errors.set_visible(True)
        else:
            self._errors.set_text("")
            self._errors.set_visible(False)
        self._status.set_text(status)

    def _save_clicked(self, _button: Gtk.Button) -> None:
        ok, message = self._on_save(
            self._swap_dir.get_text().strip(),
            self._comfy_launcher.get_text().strip(),
            self._comfy_cli.get_text().strip(),
        )
        self._status.set_text(message)
        if not ok:
            self._status.add_css_class("settings-error")