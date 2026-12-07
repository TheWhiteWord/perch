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
