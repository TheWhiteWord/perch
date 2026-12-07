# Task 3 — Stack and integration (language, top bar, distribution, state, failure)

**Source:** `PHASES/PH-1/phase-1-research.md` → §C
**Related specs:** `specs/directives.md`, `docs/design-intent.md`,
Task 1 (`research/llama-swap-api.md`), Task 2 (`research/comfyui-api.md`)

## Objective

Answer §C with a **recommendation and its cost**, not a survey, every claim live-verified
where this session permits:

1. **Top bar** — what is actually available on this desktop for a tray/top-bar icon,
   verified rendering (extension installed and exercised), not "should work".
2. **Language/runtime** — the one with the fewest new dependencies on this box, named
   against what is installed.
3. **Distribution** — how perch is started, including session autostart (user decision,
   see below), with perch never starting any server.
4. **State** — confirm the panel can be entirely stateless.
5. **Failure behaviour** — what the panel shows for: swap down, ComfyUI down, swap up
   with a crashed model.

**Deliverable:** `research/stack-and-deps.md`.

## Environment survey (read-only, executed before this task)

- [x] Pop!_OS 24.04 LTS; active session GNOME Shell **46.0, X11**; session DBus reachable
      (dbus-broker, `/run/user/1000/bus`).
- [x] Available sessions: `gnome` (X11), `gnome-wayland`, **`cosmic`** (Wayland). The
      "standard Pop!_OS setting" is **COSMIC Wayland**, not GNOME Wayland.
- [x] No GNOME extensions installed (`enabled-extensions` empty, extension dirs absent);
      `gnome-extensions` CLI present; no `StatusNotifierWatcher` on the bus today.
- [x] COSMIC installed and up to date (`cosmic-comp`, `cosmic-applets` 1.0.2).
      `cosmic-applet-status-area` binary implements `org.kde.StatusNotifierWatcher` +
      `StatusNotifierItem` + `com.canonical.dbusmenu` (strings-verified) — COSMIC's top
      bar hosts SNI tray icons natively.
- [x] System Python **3.12.3** with PyGObject 3.48.2: `Gtk` 4.14, `Gtk` 3, `Adw` 1.5
      typelibs all importable. No PySide6/PyQt; no rust toolchain; Node 22 present.
- [x] `libayatana-appindicator3` C library installed but **no GIR typelib** and
      **no apt candidate** for one → Ayatana appindicator binding route is unavailable.
- [x] `gnome-shell-extension-appindicator` **58** is in the Pop!_OS 24.04 apt repo
      (not installed). extensions.gnome.org reachable.
- [x] Project venv (uv, Python >=3.12, no dependencies) does not see `gi` — system
      python or a `--system-site-packages` venv is required for the PyGObject route.

## Scope decisions (contradictions resolved, recorded)

- [x] **Autostart** — `docs/design-intent.md` ("never require being started at boot")
      and §C ("not at boot") vs the user's task note: *perch should start with boot, but
      must never start any server* (servers start on request or manually, perch only
      observes). **User note wins** (most recent instruction): perch autostarts with the
      session via an XDG autostart `.desktop`; it polls and renders only. Recorded as a
      deliberate deviation in the research file.
- [x] **"Standard Pop!_OS setting"** — user said "I think is wayland"; session inventory
      shows the Pop default session is COSMIC (Wayland). The toolbar must therefore work
      on **GNOME 46 / X11 and COSMIC / Wayland** (GNOME Wayland present too and comes
      free with the same solution). A single StatusNotifierItem (SNI/DBus) icon covers
      both: COSMIC hosts it natively, GNOME needs the AppIndicator extension.
- [x] `research/README.md` claim "No GTK bindings in either Python" is **wrong for the
      system python** — corrected in this task's README update (PyGObject installed;
      earlier check must have run inside a venv).
- [x] COSMIC live rendering **cannot be verified from this X11 GNOME session** — the
      render test is packaged as a re-runnable script the user can execute once inside
      a COSMIC session; until then the COSMIC path is marked source-verified,
      render-unverified.

## Method

- Verify the GNOME top-bar path for real: install the distro-packaged
  `gnome-shell-extension-appindicator`, enable it, register a StatusNotifierItem from
  a minimal test script, confirm the icon is on screen and that activate opens a
  GTK window (render, not theory).
- Confirm the same SNI registration is display-server agnostic for GNOME Wayland
  (extension runs inside gnome-shell, not the app) — marked verified-by-architecture,
  render-check offered for a Wayland session.
- Failure behaviour: no new probing needed — T1/T2 transcripts already establish the
  error surfaces; this task maps them to explicit panel states.
- One manual verification script in `tests/` only if needed to make the rendering
  claim testable (kept minimal, no framework, no fixtures).

## Checklist

- [x] GNOME top bar: extension installed (apt `gnome-shell-extension-appindicator 58`,
      enabled for the user, test SNI icon **visually confirmed on the top bar**
      (user-confirmed; shell restart Alt+F2 → r was required once — the shell scans
      extension dirs only at startup)
- [x] SNI test script: icon title/tooltip live, registration stable after fixing the
      `Menu` property trap (journal error → silent drop); **double-click → Activate →
      Adw window opened** (user-confirmed, `ACTIVATE_RECEIVED` in transcript);
      clean exit removes the item (process killed → watcher list empty again).
      Found and recorded: single left-click is dead while no D-Bus menu is attached —
      interaction-matrix table written into `research/stack-and-deps.md`
- [x] Language/runtime recommendation written with named installed components and cost
      (Python 3.12 + PyGObject + GTK 4.14 + libadwaita 1.5 — zero new packages;
      runtime constraint: system python or `--system-site-packages` venv, `gi` not
      visible in the plain uv venv)
- [x] Distribution decided and recorded: launcher `.desktop` +
      `~/.config/autostart/` entry; perch starts nothing on boot (deviation from
      design-intent recorded with the user decision)
- [x] State: stateless confirmation written (read on open, poll while open, no cache,
      `idle/empty` vs `unreachable/error` distinction honored; poll cost cited from T2)
- [x] Failure behaviour written for: swap down, ComfyUI down, swap up + model crashed
      (each mapped to T1/T2 transcript evidence; "model crashed shows nothing in
      /running" called out as the trap)
- [x] COSMIC path: source-verified SNI + dbusmenu host recorded; render test script
      left ready for a COSMIC session; marked unverified until run
- [x] Exclusions written with reasons (Electron, Tauri, Qt, GNOME-extension-as-app,
      pystray, Ayatana binding, systemd/boot-start of servers)

## Close-out

- [x] `research/stack-and-deps.md` written: recommendation, cost, transcripts/commands,
      deviations (autostart), exclusions, open items
- [x] `research/README.md` verified/unverified tables updated (PyGObject fact corrected,
      extension verified, COSMIC render pending)
- [x] System state left clean: test process stopped, watcher list empty, no servers
      started, GPU untouched; extension left installed-and-enabled (it is perch's
      production dependency and the user wants the toolbar)
- [x] One test file added: `tests/desktop/test-tray-icon-render.py` — justified as the
      verification vehicle required by the brief ("verified rendering") and the
      re-runnable probe for the pending COSMIC / GNOME Wayland checks; naming follows
      `test-(description).py`
