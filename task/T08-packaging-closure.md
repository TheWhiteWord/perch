# T08 — packaging, docs, closure (Stage 4, part 2)

**Stage:** 4 — integration, packaging, closure
**Source docs:** `docs/stack-and-deps.md` → Distribution, `task/integration-plan.md`
→ Doc practice, Repo maintenance.

## Objective

perch is installed as the user asked: launcher + session autostart (observer
only), tray verified in-session, docs final, working files cleaned.

## Steps

1. `assets/perch.desktop` + `assets/perch-autostart.desktop` (Exec runs
   `/usr/bin/python3 -m perch`; autostart is the observer — it never starts
   any server). Deploy by copying to `~/.local/share/applications/` and
   `~/.config/autostart/` — manual, on-machine, with the user present.
2. Tray verified in the user's active session (user-confirmed rendering +
   double-click activation). If the session is COSMIC, run the pending
   `tests/desktop/test-tray-icon-render.py` check and close
   `docs/open/desktop/tray-cosmic.md` accordingly.
3. `docs/app.md` finalized: architecture, data flow, contract, run/install
   instructions, verified behavior — present tense, no history.
4. Closure per Doc practice: each completed task file in `task/` is deleted
   as its outcome folds into `docs/` (this file last); the integration plan
   is deleted once no task derives from it. Remaining `docs/open/` items stay
   open only if genuinely unresolved (e.g. swap persistent start).
5. Root README status section updated (app exists; how to run it).

## Acceptance

- The launcher appears in the app grid; after re-login the autostart entry
  launches perch as observer (no server started by it).
- Closing perch changes nothing about what is running.
- `docs/app.md` fully describes the app as it is; no completed task file
  remains in `task/`.

## Revert

Remove the two deployed `.desktop` files; docs/tree cleanup is git.
