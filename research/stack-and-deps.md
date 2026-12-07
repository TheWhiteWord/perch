# Stack and integration — decision + cost (phase 1, §C)

**Recommendation, not survey.** Every claim below was executed on this machine
(2026-12-07, GNOME 46 / X11 session) unless explicitly marked *pending*.
Transcript notes are inline; the render vehicle is `tests/desktop/test-tray-icon-render.py`.

## Recommendation

| Layer | Choice | Cost on this box |
|---|---|---|
| Language/runtime | **System Python 3.12.3** (`/usr/bin/python3`) | none — installed |
| UI toolkit | **GTK 4.14 + libadwaita 1.5** via PyGObject 3.48.2 | none — installed (typelibs verified importable) |
| Tray icon | **StatusNotifierItem (SNI) over session DBus**, hand-rolled with `Gio` (~100 lines, no SNI library exists for this stack) | none — `Gio` ships with PyGObject |
| GNOME tray host | **`gnome-shell-extension-appindicator` 58** (apt) | one apt package — **already installed and enabled** during this task |
| COSMIC tray host | built into `cosmic-applet-status-area` | none — source-verified, *render pending* |
| Distribution | `.desktop` launcher + XDG autostart entry | none — spec-standard, `~/.config/autostart` |

Total new software for perch's stack: **zero packages remaining** (the one apt
install is done). Alternative stacks were rejected with reasons in *Exclusions*.

Polish: libadwaita is the native GNOME/COSMIC look (rounded widgets, dark style,
animations) — this is the "some level of polish" requirement at zero install cost.
GTK4 is Wayland-native; the same binary runs on X11 and Wayland.

**Runtime constraint:** PyGObject lives in system dist-packages; the project's uv
venv does not see `gi`. Either run perch with `/usr/bin/python3` (perch needs no
pip packages — stdlib HTTP client suffices) or create the venv with
`--system-site-packages`. Decided at implementation time; no cost either way.

## Top bar — verified

### GNOME 46 / X11 (verified live, user-confirmed rendering)

1. No tray host existed on GNOME (verified: no `StatusNotifierWatcher` on the
   bus, no extensions). Installed `gnome-shell-extension-appindicator` 58 via
   apt (authorized by user), enabled via
   `gsettings set org.gnome.shell enabled-extensions "['ubuntu-appindicators@ubuntu.com']"`.
2. The shell scans extension dirs **only at startup** — a shell restart was
   required after install (Alt+F2 → r; X11 only, windows survive). One-time cost
   per machine.
3. Test item registered (`RegisterStatusNotifierItem` →
   `RegisteredStatusNotifierItems ['org.kde.StatusNotifierItem-perch-test']`),
   icon rendered in the top bar (user-confirmed), tooltip, and **double-click
   → `Activate` → Adw window opened** (user-confirmed; `ACTIVATE_RECEIVED` in the
   transcript).
4. **Trap found (cost if unknown):** the extension proxies properties `Id` and
   `Menu` unconditionally (`AppIndicator.NEEDED_PROPERTIES`). Missing `Menu` →
   journal error `No such property "Menu"` → **item silently dropped within
   seconds of registering**. Our first run rendered nothing for exactly this
   reason. Any perch tray adapter must expose `Menu`.
5. **Click semantics on this extension (source-verified, v58
   `indicatorStatusIcon.js`, confirmed live where noted):**

| Input | Behaviour |
|---|---|
| single left-click, no menu attached | **nothing** (dead click) — confirmed live |
| single left-click, D-Bus menu attached | menu opens after the double-click timeout |
| double left-click | `Activate` (confirmed live: window opened) |
| middle-click | `SecondaryActivate` (source; not exercised) |
| right-click | toggles the D-Bus menu |

**Implication for the UI spec:** on GNOME, *single-click-to-panel is not
directly reachable*. Options: (a) ship a minimal `com.canonical.dbusmenu`
server (single click → small menu, e.g. "Open perch" → window), or (b) accept
double-click activation with no menu. Menu path = classic tray UX, ~150 extra
lines. Decision belongs to the UI spec phase; the adapter's property surface
already supports it (`Menu` is exposed either way).

### GNOME Wayland

Same extension, same code path — the extension runs inside gnome-shell and is
display-server agnostic; nothing in perch changes (GTK4 native, SNI is pure
DBus). *Render check pending* — re-run the test script in a GNOME Wayland
session once.

### COSMIC Wayland (the "standard Pop!_OS setting")

- `cosmic-applet-status-area` implements `org.kde.StatusNotifierWatcher`,
  `StatusNotifierItem` and `com.canonical.dbusmenu` (strings-verified in the
  installed binary) — COSMIC's top bar hosts SNI icons **natively, no
  extension needed**.
- Click semantics and actual rendering: **pending** — one run of
  `tests/desktop/test-tray-icon-render.py` inside a COSMIC session settles it
  (strings suggest activate-without-menu is supported: "Error activating
  status notifier item without menu proxy: clicked" implies a click→activate
  path exists).
- If COSMIC single-click activates directly (likely), perch gets a *better*
  interaction on COSMIC than on GNOME with the same adapter.

## Language/runtime — what is installed (import-verified)

| Component | State |
|---|---|
| Python 3.12.3 (system) | present |
| PyGObject 3.48.2 (`gi`) | present, sees Gtk 4.14 / Adw 1.5 / Gio |
| libadwaita 1.5.0 | present |
| Node 22 | present (rejected for perch — see Exclusions) |
| Rust toolchain | absent (Tauri rejected on cost) |
| PySide6 / PyQt | absent (Qt rejected on cost) |
| `libayatana-appindicator3` | C lib present but **no GIR typelib and no apt candidate** → Python binding route unavailable |
| `gir1.2-ayatanaappindicator3` | not in the Pop!_OS 24.04 repo |

Correction to `research/README.md` (2026-12-06 row): system Python *does* have
GTK bindings; the earlier import check must have run inside a venv.

## Distribution

- **Launcher:** `~/.local/share/applications/perch.desktop` — appears in
  GNOME's and COSMIC's app grids. Minimum for "easily activate it".
- **Session autostart:** the same `.desktop` copied into
  `~/.config/autostart/` (XDG autostart; honored by gnome-session and
  cosmic-session — *COSMIC honoring is pending one check*).
  **Deviation from `docs/design-intent.md` ("never require being started at
  boot") — user decision 2026-12-07:** perch starts with the session; the
  servers do not. Autostart starts only the observer.
- **Never at boot, ever:** llama-swap, ComfyUI, audio — nothing is spawned,
  resumed, or supervised by perch's startup. perch's boot path opens two
  sockets at most (poll swap `/running`, poll ComfyUI `:8188`) and renders
  whatever it finds, including "down". All lifecycle actions stay
  button-initiated (mechanisms already live-verified in T1/T2).
- No systemd user unit (nothing to supervise — buttons only).

## State — stateless confirmed

- Read on open, poll while open. Polling cost is negligible and measured
  (T1/T2): swap `/running` + `/v1/models`, ComfyUI `/system_stats` (1.4 ms,
  1103 B) + `/queue` (0.3 ms) — a 1 s cycle is noise.
- No cache, no shadow truth (directive §1 holds): every render is a fresh
  snapshot; "stale/disconnected" is an explicit rendered state, never silence.
- The tray icon's status (normal/attention) is also read-live — while perch's
  process exists it polls and draws the latest snapshot; closing the panel
  window changes nothing about the machine, and perch never becomes the only
  way to do anything (design-intent holds).
- Open design point for the UI spec (not a blocker): poll cadence while the
  panel is closed vs open, and whether the tray icon uses swap's
  `modelStatus`/`activity` SSE instead of its own polling (SSE semantics
  verified in T1).

## Failure behaviour — what the panel shows

All from live T1/T2 transcripts; the mapping is perch's to render:

| Situation | Evidence (T1/T2) | Panel state |
|---|---|---|
| swap down | connection refused; every swap error carries `{"src":"llama-swap"}` envelope when it *is* up | swap section: explicit **unreachable** banner; swap actions disabled; ComfyUI section unaffected |
| ComfyUI down | `:8188` closed; quiet-port stop verified (`port_not_listening`) | ComfyUI row: **stopped** — this is a normal state, not an error; Start button enabled |
| swap up, model `cmd` crashed | `/running` and `/v1/models` show **nothing**; failure visible only in `/api/metrics/activity` (`error_msg`), `/logs` (WARN), and a 500 `{src:llama-swap}` to the triggering request | the trap: "empty" must not render as "all good". Panel needs a last-error surface (poll `activity` or subscribe `logData` SSE — both verified in T1) |
| Service slow/hanging | directives: fail-open, never block | per-section timeout, partial render, no freeze; `idle/empty` never confused with `unreachable/error` |

The two sections are independent (no welding): swap down never blanks the
ComfyUI row and vice versa.

## Exclusions (load-bearing)

| Excluded | Why |
|---|---|
| Electron (Node 22 present) | ~200 MB browser runtime for a panel that polls two local sockets; tray would still need the same SNI host |
| Tauri | requires installing a full Rust toolchain (absent); WebKit is present but the toolchain cost dominates |
| Qt (PySide/PyQt) | zero bindings installed; larger install than PyGObject, non-native look on GNOME/COSMIC |
| GNOME-shell extension as the app | dies on COSMIC — contradicts the dual-desktop requirement; also would weld UI to one shell's JS API |
| `pystray` | legacy GtkStatusIcon/XEMBED: X11-only and no host renders it on either desktop |
| Ayatana AppIndicator Python binding | no typelib in the distro; hand-rolled Gio adapter is smaller and dependency-free |
| systemd unit / boot-start of any server | user decision: perch observes, never starts; also directive: no supervision |
| Retry/eviction/TTL logic in perch | directives §1 — every panel action maps 1:1 to a public upstream endpoint |

## Open items (all cheap, none block the recommendation)

1. **COSMIC render + click matrix** — run `python3 tests/desktop/test-tray-icon-render.py`
   in a COSMIC session; confirm icon renders and which click activates.
2. **GNOME Wayland render** — same script, optional, same-extension confidence already high.
3. **cosmic-session honors XDG autostart** — check once inside COSMIC
   (gnome-session side is standard spec).
4. Middle-click (`SecondaryActivate`) on GNOME — source-verified only; falls out
   of item 1/2 runs if exercised.
5. `com.canonical.dbusmenu` minimal server (only if the UI spec chooses the
   single-click menu pattern on GNOME).

## Transcript notes (key commands, GNOME X11, 2026-12-07)

- `apt policy gnome-shell-extension-appindicator` → candidate `58-1ubuntu24.04.1`
- `pkexec apt-get install -y gnome-shell-extension-appindicator` → installed
- `gsettings set org.gnome.shell enabled-extensions "['ubuntu-appindicators@ubuntu.com']"`
- `gdbus call … /StatusNotifierWatcher … RegisteredStatusNotifierItems` →
  `['org.kde.StatusNotifierItem-perch-test']` (stable after `Menu` fix)
- journal (pre-fix): `While initalizing proxy … Gio.DBusError: … No such
  property "Menu"` → item dropped; post-fix: clean registration, no errors
- test log: `REGISTERED with org.kde.StatusNotifierWatcher (:1.38)` …
  `ACTIVATE_RECEIVED` (twice) — user confirmed window opened on double-click
