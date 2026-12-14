# tests

Two kinds of tests live here: the one automated suite (the provider
parse boundary) and live, manual verification probes. Each probe is
executed against a real service or desktop session and its results
recorded in `docs/`. Nothing runs on CI.

Naming: `test-(description).py` for manual probes (run as scripts).

## Categories

- `unit/` — the only automated suite: the providers' payload→snapshot
  parse boundary, where an upstream shape change breaks things
  silently. stdlib `unittest`, recorded real payloads as fixtures
  (`fixtures/`), no live service needed. Run from the repo root:

  ```
  python3 -m unittest discover -s tests/unit
  ```

  File names here use underscores (`test_swap_parsers.py`): hyphenated
  names are silently skipped by `unittest` discovery (verified), which
  would defeat the suite.
- `inference/` — probes against live model APIs, organized by area:
  - `audio/tts/`, `audio/stt/`, `audio/samples/` — speech in/out and shared inputs
  - `llms/` — chat/embedding request-response transcripts
  - `image/` — image-generation transcripts
- `desktop/` — probes against the desktop session itself (tray host, rendering,
  windowing). Run inside the session being verified; see the script docstring for
  expected output and per-desktop caveats.

## Live panel demo

`make demo` (repo root) runs the real panel beside the installed app, for
state and UI work you can watch on screen. The convention:

- **Never touches the installed copy or the machine's services.** It runs
  from the repo (`~/.local/lib/perch` is untouched), under its own D-Bus id
  (`org.perch.PanelDemo` — no single-instance fight with the real perch),
  without a tray icon — closing the demo window ends it — and with intents
  as printed no-ops: clicks log `demo intent: …` and execute nothing, so
  state testing can never stop ComfyUI or unload a model. Set
  `PERCH_DEMO_LIVE_INTENTS=1` for the tests that need real side effects
  (e.g. the preview-cache deletion probe); note the in-flight button pulse
  never settles in demo mode — the state never flips.
- **The state is a JSON file, live-reloaded.** `make demo` reads
  `demo/state.json` (`make demo STATE=<path>` for your own), re-read every
  second: edit the file, save, the panel follows. A half-edited or broken
  save keeps the last good state and names the offending field on stderr.
  The shape is exactly the state contract (`perch/state.py`); fields with
  defaults may be omitted.
- **Captured live states replay byte-for-byte** — the anti-drift rule. Run
  the installed app with `PERCH_SNAPSHOT_DUMP=<path> perch` and every
  combined snapshot is written there (atomically, once per push); when the
  panel shows a state you want to keep, copy the file and point `STATE=` at
  it. Demo data is then live data — dimensions, records and all — and the
  codec (`perch/snapshot_codec.py`) is generic over the dataclasses, so the
  format cannot drift from the contract. `tests/unit/test_snapshot_codec.py`
  is the lock on that.
