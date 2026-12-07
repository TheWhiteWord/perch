# T08 — packaging, docs, closure (Stage 4, part 2)

**Stage:** 4 — integration, packaging, closure
**Source docs:** `docs/stack-and-deps.md` → Distribution, `task/integration-plan.md`
→ Doc practice, Repo maintenance.

## Objective

perch is installed as the user asked: launcher + session autostart (observer
only), tray verified in-session, docs final, working files cleaned.

## Steps

1. [x] `assets/perch.desktop` + `assets/perch-autostart.desktop` (Exec runs
   `/usr/bin/python3 -m perch`; autostart is the observer — it never starts
   any server). Deploy by copying to `~/.local/share/applications/` and
   `~/.config/autostart/` — manual, on-machine, with the user present.
2. [x] Tray verified in the user's active session (user-confirmed rendering +
   double-click activation). If the session is COSMIC, run the pending
   `tests/desktop/test-tray-icon-render.py` check and close
   `docs/open/desktop/tray-cosmic.md` accordingly.
3. [x] `docs/app.md` finalized: architecture, data flow, contract, run/install
   instructions, verified behavior — present tense, no history.
4. [x] Closure per Doc practice: each completed task file in `task/` is deleted
   as its outcome folds into `docs/` (this file last); the integration plan
   is deleted once no task derives from it. Remaining `docs/open/` items stay
   open only if genuinely unresolved (e.g. swap persistent start).
5. [x] Root README status section updated (app exists; how to run it).

## Acceptance

- The launcher appears in the app grid; after re-login the autostart entry
  launches perch as observer (no server started by it).
- Closing perch changes nothing about what is running.
- `docs/app.md` fully describes the app as it is; no completed task file
  remains in `task/`.

## Revert

Remove the two deployed `.desktop` files; docs/tree cleanup is git.

## Final Brief

**Done (2026-12-07, user present).** Both entries written and deployed:
`assets/perch.desktop` → `~/.local/share/applications/` (user-confirmed in
the app grid: icon, description, clean launch), `assets/perch-autostart.desktop`
→ `~/.config/autostart/` (the observer — identical Exec, never a server
starter). Both validate (`desktop-file-validate`; one main category only).
The symbolic grid icon is installed into
`~/.local/share/icons/hicolor/scalable/apps/` — the shell resolves grid
icons from the theme, not the app's runtime search path; it is a
**placeholder** for the commissioned full-color icon (`specs/icon-spec.md`
— user decision): swap the file and the `Icon=` key when it lands.

**Tray in-session**: verified continuously through T07 and the grid launch
(user-confirmed rendering + double-click activation). Session is GNOME X11 —
the COSMIC conditional does not apply; `docs/open/desktop/tray-cosmic.md`,
`autostart-cosmic.md`, and `tray-gnome-wayland.md` stay open (genuinely
unresolved — they need their respective sessions). The four
`docs/open/inference/` items are non-perch concerns and stay open.

**Docs**: `docs/app.md` finalized (install section added, present tense);
`docs/README.md` gains the `app.md` row; root README status rewritten (the
app exists, how to run it) and its reading map now points to `docs/app.md`
in place of the integration plan.

**Decisions (user)**: symbolic placeholder icon (not generating the
full-color one, not blocking on the specialist); re-login verification at
the end (a re-login may kill the agent session — everything is committed
first); closure deletes all of `task/` (task files, plan, notes.md, README).

**Remaining acceptance check (performed by the user immediately after the
closure commit)**: log out and back in — the autostart entry must start
perch as an observer: tray ring present after login, panel opens on
double-click, ComfyUI still stopped (the discriminator: nothing perch runs
at startup starts a server), swap unchanged. "Closing perch changes
nothing" held throughout T07 (hide-to-tray keeps both provider connections
up).
