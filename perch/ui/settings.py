"""Settings: the paths the user can choose; everything else is derived.

Swap_dir is required. ComfyUI launcher/CLI are editable when they are not
at the conventional locations; the venv is derived from the CLI (or auto-
discovered) when the app cannot find it. Saving writes those keys to the
TOML config through the app, which owns I/O; this class only holds the
form and reports the result.
"""

from __future__ import annotations

from dataclasses import dataclass

from gi.repository import Gdk, Gtk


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
    def __init__(self, anchor: Gtk.Widget, on_save) -> None:
        self._on_save = on_save
        self._snapshot = SettingsSnapshot()
        # anchored to the gear button: the compositor places the card
        # next to the panel, where a free-floating window landed
        # anywhere the WM felt like. GTK4 anchors a popover by making
        # it a child of the anchor widget (set_relative_to is GTK3)
        self._popover = Gtk.Popover()
        self._popover.set_parent(anchor)
        self._popover.set_autohide(True)
        self._popover.add_css_class("settings-card")
        # no arrow: the theme paints it in the opaque popover color,
        # which would read as a second surface against the translucent
        # card (.settings-card in style.css)
        self._popover.set_has_arrow(False)
        self._build(self._popover)
        self.refresh(self._snapshot)

    def _build(self, popover: Gtk.Popover) -> None:
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        content.add_css_class("settings-popover")
        popover.set_child(content)

        # header row: title left, the panel's own round X chip right —
        # the card's way out (while the popover's grab is up, the panel's
        # X swallows the click, so the card needs its own close)
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        title = Gtk.Label(label="Settings")
        title.add_css_class("settings-title")
        title.set_xalign(0)
        title.set_hexpand(True)
        header.append(title)
        close = Gtk.Button()
        close.add_css_class("panel-close")
        close.add_css_class("flat")
        close.set_has_frame(False)
        close.set_icon_name("perch-close-symbolic")
        close.set_tooltip_text("Close")
        close.set_valign(Gtk.Align.CENTER)
        close.connect("clicked", lambda *_: self.popdown())
        header.append(close)
        content.append(header)

        swap_dir = self._entry()
        self._swap_dir = swap_dir
        content.append(self._section(
            "llama-swap",
            [
                ("swap_dir (required)", swap_dir,
                 "Holds llama-swap and its config.yaml."),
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
                 "Auto-discovered when blank."),
                ("comfy_cli", comfy_cli,
                 "Auto-discovered when blank; the venv derives from it."),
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
        cancel.add_css_class("settings-btn")
        cancel.connect("clicked", lambda _button: self.popdown())
        save = Gtk.Button(label="Save")
        save.add_css_class("settings-btn")
        save.add_css_class("suggested-action")
        save.connect("clicked", self._save_clicked)
        actions.append(cancel)
        actions.append(save)
        content.append(actions)

    def popup(self) -> None:
        self._popover.popup()

    def popdown(self) -> None:
        self._popover.popdown()

    @property
    def popover(self) -> Gtk.Popover:
        return self._popover

    def place_beside(self, window_width: int, side: Gtk.PositionType) -> None:
        """Aim the popover at the panel window's near/far edge — expressed
        in the anchor button's own coordinates — so the card opens BESIDE
        the panel, never on top of it. The gear sits 72px in from the
        window's right edge (app.py: margin_end 48 + a 24px button)."""
        button_left_in_window = window_width - 72
        edge_x = 72 if side is Gtk.PositionType.RIGHT else -button_left_in_window
        # boxed kwargs are ignored by PyGObject — set the fields directly
        rect = Gdk.Rectangle()
        rect.x = edge_x
        rect.y = 0
        rect.width = 1
        rect.height = 28
        self._popover.set_pointing_to(rect)
        self._popover.set_position(side)

    def _entry(self, *, editable: bool = True) -> Gtk.Entry:
        entry = Gtk.Entry()
        entry.set_hexpand(True)
        entry.set_width_chars(32)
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
                detail.set_max_width_chars(40)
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