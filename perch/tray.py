"""The StatusNotifierItem — the tray half of the app.

Hand-rolled on `Gio` (no SNI library exists for this stack). The verified
surface is in `docs/stack-and-deps.md` → Top bar and
`tests/desktop/test-tray-icon-render.py`; the hostile details it records
are load-bearing here: the host drops items without a `Menu` property,
and single left-click is dead there by the host's rule — double-click is
the activation. The `Menu` property points at a minimal hand-rolled
`com.canonical.dbusmenu` server whose items follow the panel's state:
Show perch when hidden, Hide + Bring to front when visible, Quit
always. The Show item carries the host's own click timestamp, the one
activation right a Wayland compositor grants a tray click. Raising a
buried panel goes through the same right: the GNOME host mints an
xdg-activation token per click and pushes it via
`ProvideXdgActivationToken` before dispatching the click itself — the
app redeems it as the window's startup-id, so `present()` raises the
window in place (a bare present() from a D-Bus call gets the "perch
is ready" attention demand instead — verified live). Quitting stops
perch only, never anything perch spawned (setsid children outlive it).

The ring is the same gauge the panel header shows, re-rendered per
snapshot (arc = VRAM used of the card; danger = swap unreachable,
warning = paused or crashed-empty, neutral otherwise; dimmed when the
reading is stale). No timer of its own — it only ever reacts to
snapshots.
"""

from __future__ import annotations

import math

import cairo
from gi.repository import Gio, GLib

from perch import state

BUS_ITEM = "org.kde.StatusNotifierItem-perch"
OBJ_PATH = "/StatusNotifierItem"
MENU_PATH = "/MenuBar"
WATCHER = "org.kde.StatusNotifierWatcher"

_ICON_SIZES = (16, 24, 32, 48, 64)

# Palette from the approved design (neutral = text-primary,
# warning/danger = fill-warning/fill-danger):
_NEUTRAL = (0.96, 0.96, 0.96)
_WARNING = (0.98, 0.70, 0.08)  # #fbb315
_DANGER = (0.78, 0.22, 0.22)  # #c83839
_TRACK_ALPHA = 0.30
_STALE_ALPHA = 0.40

_NODE_XML = """
<node name="StatusNotifierItem">
  <interface name="org.kde.StatusNotifierItem">
    <property name="Category" type="s" access="read"/>
    <property name="Id" type="s" access="read"/>
    <property name="Title" type="s" access="read"/>
    <property name="Status" type="s" access="read"/>
    <property name="IconName" type="s" access="read"/>
    <property name="AttentionIconName" type="s" access="read"/>
    <property name="IconPixmap" type="a(iiay)" access="read"/>
    <property name="AttentionIconPixmap" type="a(iiay)" access="read"/>
    <property name="IconThemePath" type="s" access="read"/>
    <property name="Menu" type="o" access="read"/>
    <property name="WindowId" type="i" access="read"/>
    <property name="ItemIsMenu" type="b" access="read"/>
    <property name="ToolTip" type="(sa(iiay)ss)" access="read"/>
    <method name="Activate">
      <arg type="i" direction="in" name="x"/>
      <arg type="i" direction="in" name="y"/>
    </method>
    <method name="SecondaryActivate">
      <arg type="i" direction="in" name="x"/>
      <arg type="i" direction="in" name="y"/>
    </method>
    <method name="Scroll">
      <arg type="i" direction="in" name="delta"/>
      <arg type="s" direction="in" name="orientation"/>
    </method>
    <method name="ProvideXdgActivationToken">
      <arg type="s" direction="in" name="token"/>
    </method>
    <signal name="NewTitle"/>
    <signal name="NewIcon"/>
    <signal name="NewToolTip"/>
    <signal name="NewStatus">
      <arg type="s" name="status"/>
    </signal>
  </interface>
</node>
"""

# The right-click menu: a minimal hand-rolled `com.canonical.dbusmenu`
# server with a small state-following item set — Show perch when the
# panel is hidden; Hide + Bring to front when it is visible; Quit
# always. AboutToShow answers "refetch" so every open reads the
# current set; the layout needs no update signal. The signatures match
# the installed host's interface XML byte-for-byte — GDBus validates
# calls against the SERVER's registration, so a timestamp declared `x`
# where the host sends `u` rejects the click before any handler runs
# (verified live).
_MENU_XML = """
<node>
  <interface name="com.canonical.dbusmenu">
    <method name="GetLayout">
      <arg type="i" direction="in" name="parentId"/>
      <arg type="i" direction="in" name="recursionDepth"/>
      <arg type="as" direction="in" name="propertyNames"/>
      <arg type="u" direction="out" name="revision"/>
      <arg type="(ia{sv}av)" direction="out" name="layout"/>
    </method>
    <method name="GetGroupProperties">
      <arg type="ai" direction="in" name="ids"/>
      <arg type="as" direction="in" name="propertyNames"/>
      <arg type="a(ia{sv})" direction="out" name="properties"/>
    </method>
    <method name="GetProperty">
      <arg type="i" direction="in" name="id"/>
      <arg type="s" direction="in" name="name"/>
      <arg type="v" direction="out" name="value"/>
    </method>
    <method name="Event">
      <arg type="i" direction="in" name="id"/>
      <arg type="s" direction="in" name="eventId"/>
      <arg type="v" direction="in" name="data"/>
      <arg type="u" direction="in" name="timestamp"/>
    </method>
    <method name="AboutToShow">
      <arg type="i" direction="in" name="id"/>
      <arg type="b" direction="out" name="needUpdate"/>
    </method>
    <property name="Version" type="u" access="read"/>
    <property name="TextDirection" type="s" access="read"/>
    <property name="Status" type="s" access="read"/>
    <property name="IconThemePath" type="s" access="read"/>
    <signal name="LayoutUpdated">
      <arg type="u" name="revision"/>
      <arg type="i" name="parent"/>
    </signal>
  </interface>
</node>
"""

_MENU_SHOW_ID = 1   # panel hidden: open it
_MENU_HIDE_ID = 2   # panel visible: close it to the tray
_MENU_FRONT_ID = 3  # panel visible but buried: raise it
_MENU_QUIT_ID = 4

# the item set follows the panel's visibility — hidden shows Show,
# visible shows Hide + Bring to front; Quit is always last
_MENU_LABELS = {
    _MENU_SHOW_ID: "Show perch",
    _MENU_HIDE_ID: "Hide perch",
    _MENU_FRONT_ID: "Bring to front",
    _MENU_QUIT_ID: "Quit perch",
}


def _menu_item(item_id: int) -> dict:
    """One standard item's property set — the only shape the hosts
    exercise (label, enabled, visible)."""
    return {
        "type": GLib.Variant("s", "standard"),
        "label": GLib.Variant("s", _MENU_LABELS[item_id]),
        "enabled": GLib.Variant("b", True),
        "visible": GLib.Variant("b", True),
    }
_MENU_OBJ_PROPS = {
    "Version": GLib.Variant("u", 3),
    "TextDirection": GLib.Variant("s", "ltr"),
    "Status": GLib.Variant("s", "normal"),
    "IconThemePath": GLib.Variant("s", ""),
}


def ring_pixmap_args(size: int, frac: float, color, dim: bool):
    """One ARGB32 pixmap of the ring at `size` — SNI a(iiay) inner tuple.
    Geometry mirrors the mockup's tray SVG: viewBox 64, r=24, stroke 8."""
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    cr = cairo.Context(surface)
    s = size / 64.0
    cx = cy = 32.0 * s
    r = 24.0 * s
    alpha = _STALE_ALPHA if dim else 1.0

    cr.set_line_width(8.0 * s)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.arc(cx, cy, r, 0.0, 2.0 * math.pi)
    cr.set_source_rgba(*_NEUTRAL, _TRACK_ALPHA * alpha)
    cr.stroke()
    if frac > 0.0:
        cr.arc(cx, cy, r, -math.pi / 2, -math.pi / 2 + frac * 2.0 * math.pi)
        cr.set_source_rgba(*color, alpha)
        cr.stroke()

    # cairo gives premultiplied native-endian ARGB; SNI wants
    # non-premultiplied network-byte-order ARGB32
    stride = surface.get_stride()
    data = surface.get_data()
    out = bytearray()
    for y in range(size):
        row = data[y * stride:(y + 1) * stride]
        for x in range(size):
            b, g, r_, a = row[4 * x:4 * x + 4]
            if a == 0:
                out += b"\x00\x00\x00\x00"
            else:
                rr = min(255, (r_ * 255 + a // 2) // a)
                gg = min(255, (g * 255 + a // 2) // a)
                bb = min(255, (b * 255 + a // 2) // a)
                out += bytes((a, rr, gg, bb))
    return (size, size, out)


class TrayItem:
    """Owns the bus name, serves the SNI interface, renders the ring."""

    def __init__(self, on_activate, on_secondary, on_show, on_hide,
                 on_front, on_quit):
        self._on_activate = on_activate
        self._on_secondary = on_secondary
        self._on_show = on_show
        self._on_hide = on_hide
        self._on_front = on_front
        self._on_quit = on_quit
        self._panel_visible = False
        # compositor activation token pushed by the host right before
        # it dispatches a click; consumed on use
        self._activation_token = None
        self._conn = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self._props = {
            "Category": GLib.Variant("s", "SystemServices"),
            "Id": GLib.Variant("s", "perch"),
            "Title": GLib.Variant("s", "perch"),
            "Status": GLib.Variant("s", "Active"),
            "IconName": GLib.Variant("s", ""),
            "AttentionIconName": GLib.Variant("s", ""),
            "IconPixmap": GLib.Variant("a(iiay)", []),
            "AttentionIconPixmap": GLib.Variant("a(iiay)", []),
            "IconThemePath": GLib.Variant("s", ""),
            "Menu": GLib.Variant("o", MENU_PATH),
            "WindowId": GLib.Variant("i", 0),
            "ItemIsMenu": GLib.Variant("b", False),
            "ToolTip": GLib.Variant("(sa(iiay)ss)", ("", [], "perch", "")),
        }
        self._icon_signature = None
        self._watcher_logged = False
        Gio.bus_own_name_on_connection(
            self._conn, BUS_ITEM, Gio.BusNameOwnerFlags.NONE, None, None
        )
        interface = Gio.DBusNodeInfo.new_for_xml(_NODE_XML).interfaces[0]
        self._reg_id = self._conn.register_object(
            OBJ_PATH, interface, self._handle_call, None, None
        )
        menu_iface = Gio.DBusNodeInfo.new_for_xml(_MENU_XML).interfaces[0]
        self._menu_reg_id = self._conn.register_object(
            MENU_PATH, menu_iface, self._handle_menu_call, None, None
        )
        self._sub_id = self._conn.signal_subscribe(
            None, "org.freedesktop.DBus", "NameOwnerChanged",
            "/org/freedesktop/DBus", None, Gio.DBusSignalFlags.NONE,
            self._on_owner_changed,
        )
        self._register()

    def update(self, snap: state.Snapshot) -> None:
        """Re-render the ring + tooltip for this snapshot; skip identical."""
        swap = snap.swap
        any_loaded = any(m.state is state.ModelLoadState.LOADED for m in swap.models)
        if not swap.reachable:
            color = _DANGER
        elif swap.paused or (swap.last_error and not any_loaded):
            color = _WARNING
        else:
            color = _NEUTRAL
        card = snap.card
        frac = min(card.used_gib / card.total_gib, 1.0) if card.total_gib else 0.0
        # Coarse quantization is load-bearing: GPU readings jitter at
        # well below 0.1 GiB continuously, and every signature change
        # re-emits NewIcon/NewToolTip — the shell reloads the pixmap
        # and its hover state flickers (verified live). 1% of arc and
        # 0.5 GiB steps re-render only on real changes.
        signature = (color, card.stale, round(frac, 2), tooltip_words(snap))
        if signature == self._icon_signature:
            return
        self._icon_signature = signature

        pixmaps = [
            ring_pixmap_args(size, frac, color, card.stale)
            for size in _ICON_SIZES
        ]
        self._props["IconPixmap"] = GLib.Variant("a(iiay)", pixmaps)
        self._props["ToolTip"] = GLib.Variant(
            "(sa(iiay)ss)", ("", [], "perch", tooltip_words(snap))
        )
        self._emit("NewIcon")
        self._emit("NewToolTip")

    def close(self) -> None:
        if self._reg_id:
            self._conn.unregister_object(self._reg_id)
            self._reg_id = 0
        if self._menu_reg_id:
            self._conn.unregister_object(self._menu_reg_id)
            self._menu_reg_id = 0
        if self._sub_id:
            self._conn.signal_unsubscribe(self._sub_id)
            self._sub_id = 0

    def set_panel_visible(self, visible: bool) -> None:
        """The item set follows the panel's visibility (hidden shows
        Show, visible shows Hide + Bring to front) — kept here so
        GetLayout serves the current set; AboutToShow answers
        'refetch', so every menu open reads it fresh."""
        self._panel_visible = visible

    def take_activation_token(self) -> str | None:
        """Consume the host's activation token, if one was pushed."""
        token = self._activation_token
        self._activation_token = None
        return token

    def _current_ids(self) -> list:
        return ([_MENU_SHOW_ID, _MENU_QUIT_ID] if not self._panel_visible
                else [_MENU_HIDE_ID, _MENU_FRONT_ID, _MENU_QUIT_ID])

    # --- D-Bus plumbing ------------------------------------------------

    def _handle_call(self, conn, sender, path, iface, method, params, invocation):
        if iface == "org.freedesktop.DBus.Properties":
            if method == "Get":
                key = params.unpack()[1]
                if key in self._props:
                    invocation.return_value(GLib.Variant("(v)", (self._props[key],)))
                else:
                    invocation.return_dbus_error(
                        "org.freedesktop.DBus.Error.InvalidArgs",
                        f"No such property {key}",
                    )
            else:  # GetAll
                invocation.return_value(GLib.Variant("(a{sv})", (self._props,)))
            return
        if method == "Activate":
            self._on_activate()
            invocation.return_value(None)
        elif method == "SecondaryActivate":
            self._on_secondary()
            invocation.return_value(None)
        elif method == "ProvideXdgActivationToken":
            # GNOME's host mints this on each click (menu items,
            # Activate, SecondaryActivate) and sends it before the
            # click itself — D-Bus ordering guarantees it is stored
            # before the Event/Activate handler runs
            self._activation_token = params.unpack()[0]
            invocation.return_value(None)
        elif method == "Scroll":
            invocation.return_value(None)
        else:
            invocation.return_dbus_error(
                "org.freedesktop.DBus.Error.UnknownMethod", method
            )

    def _handle_menu_call(self, conn, sender, path, iface, method,
                          params, invocation):
        if iface == "org.freedesktop.DBus.Properties":
            if method == "Get":
                key = params.unpack()[1]
                if key in _MENU_OBJ_PROPS:
                    invocation.return_value(
                        GLib.Variant("(v)", (_MENU_OBJ_PROPS[key],)))
                else:
                    invocation.return_dbus_error(
                        "org.freedesktop.DBus.Error.InvalidArgs",
                        f"No such property {key}",
                    )
            else:  # GetAll
                invocation.return_value(
                    GLib.Variant("(a{sv})", (_MENU_OBJ_PROPS,)))
            return
        if method == "GetLayout":
            parent = params.unpack()[0]
            if parent != 0:
                # only the root has children; an unknown parent gets
                # itself back with none
                invocation.return_value(GLib.Variant(
                    "(u(ia{sv}av))", (1, (parent, {}, []))))
                return
            items = [
                GLib.Variant("(ia{sv}av)", (mid, _menu_item(mid), []))
                for mid in self._current_ids()
            ]
            invocation.return_value(GLib.Variant(
                "(u(ia{sv}av))", (1, (0, {}, items))))
        elif method == "GetGroupProperties":
            ids = params.unpack()[0]
            rows = [(mid, _menu_item(mid))
                    for mid in _MENU_LABELS if mid in ids]
            invocation.return_value(GLib.Variant("(a(ia{sv}))", (rows,)))
        elif method == "GetProperty":
            item_id, name = params.unpack()
            if item_id in _MENU_LABELS:
                props = _menu_item(item_id)
                if name in props:
                    invocation.return_value(GLib.Variant(
                        "(v)", (props[name],)))
                    return
            invocation.return_dbus_error(
                "org.freedesktop.DBus.Error.InvalidArgs",
                f"No such property {name}",
            )
        elif method == "Event":
            item_id, event_id, _data, timestamp = params.unpack()
            if event_id == "clicked":
                if item_id == _MENU_SHOW_ID:
                    # the host's own click time — the activation right a
                    # bare D-Bus present() does not have on Wayland
                    self._on_show(timestamp)
                elif item_id == _MENU_HIDE_ID:
                    self._on_hide()
                elif item_id == _MENU_FRONT_ID:
                    self._on_front(timestamp)
                elif item_id == _MENU_QUIT_ID:
                    self._on_quit()
            invocation.return_value(None)
        elif method == "AboutToShow":
            # always refetch: the item set follows the panel's
            # visibility, and this is the one refresh point the
            # protocol offers without update signals
            invocation.return_value(GLib.Variant("(b)", (True,)))
        else:
            invocation.return_dbus_error(
                "org.freedesktop.DBus.Error.UnknownMethod", method
            )

    def _register(self) -> None:
        try:
            owner = self._conn.call_sync(
                "org.freedesktop.DBus", "/org/freedesktop/DBus",
                "org.freedesktop.DBus", "GetNameOwner",
                GLib.Variant("(s)", (WATCHER,)), GLib.VariantType("(s)"),
                Gio.DBusCallFlags.NONE, -1, None,
            ).unpack()[0]
        except GLib.Error:
            owner = None
        if owner is None:
            if not self._watcher_logged:
                print("tray: no StatusNotifierWatcher — panel only", flush=True)
                self._watcher_logged = True
            return
        self._conn.call_sync(
            owner, "/StatusNotifierWatcher", WATCHER,
            "RegisterStatusNotifierItem", GLib.Variant("(s)", (BUS_ITEM,)),
            None, Gio.DBusCallFlags.NONE, -1, None,
        )
        self._watcher_logged = False

    def _on_owner_changed(self, conn, sender, path, iface, signal, params):
        name, _old, new = params.unpack()
        if name == WATCHER and new:
            self._register()

    def _emit(self, name: str) -> None:
        self._conn.emit_signal(
            None, OBJ_PATH, "org.kde.StatusNotifierItem", name, None
        )


def tooltip_words(snap: state.Snapshot) -> str:
    """One honest line for the host's tooltip."""
    swap = snap.swap
    card = snap.card
    if not swap.reachable:
        return "swap unreachable"
    words = []
    if swap.paused:
        words.append("paused")
    if swap.last_error and not any(
        m.state is state.ModelLoadState.LOADED for m in swap.models
    ):
        words.append(swap.last_error)
    if snap.comfy.job_id is not None:
        words.append("render running")
    if snap.comfy.pending is state.Pending.STARTING:
        words.append("ComfyUI starting")
    reading = f"{round(card.used_gib * 2) / 2:.1f} of {card.total_gib:.0f} GiB"
    if card.stale:
        reading += " (stale reading)"
    return " — ".join(words + [reading])
