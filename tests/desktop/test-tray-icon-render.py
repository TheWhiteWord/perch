#!/usr/bin/env python3
"""Manual visual test: StatusNotifierItem tray icon + libadwaita window.

Verifies the perch tray path on the live desktop session:
  1. registers a StatusNotifierItem (org.kde.StatusNotifierItem) on the session bus
  2. the desktop's tray host renders the icon in the top bar
  3. the host's activate interaction calls Activate -> opens an Adw window

Run inside the session to test:  python3 tests/test-tray-icon-render.py [seconds]

Verified on GNOME 46 X11 + appindicators v58 (2026-12-07):
  - icon renders; tooltip shows Title
  - single left-click does NOTHING while Menu = /NO_DBUSMENU (host-verified
    behaviour, not a bug in this script); double left-click -> ACTIVATE_RECEIVED
  - middle-click -> SECONDARY_ACTIVATE (source-verified, not exercised)
  - the Menu property MUST exist or the extension drops the item silently

Not yet run in: COSMIC (Wayland) session — re-run there
before finalizing the tray interaction spec. GNOME Wayland is settled
(2026-12-07, live session: host accepts and renders the perch item;
the SNI path is display-server agnostic).

No SNI host present (watcher missing) -> prints WATCHER_MISSING and keeps retrying.
"""

import signal
import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

BUS_ITEM = "org.kde.StatusNotifierItem-perch-test"
OBJ_PATH = "/StatusNotifierItem"
WATCHER = "org.kde.StatusNotifierWatcher"

# Properties the tray hosts query on the item (SNI spec names).
PROPS = {
    "Category": GLib.Variant("s", "SystemServices"),
    "Id": GLib.Variant("s", "perch-render-test"),
    "Title": GLib.Variant("s", "perch render test"),
    "Status": GLib.Variant("s", "Active"),
    "IconName": GLib.Variant("s", "utilities-system-monitor-symbolic"),
    "AttentionIconName": GLib.Variant("s", "dialog-warning-symbolic"),
    "IconPixmap": GLib.Variant("a(iiay)", []),
    "AttentionIconPixmap": GLib.Variant("a(iiay)", []),
    "IconThemePath": GLib.Variant("s", ""),
    "WindowId": GLib.Variant("i", 0),
    "ItemIsMenu": GLib.Variant("b", False),
    # AppIndicator v58 proxies "Menu" unconditionally; the sentinel /NO_DBUSMENU
    # means "no menu" (menuPath getter returns null) — otherwise every single
    # left-click is swallowed by a failed dbusmenu attach.
    "Menu": GLib.Variant("o", "/NO_DBUSMENU"),
    "ToolTip": GLib.Variant(
        "(sa(iiay)ss)", ("utilities-system-monitor-symbolic", [], "perch", "render test")
    ),
}

node_xml = f"""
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
    <signal name="NewTitle"/>
    <signal name="NewIcon"/>
    <signal name="NewStatus">
      <arg type="s" name="status"/>
    </signal>
  </interface>
</node>
"""


class TrayTest(Adw.Application):
    def __init__(self, runtime_s: int):
        super().__init__(application_id="org.perch.RenderTest")
        self.activated = False
        self.conn = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.reg_id = None
        self.owner_id = None
        self.win = None
        self.runtime_s = runtime_s

    def do_activate(self):
        self.hold()
        self.owner_id = Gio.bus_own_name_on_connection(
            self.conn, BUS_ITEM, Gio.BusNameOwnerFlags.NONE, None, None
        )
        self.reg_id = self.conn.register_object(
            OBJ_PATH, Gio.DBusNodeInfo.new_for_xml(node_xml).interfaces[0],
            self.handle_call, None, None,
        )
        self.conn.signal_subscribe(
            None, "org.freedesktop.DBus", "NameOwnerChanged", "/org/freedesktop/DBus",
            None, Gio.DBusSignalFlags.NONE, self.on_owner_changed,
        )
        self.register_with_watcher()
        GLib.timeout_add_seconds(self.runtime_s, self.quit_app)
        print(f"READY item={BUS_ITEM} path={OBJ_PATH}", flush=True)

    def quit_app(self, *_):
        print("TIMEOUT" if not self.activated else "DONE_AFTER_ACTIVATE", flush=True)
        self.release()
        return GLib.SOURCE_REMOVE

    def watcher_owner(self) -> str | None:
        try:
            return self.conn.call_sync(
                "org.freedesktop.DBus", "/org/freedesktop/DBus",
                "org.freedesktop.DBus", "GetNameOwner",
                GLib.Variant("(s)", (WATCHER,)), GLib.VariantType("(s)"),
                Gio.DBusCallFlags.NONE, -1, None,
            ).unpack()[0]
        except GLib.Error:
            return None

    def register_with_watcher(self):
        owner = self.watcher_owner()
        if owner is None:
            print("WATCHER_MISSING", flush=True)
            return
        self.conn.call_sync(
            owner, "/StatusNotifierWatcher", WATCHER,
            "RegisterStatusNotifierItem", GLib.Variant("(s)", (BUS_ITEM,)),
            None, Gio.DBusCallFlags.NONE, -1, None,
        )
        print(f"REGISTERED with {WATCHER} ({owner})", flush=True)

    def on_owner_changed(self, conn, sender, path, iface, signal, params):
        name, old, new = params.unpack()
        if name == WATCHER and new:
            print("WATCHER_APPEARED", flush=True)
            self.register_with_watcher()

    def handle_call(self, conn, sender, path, iface, method, params, invocation):
        if iface == "org.freedesktop.DBus.Properties":
            if method == "Get":
                key = params.unpack()[1]
                if key in PROPS:
                    invocation.return_value(GLib.Variant("(v)", (PROPS[key],)))
                else:
                    invocation.return_dbus_error(
                        "org.freedesktop.DBus.Error.InvalidArgs",
                        f"No such property {key}",
                    )
            else:  # GetAll
                invocation.return_value(GLib.Variant("(a{sv})", (PROPS,)))
            return
        if method == "Activate":
            print("ACTIVATE_RECEIVED", flush=True)
            self.activated = True
            self.show_window()
            invocation.return_value(None)
        elif method in ("SecondaryActivate", "Scroll"):
            print(f"{method.upper()}_RECEIVED", flush=True)
            invocation.return_value(None)
        else:
            invocation.return_dbus_error(
                "org.freedesktop.DBus.Error.UnknownMethod", method
            )

    def show_window(self):
        if self.win is None:
            self.win = Adw.ApplicationWindow(application=self)
            self.win.set_default_size(360, 200)
            self.win.set_title("perch render test")
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12,
                          valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER)
            box.append(Gtk.Label(label="StatusNotifierItem Activate -> this window."))
            box.append(Gtk.Label(
                label="If you can read this, click-to-panel wiring works.",
                css_classes=["dim-label"]))
            self.win.set_content(box)
        self.win.present()


def main():
    runtime = int(sys.argv[1]) if len(sys.argv) > 1 else 120
    app = TrayTest(runtime)
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    app.run(None)


if __name__ == "__main__":
    main()
