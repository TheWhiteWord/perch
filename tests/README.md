# tests

Live, manual verification probes — each one is executed against a real service or
desktop session and its results recorded in `research/`. No test here is an
automated regression suite; nothing runs on CI. Add a test only when a research
brief demands verified evidence (no speculative tests).

Naming: `test-(description).py` (or descriptive artifact names for transcripts).

## Categories

- `inference/` — probes against live model APIs, organized by area:
  - `audio/tts/`, `audio/stt/`, `audio/samples/` — speech in/out and shared inputs
  - `llms/` — chat/embedding request-response transcripts
  - `image/` — image-generation transcripts
- `desktop/` — probes against the desktop session itself (tray host, rendering,
  windowing). Run inside the session being verified; see the script docstring for
  expected output and per-desktop caveats.
