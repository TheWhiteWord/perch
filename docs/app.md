# perch — the app

A compact top-bar panel for local AI inference: what is running on the GPU
right now, what it is using, and the buttons to change it. It observes and
acts through the upstream services' own APIs (llama-swap `:8080`,
ComfyUI `:8188`); it owns no state and no lifecycle.

Design: the implemented panel itself, described below (the design-time
specs and research artifacts were retired once the implementation
landed; the live-verified API references are `docs/llama-swap-api.md`
and `docs/comfyui-api.md`). Engineering rules: `docs/directives.md`.

## Run

From the repo root, system Python only (no venv — PyGObject lives in
dist-packages):

```
env -u LD_LIBRARY_PATH /usr/bin/python3 -m perch
```

`env -u LD_LIBRARY_PATH` matters only in agent-sandboxed shells, which bundle
a `libstdc++` that breaks typelib loading; the user's session is unaffected.

Install — user-level, one command from the repo root:

```
make install
```

It copies the `perch` package to `~/.local/lib/perch` (the installed
copy is a snapshot — run `make install` again after a git pull to
update it), writes a `perch` command wrapper to `~/.local/bin`
(`PYTHONPATH`-based — no pip, no venv, no PEP 668 friction; the app
runs on the system Python with the system PyGObject), deploys the
launcher to `~/.local/share/applications` (`Categories=Utility`, one
main category — the validator rejects two), the session observer to
`~/.config/autostart` (started `--hidden`: at login only the tray
ring appears, and it never starts any server — nothing perch runs at
startup does), and the grid icon into
`~/.local/share/icons/hicolor/scalable/apps/` (the shell resolves grid
icons from the icon theme, not from the app's runtime search path; the
installed file is a placeholder for the commissioned full-color icon,
which replaces it by swapping the file and the
`Icon=` key). `make uninstall` removes every file.

The desktop entries run the `perch` command — the working directory is
irrelevant, which matters because the session's autostart launcher
does not honor the desktop spec's `Path=` key (the app-grid launcher
does; a repo-path Exec worked from the grid but died instantly at
login with `No module named perch`, verified live).

Prerequisites — Python ≥ 3.12 with GTK/libadwaita bindings, and a
StatusNotifier host for the tray (Debian/Ubuntu line):

```
sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-4.0 gir1.2-adw-1.0 gnome-shell-extension-appindicator
```

(`gnome-shell-extension-appindicator` only on GNOME; other desktops
ship their own SNI host.) Whatever launches it — command, grid, or
session — perch is observer-only at startup: it opens its sockets,
renders what it finds, and every lifecycle action stays
button-initiated.

Configuration — `~/.config/perch/perch.toml` (stdlib TOML, no new
dependency; `make install` writes a commented template if absent, and
`make uninstall` keeps the file — it is user data). Re-read per
action, so edits apply without restarting perch. The config carries
only what genuinely varies between machines, and explicit values
always win over discovery:

- **llama-swap** (`perch/executors/swap.py` → start): a compiled
  binary in an arbitrary directory has no convention to discover —
  `swap_dir` is required; `swap_binary`, `swap_config` and `swap_log`
  default to the conventional names inside it (`./llama-swap`,
  `config.yaml`, `llama-swap.log`; relative values resolve against
  `swap_dir`). The stop path needs no config at all — it resolves the
  `:8080` listener's pid and verifies the cmdline.
- **ComfyUI** (`perch/executors/comfy.py`): auto-discovered where
  conventions exist — the launcher as `~/.local/bin/comfyui` then
  `PATH`, comfy-cli the same way, and its venv derived from the CLI's
  own location. Set `comfy_launcher`, `comfy_cli` or `comfy_venv` only
  for non-conventional locations.
- The service ports (8080/8188) are the services' own defaults and
  are not configurable.

A missing path fails at the moment the intent that needs it runs: a
clear stdout line names the exact key to set, a comfy stop refusal
(`comfy_cli_not_found`) renders in the section's amber line, and a
swap start resolves to the honest reachable state — never a silent
no-op.

## Settings

The gear button at the card's top-right, next to the floating X (icon
`perch-settings-symbolic`, generated with the rest of the set from the
Tabler `settings` glyph), opens a compact settings popover **beside**
the panel, never on top of it: on each open the side is picked from the
room left on the panel's own monitor (X11: the window's position measured
against the monitor geometry; Wayland: the compositor owns the panel's
position, so the card goes left, the panel's home side). The card has
its own round X as well as Cancel/Save, and renders in the panel's own
card language (translucent rounded surface, same tokens as `.panel`).

It edits the three user-set keys — `swap_dir` (required),
`comfy_launcher`, `comfy_cli`; everything else stays derived or
discovered. Save writes the keys to `~/.config/perch/perch.toml`
through the app, which owns I/O; the config is re-read per action, so a
save applies without restarting perch. Validation failures (e.g. an
empty `swap_dir`) render inline in the card.

The panel is a popover-shaped shell: an undecorated window whose background
is transparent, with the panel drawn as a rounded translucent card
(background at 85% — the desktop shows through slightly). The app name is
not shown; a floating close X sits top-right inside the card. The window's
height follows the panel's content — banners and expanders grow it, and
`app.py` sizes it back down when content needs less, in step with the
expander animations (GTK4 windows keep the size the WM confirmed: growing
is automatic, shrinking is not). **Wayland (the supported default)**:
a client cannot position a regular toplevel, so the compositor places
the window — and resizes are size-latched: the new size applies exactly
with the new frame, so expander toggles resize the window without
distortion (verified live, GNOME 46 Wayland). **X11**: the shell claims
its own spot — it opens under the top bar at the
right edge of the primary monitor, next to the tray icon that summons it.
The position is claimed before the first map — a realize hook moves the
X window and marks it `USPosition` in `WM_NORMAL_HINTS`, which tells the
WM the client positioned the window, so mutter skips its own cascade
placement and the panel first appears in place. A ~100 ms retry loop
re-issues the move for ~1.5 s after every present as the safety net
(the WM can reposition despite the claim, and the width settles only
after the first layout; GNOME's WM also ignores the spec positioning
message). X11 window resizes show one or two distorted frames — the
compositor stretches the previous frame until the new one is painted;
inherent to X11 resizing, not app logic (three resize strategies
measured identically). **Dragging** (both display servers): grab any
non-button part of the card and move it — a `Gtk.GestureDrag` on the
panel starts the WM's own interactive move (`Gdk.Toplevel.begin_move`,
so the drag itself is native and smooth), and it cancels the
positioning retries so the window is not yanked back mid-drag. The
position is per-open only: nothing persists it — on X11 every reopen
claims the default top-right again, on Wayland the compositor places
it again.
Closing
the panel hides it — the app keeps running from the tray; the tray's
right-click menu quits it (perch only — services keep running).

## Tray

The top bar hosts a `StatusNotifierItem` (`perch/tray.py`, hand-rolled on
`Gio`): the ring gauge as the icon — arc = VRAM used of the card; color:
red = swap unreachable, amber = paused or crashed-empty, neutral
otherwise; dimmed when the reading is stale. The tooltip carries one
honest line (state words + the reading). Re-rendered on snapshot updates
only, and coarsely quantized: the arc at 1% steps, the reading at 0.5 GiB
steps — GPU readings jitter below that continuously, and every change
re-emits `NewIcon`/`NewToolTip`, which the host answers by reloading the
pixmap (visible as hover/tooltip flicker). Identical signatures are
skipped, and it runs no timer of its own.

- **Double-click → `Activate` → opens the panel** (GNOME's host
  leaves single left-click dead). Middle-click (`SecondaryActivate`)
  does the same. When the panel is already open but covered, the
  same handler raises it in place via the activation token (below) —
  no remap, no position loss.
- **Right-click → the tray menu**: a minimal hand-rolled
  `com.canonical.dbusmenu` server (`tray.py`) whose items follow the
  panel's state — hidden: "Show perch" + "Quit perch"; visible:
  "Hide perch" + "Bring to front" + "Quit perch". Every menu open
  refetches the item set (`AboutToShow` → refetch), and window
  visibility notifies the item set directly, so the labels never
  drift. Show opens the panel with the host's own click timestamp;
  "Bring to front" raises a buried panel in place: the GNOME host
  mints an xdg-activation token per click and pushes it via the
  `ProvideXdgActivationToken` SNI method before dispatching the
  click, and the app redeems it as the window's startup-id so
  `present()` carries a real activation right — the only thing
  Wayland honors for stealing focus (a bare present() gets the
  "perch is ready" attention demand, and remapping resets the
  compositor's placement — both verified live). Without a token
  (X11, other hosts) the fallback is `present_with_time` with the
  click's timestamp, which X11 honors directly. The method
  signatures match the installed host's interface XML byte-for-byte —
  GDBus validates calls against the server's registration, so a
  `timestamp` declared `x` where the host sends `u` rejects the click
  before any handler runs (verified live). Hide just hides the
  window; Quit stops perch only: spawned services (setsid) keep
  running.
- The `Menu` property points at that menu — the host drops items
  without it (`docs/stack-and-deps.md` → Top bar).
- No watcher on the bus → logged once, the panel still works;
  registration retries when the watcher appears.
- Verified on both display servers (GNOME 46, appindicator v58): X11
  (icon render, tooltip, double-click Activate, all verified live) and
  Wayland (live session 2026-12-07: the host accepts and renders the
  perch item — `RegisteredStatusNotifierItems` lists it; the SNI path
  is display-server agnostic, pure D-Bus).
- The app outlives its window (hide-on-close + `hold()`); the quit
  menu and SIGTERM are the stop paths. Quit tears down nothing but
  perch itself — provider threads are daemons, the D-Bus registrations
  die with the connection, and the process exits in ~1 s (unregistering
  the tray objects or stopping providers inside the quit path
  deadlocks GDBus and the SSE reader respectively — verified live;
  quit() and process exit release everything).

The app runs against the live services by default: the provider hub
(`perch/provider_hub.py`) feeds the swap section from llama-swap on
`:8080` and the ComfyUI section from ComfyUI on `:8188`, with the card
gauge taking the freshest of the two readings. The full mock replaces
the hub for UI work — and the demo harness is the convention for
anything watched on screen (`tests/README.md` → Live panel demo):

```
make demo
```

That runs the real panel from the repo beside the installed app: its
own D-Bus id, no tray icon (closing the window ends it), an amber DEMO
pill marking the window, and intents as logged no-ops — state work can
never stop the real services (`PERCH_DEMO_LIVE_INTENTS=1` opts into
real execution). The state is a snapshot JSON, re-read every second —
edit the file, save, the panel follows; a broken save keeps the last
good state and names the field. Without `STATE=` the default state is
generated fresh from the mock's current code on every launch (into
the state dir, `perch/demo-state.json`) — the demo always mirrors the
app as it is now; `make demo STATE=<path>` runs your own file, and a
state captured from the live app
(`PERCH_SNAPSHOT_DUMP=<path> perch`) replays byte-for-byte, so demo
data can be live data. Without a file the mock cycles the six
render-matrix states every 4 s (`normal → preloading → down → paused →
crash → render`); `PERCH_MOCK_STATE=<name>` pins one. Valid values:
`normal`, `preloading`, `down`, `paused`, `crash`, `render`, and the
dev-only cells `comfy-starting` (the pending-action window: "ComfyUI
starting…", only ever shown for a start the panel itself initiated),
`comfy-start-failed` (the failed-start notice's link), `comfy-failed`
and `comfy-batch` (the records list and the mid-render batch moment).

Intents are logged to stdout (`intent: Preload('embedding')`), with
`(disabled in this state)` appended for wrong-state clicks — disabled
controls dim (~35%) and never hide. Both sections' intents execute
live (see Executors). Enabled actions pulse **amber on their button**
from the click until the next snapshot confirms the result (reachable
flipped, paused flipped, the chip left its state, the job gone), or an
honest timeout — slow actions render only after the next sweep (a stop
stays "running" until the reachability poll flips it), so the pulse
outlives the click, never the truth. Pure input feedback: it never
changes what state is displayed.

## Architecture

Three layers, one seam:

```
providers (live adapters) → provider_hub          ui/ (pure presentation)
        │                                                  ▲
        │  state.Snapshot (pushed, main thread)            │ state.Snapshot (read-only)
        ▼                                                  │ intents (emitted, typed)
     app.py — the only place both halves meet ─────────────┘
```

- `perch/state.py` — the view structs: `Snapshot` = `CardReading` +
  `SwapSnapshot` + `ComfySnapshot`. Immutable, stateless: every frame is a
  fresh push; nothing is remembered between frames.
- `perch/intents.py` — the 18 typed user intents (the frozen contract).
  The UI emits; it never executes.
- `perch/provider.py` — the snapshot-source interface (the seam).
  `perch/provider_hub.py` — the live composition: both sections live,
  the card gauge is the freshest of the device-wide readings by read
  time, with the direct nvidia-smi source (`providers/card.py`) as
  primary — it answers with the services down or frozen, so the gauge
  goes stale only when every source is blind; the snapshot is
  painted once both sections have answered, so neither section's
  startup silence renders as its failure state.
  `perch/provider_mock.py` — the mock. Either reaches the panel
  without touching UI code.
- `perch/providers/` — live adapters, one per service.
- `perch/ui/` — GTK/libadwaita views, imports only the three contract
  modules; no I/O, no URLs, no subprocesses.
- `perch/app.py` — `Adw.Application`: wires provider → panel, receives
  intents. Executors plug in here, never in `ui/`.

### Module map

| Module | Concern |
|---|---|
| `state.py` | Snapshot/intent types — the data contract |
| `intents.py` | The 18 typed user intents |
| `config.py` | Machine-specific paths: TOML config + auto-discovery (`~/.config/perch/perch.toml`) |
| `provider.py` | Snapshot-source interface |
| `provider_hub.py` | Live composition: both sections live, freshest-of-two card pick, comfy poll cadence |
| `providers/swap.py` | Live llama-swap adapter: SSE primary, REST backfill, performance poll |
| `providers/comfy.py` | Live ComfyUI adapter: 1 Hz state polling on `:8188` (5 s tray-only) |
| `providers/card.py` | Direct card source: nvidia-smi poll (5 s), the primary gauge reading — device state, not a service's |
| `provider_mock.py` | Mock states for UI work: six-state cycle, `PERCH_MOCK_STATE` pin, and the demo harness's live-reloaded `PERCH_MOCK_FILE` |
| `snapshot_codec.py` | Generic JSON ⇄ `Snapshot` codec — the demo state format and the `PERCH_SNAPSHOT_DUMP` capture, one shape so they cannot drift |
| `renders.py` | The render preview cache (`~/.cache/perch/renders`): verified fetch/store, true image dimensions, drop |
| `app.py` | Application lifecycle, provider→UI wiring, intent dispatch to executors |
| `executors/swap.py` | Swap intents → swap API calls + daemon lifecycle |
| `executors/comfy.py` | ComfyUI intents → spawn / comfy-cli stop / cancel / free |
| `tray.py` | SNI tray item: ring icon, registration, Activate handling; the right-click tray menu (Show / Hide / Bring to front / Quit — items follow panel state, hand-rolled dbusmenu) |
| `ui/panel.py` | Popover composition: header, banners, both sections |
| `ui/card_room.py` | VRAM ring gauge + usage bar (grey; yellow for active work or >85%; stale dim) |
| `ui/lights.py` | Indicator light + busy pulse, queue-depth dots |
| `ui/banners.py` | unreachable / paused / crash banners (with logs link) — single-line, ellipsized at the panel width (a long error never grows the window); full text on hover |
| `ui/section_swap.py` | Swap section: light, power toggle, pause/resume, unload-all, open UI, Models expander (chips + version line) |
| `ui/section_comfy.py` | ComfyUI section: light, queue dots, power toggle, restart, cancel, free, open UI, More expander (render records + version), in-section notices (live-but-broken, failed start) |
| `ui/chips.py` | Model chip grid, per-kind symbolic icons; chips persist across snapshots and update in place (rebuilt only when the model set changes — per-snapshot rebuilds reset hover state) |
| `ui/buttons.py` | Shared flat icon-button helper (sizing, dim-not-disable) + the in-flight ack tracker (action pulse) |
| `icons/` | Hand-drawn symbolic SVGs with no Adwaita equivalent (cpu chip, chat bubble, embed hierarchy), added to the icon-theme search path at startup |
| `ui/style.css` | The few visual bits libadwaita does not provide (lights, pulse, banners, chips, dimming) |

## The contract — what each field feeds

Backend providers parse into exactly these fields and discard everything
else at the boundary (sources: `docs/llama-swap-api.md`,
`docs/comfyui-api.md`).

**`CardReading`** — device-wide VRAM (no per-model numbers exist):
`used_gib`/`total_gib` → ring gauge + usage bar; `read_at` (monotonic) →
freshest pick among the direct nvidia-smi source (`providers/card.py`,
the primary), swap `/api/performance`, and ComfyUI `vram_free` — a
reading's `read_at` reflects its sample's age, so a frozen or failed
source loses the pick against any live one (the direct source's failure
re-emits its last reading flagged stale at its original read time, so
it never beats a live fallback); `stale` → dimmed ring + "card reading
stale" label, and with the direct source it means every source is blind.

**`SwapSnapshot`**: `reachable` → red unreachable banner, power toggle
Start/Stop, section dimming; `paused` → amber "inference stopped" banner
+ Resume button (SSE `pauseChanged` only); `models[].state` → chip
loaded/starting/idle, `models[].kind` → chip icon; `version` → the dim
line in the Models expander;
`last_error` → amber crash line + logs link (shown only when nothing is
loaded — empty is never "all good"); the line's X dismisses it — view
state over the activity log (upstream's record stays untouched): the
section light returns to the real state, the same failure stays hidden
for the panel's life, a failure with different text shows anew;
`pending` → "starting…" for a
panel-initiated daemon start.

**Live swap sources** (`perch/providers/swap.py`, endpoints per
`docs/llama-swap-api.md`): one persistent SSE connection to
`/api/events` is the primary source — its on-connect replay is a full
snapshot, and `pauseChanged` is the only surface that distinguishes
paused from idle. REST (`/running`, `/v1/models`, `/api/version`)
backfills on connect and reconnect and keeps rows live while the
stream is down; the stream is also re-established after 30 s of silence
(llama-swap sends no keepalive), but a dropped stream never renders as
unreachable — the REST sweep is the reachability arbiter.
`/api/performance` feeds the card gauge on its own 5 s poll; a reading
is fresh only while its sample keeps advancing (the nvidia-smi monitor
pauses when no model is loaded but keeps the frozen samples in the
payload — age, not absence, is the stale signal). `last_error` comes
from the activity log: the latest row with a ≥500 status and an error
message, excluding paused refusals (the paused banner owns that state)
and child 404 pass-throughs (a successful preload 404s in the child's
body — the load still happens).

Model kinds: the swap config's per-model `metadata.kind` is the
authoritative signal — every configured model carries one (any
`metadata` keys pass through to `/v1/models` `meta.llamaswap`
verbatim; apply a config change with SIGHUP — hot reload). Models
without one are classified by their metadata: `capabilities` →
TTS/ASR, `vision: true` → VISION, no metadata at all → EMBEDDING,
else CHAT.

**Live comfy sources** (`perch/providers/comfy.py`, endpoints per
`docs/comfyui-api.md`): no subscription exists — three tiny endpoints
are polled every second while the panel is open and every five seconds
while the app is tray-only (the window's visibility is the cadence
signal). `GET /system_stats` is liveness and the card reading in one:
connection refused is the normal stopped state (Start enabled, no
error), while an HTTP answer that is not 200 means something holds
`:8188` that is not a healthy ComfyUI — "running but broken", rendered
as an in-section amber line (never a global banner: one section's
failure never blanks the other). Its `vram_free` is device-wide and
computed per request — the reading is fresh for as long as the server
runs (`torch_vram_free` is never read: the cudaMallocAsync pool is a
red herring on this box). `GET /queue` gives the pending depth (the
dots); `GET /api/jobs` the current job (the cancel target) and the
terminal records — the per-id detail call names the requested checkpoint
and the saved output, and the output's fetch doubles as the preview
cache fill (`renders.py`), which is where the record's true dimensions
come from (the API carries none; a fetch failure retries next poll,
dimensions absent until it lands). The detail call is
cached per job id and best-effort (an evicted id names nothing). The
records survive a stop and drop on their own when a restarted
server's job list comes back empty.

**`ComfySnapshot`**: `running` → light + power toggle; `version` →
the dim line in the More expander; `job_id` → cancel button (visible only
while a job runs) + busy pulse; `job_started_ms` → the live elapsed line;
`queue_depth` → dots; `records` → the render records list — each record's
frozen bar (completed = full green, failed/cancelled = red at the last
observed progress), steps, run duration, saved output file name and true
pixel size, requested checkpoint; the X and the clear button hide rows
(view state) and delete the cached preview; `batch` → the queue box (one
dot per batch entry, the running one ringed, settled dots keep their
colour until the batch drains); `progress` → the job and step bars (a
browser-submitted job's private progress degrades to the elapsed line
alone, never a faked fill); `last_error` → live-but-broken
notice (in-section amber line; also carries the typed stop feedback while
it is settled); `start_log` → the in-section amber failed-start notice
with its "start log" link (visible only while a panel-initiated start's
captured log is the active diagnostic); `pending` → "starting…".

**Intents** (exact names, frozen): `SwapStart()` `SwapStop()`
`Preload(id)` `Unload(id)` `PauseAll()` `Resume()` `UnloadAll()`
`OpenSwapUi()` `ComfyStart()` `ComfyStop()` `ComfyRestart()`
`OpenComfyUi()` `OpenComfyLog()` `OpenRenderOutput(filename, subfolder)`
`DropRenderOutput(filenames)` `CancelJob(id)` `CancelAllJobs()` `Free()`

Two pure-UI toggles (Models / More expansion) emit nothing.

**Settings** — the gear in the panel header (left of the close X) opens
a window. Only `swap_dir`, `comfy_launcher` and `comfy_cli` are
editable; the swap binary/config/log and the ComfyUI venv are derived by
the resolver and not shown. Save writes those keys to
`~/.config/perch/perch.toml` atomically, preserving the rest of the file;
the resolver fills every other path from it. `swap_dir` is required;
empty ComfyUI values are removed so auto-discovery is used.
`swap_dir` is required. Errors name the key and the config path.

## Executors

`perch/executors/` — one function per intent, called by `app.py` on a
worker thread (HTTP and subprocess work never touches the main loop).
Only enabled intents reach them: the UI filters wrong-state clicks
before dispatch.

| Intent | Mechanism |
|---|---|
| `SwapStart()` | detached spawn (`start_new_session`, appended to the directory's conventional `llama-swap.log`) of `llama-swap -config config.yaml` in the configured `swap_dir`; the spawned child is reaped by a daemon thread when it dies (an unreaped setsid child stays a zombie under perch); a pending "starting…" window covers the silence until `GET /health` answers (≤30 s). A `/health` answer at click time skips the spawn — swap came back on its own |
| `SwapStop()` | the `:8080` listener's pid resolved via `ss -ltnp`, cmdline verified `llama-swap` before SIGTERM — no other instance 

| `Preload(id)` | `GET /props?model=<id>` — the child's 404 body is ignored: the load happens anyway (verified live) |
| `Unload(id)` | `POST /api/models/unload/{id}` |
| `UnloadAll()` | `POST /api/models/unload` — kills the persistent `embedding` too; the button label says so |
| `PauseAll()` | `POST /api/models/pause` |
| `Resume()` | `POST /api/models/resume` |
| `OpenSwapUi()` | `xdg-open http://127.0.0.1:8080/ui` |

`perch/executors/comfy.py` — the nine ComfyUI intents plus the log
link, same worker-thread dispatch:

| Intent | Mechanism |
|---|---|
| `ComfyStart()` | detached spawn (`start_new_session`) of the configured ComfyUI launcher (default `~/.local/bin/comfyui`), output appended to `~/.local/state/perch/comfyui.log`; a pending "starting…" window covers the silence until `GET /system_stats` answers (≤30 s, ~9–12 s typical). A 200 at click time skips the spawn — ComfyUI came back on its own. A timeout shows the in-section failed-start notice whose "start log" link opens the captured log — the only why-did-it-fail surface |
| `ComfyStop()` | the comfy-mcp venv comfy-cli (`comfy stop --port 8188`, identity-proofed by the CLI itself); the typed envelope's refusal (`port_not_listening`, `unverified_process`) becomes the section's exact feedback |
| `ComfyRestart()` | stop, then start; a port held by a non-ComfyUI process (`unverified_process`) skips the start — spawning into a held port would only produce a second failed server |
| `OpenComfyUi()` | `xdg-open http://127.0.0.1:8188` |
| `OpenComfyLog()` | `xdg-open` the captured start log |
| `OpenRenderOutput(filename, subfolder)` | the record's output image over `/view` into the preview cache (`renders.py`): stored only after the bytes verify as a complete image (atomic temp-then-rename write), opened as a local file; a cached copy is re-verified on every use — a truncated one is refetched; a fetch that fails outright degrades to opening the `/view` URL |
| `DropRenderOutput(filenames)` | deletes the cached previews — the records list's X (one file) and clear button (every visible record's) |
| `CancelJob(id)` | `POST /api/jobs/{id}/cancel` — `200 {"cancelled": true}`, the job's terminal status becomes `cancelled` (live-verified) |
| `CancelAllJobs()` | the running job plus every pending one, each over the per-id cancel route (live-verified); a job that finishes before its cancel lands stays completed — the race is ComfyUI's to resolve |
| `Free()` | `POST /free {"unload_models": true, "free_memory": true}` — release is async (~1 s measured); the button promises "requested", the provider's next readings show the drop |

Swap results need no executor-side reporting: the next snapshot
reflects them (SSE pushes model and pause changes), and a failed
request lands in the activity log, which the provider polls into
`last_error` within seconds. ComfyUI has no such surface, so its
executor reports its own typed feedback: the stop envelope's refusal
flows through the hub into `last_error` and clears when the running
state next flips. The pending start window, the stop note and the
failed-start log are the panel-own pieces, and they live provider-side,
flowing through the snapshots like everything else.

## Verified behavior

Every render-matrix cell, verified live on the real machine against
both services (swap on `:8080`, ComfyUI on `:8188`):

- **Idle / loaded / preloading** — chips render per model state; a slow
  load shows the amber starting pulse for its whole duration, Unload and
  UnloadAll clear it.
- **Swap down** — stopped from the panel: red unreachable banner, power
  toggle flips to Start, every other swap control dimmed, ComfyUI
  unaffected, tray ring red. Starting back from the panel covers the
  silence with the "starting…" window and returns rows + version.
- **Paused** — amber "inference stopped" banner + Resume; an external
  request answers 503 ("all inference is paused"); tray ring amber;
  Resume clears it.
- **Model crashed** — a real request-time start failure (≥500 activity
  row) renders the amber crash line with the logs link while nothing is
  loaded; it never renders "all good". The line is one ellipsized line
  with the full text on hover.
- **Card reading** — the direct nvidia-smi source keeps the gauge
  fresh with the services down or frozen: an unload or stop reflects
  in the gauge within one 5 s poll, undimmed; the dimmed stale label
  appears only when every source is blind.
- **Render running** — queue dots at depth 2, busy light pulse, swap
  section unaffected; Cancel mid-job ends the current job (terminal
  status `cancelled`), the queued one takes over, and the completed
  render shows in the records list — its file name and true
  dimensions beside the step count and duration.
- **ComfyUI stopped / start window** — refused connection renders plain
  stopped with Start enabled; the panel-initiated start shows "starting…"
  (~9–12 s) then running.
- **Live but broken** — a non-ComfyUI holder on `:8188` answering 500
  renders the in-section amber line; killing the holder returns plain
  stopped.
- **Failed start** — the dev-only mock cell `comfy-start-failed` renders
  the in-section notice with its "start log" link; the link opens the
  captured log.
- **Quit** — the tray's right-click menu ("Quit perch") exits the app
  in ~1 s; a service running at quit time keeps running (verified:
  swap up across the quit). The launcher restarts it from the grid.
- **Service death mid-connection** — swap SIGTERMed externally mid-SSE
  and ComfyUI SIGKILLed externally mid-poll: perch stays responsive,
  renders the honest state (unreachable / plain stopped), and recovers
  via the panel without restarting perch. Spawned children are reaped —
  no zombies under perch.
- **Session scope** — a service started from the panel lives in the
  user session's process scope: a logout takes it down, and it stays
  down (nothing is auto-restarted — the autostart entry is the
  observer only). The panel restarts it at the next login on request
  (user-accepted).

