# perch icon set — commissioning spec for the UI specialist

**What this is:** the complete inventory of every icon perch needs,
what each one means, where it appears, and the exact delivery format so
the set plugs in with zero redesign. Current icons are either hand-drawn
placeholders or stock GNOME/Adwaita names standing in — treat all of
them as provisional.

Design context: `specs/ui-design.md` (the panel's visual language),
`docs/app.md` (what the app is and how it runs).

## The app in one paragraph

perch is a compact top-bar panel for local AI inference: a VRAM ring
gauge in the tray, a small translucent popover panel (~348 px) with two
sections — llama-swap (the model server: 7 models) and ComfyUI (the
image-generation server). Visual language: symbolic icons, indicator
lights over words, libadwaita light/dark tokens, disabled actions dim to
35% (never hidden). Wrong state changes the *color*, not the glyph.

## Delivery format (binding)

- **GNOME symbolic SVG**: one color, 16×16 canvas/viewBox, monochrome
  geometry. Use fill `#bebebe` (GTK recolors symbolic icons per theme;
  anything painted in one neutral color works, but `#bebebe` is the
  convention). No multi-color, no gradients.
- Design on the **16-unit grid**, legible at 16 px — that is the primary
  rendering size everywhere in the panel.
- **File name = the icon key**: deliver `perch-<name>-symbolic.svg`.
  Files land in `perch/icons/` (already on the app's icon-theme search
  path). A same-named file can NOT override a stock theme icon (verified
  live) — so every commissioned icon gets a fresh `perch-` name, and the
  code lookup constants are rewired in one mechanical commit on
  delivery. Nothing else changes.
- Keep shapes visually consistent as a family: same stroke/weight
  language, same corner rounding feel, matching the mockup's Tabler-like
  simplicity (`specs/perch_approach_b_final_candidate.html`).

## The set — panel and chips

### Section icons (rendered 18 px, leftmost element of each section row)

| Icon (new key) | Currently | Meaning / where |
|---|---|---|
| `perch-cpu-symbolic` | hand-drawn placeholder | llama-swap section — the model server; a chip/CPU glyph |
| `perch-image-symbolic` | `image-x-generic` (stock) | ComfyUI section — image generation; picture/frame glyph |

### Action buttons (rendered 16 px inside 28 px buttons; the power toggle is 34 px)

| Icon (new key) | Currently | Meaning / where | Notes |
|---|---|---|---|
| `perch-start-symbolic` | `media-playback-start` | Start the server — power toggle when the server is down; also the Resume action when paused | one play glyph serves both |
| `perch-stop-symbolic` | `media-playback-stop` | Stop the server — power toggle when running | must read distinct from cancel |
| `perch-pause-symbolic` | `media-playback-pause` | Stop all inference (swap pause) | |
| `perch-unload-all-symbolic` | `edit-clear-all` | Unload every model (also kills the embedding model) | destructive-ish; eraser/clear-family reads well |
| `perch-free-symbolic` | `edit-clear` | Free VRAM (ComfyUI memory release) | distinct from unload-all but same family |
| `perch-open-external-symbolic` | `window-new` | Open the service's web UI (both "open UI" buttons) | |
| `perch-restart-symbolic` | `view-refresh` | Restart ComfyUI | |
| `perch-cancel-symbolic` | `process-stop` | Cancel the current render job (ComfyUI; visible only while a job runs) | X-in-circle reads better than a bare square |
| `perch-expand-symbolic` | `pan-down` | Expander collapsed (Models, More) | chevron pointing down |
| `perch-collapse-symbolic` | `pan-up` | Expander open | same chevron, flipped |
| `perch-close-symbolic` | `window-close` | The panel's floating close X (top-right, rendered ~24 px) | must be crisper/larger-friendly than the 16-grid action set |

### Model chips (rendered 16 px inside 36 px buttons; per-model type)

| Icon (new key) | Currently | Model(s) it marks |
|---|---|---|
| `perch-chat-symbolic` | hand-drawn placeholder | the two chat LLMs (`qwen-27B-Q2`, `qwen-27B-IQ4`) |
| `perch-vision-symbolic` | `camera-photo` (stock) | `glm46v-vision` — image understanding |
| `perch-embed-symbolic` | hand-drawn placeholder | `embedding` — text-to-vector models |
| `perch-tts-symbolic` | `audio-volume-high` | `pocket_tts`, `qwen3_tts` — text to speech |
| `perch-asr-symbolic` | `audio-input-microphone` | `qwen3_asr` — speech to text |

Chip states are color-coded by the app (loaded = green fill, loading =
amber pulse, idle = neutral, all dimmed when the server is down) — the
glyph itself never changes; deliver one glyph per type.

### Banners and in-section notices (rendered ~13 px, inline before the text)

| Icon (new key) | Currently | Meaning |
|---|---|---|
| `perch-unreachable-symbolic` | `network-offline` | "swap unreachable" — red banner |
| `perch-paused-banner-symbolic` | reuses `media-playback-pause` | "inference stopped" — amber banner (may reuse the pause glyph or get its own) |
| `perch-warning-symbolic` | `dialog-warning` | the crash line ("X failed to start") and the comfy live-but-broken notice — amber |
| `perch-terminal-symbolic` | `utilities-terminal` | the comfy failed-start notice — amber, its trailing "start log" link opens the captured start log (the only log surface in the panel) |

## Beyond the panel (same commission, different format)

- **App/brand icon** for the `.desktop` launcher and session autostart
  (T08 packaging): a full-color icon — not symbolic — delivered as an
  SVG master (512×512-ish) plus PNG exports at 256/128/64/48/32 px, or a
  single scalable SVG we install into the hicolor theme. The tray ring
  (a circle gauge) is the natural identity motif.
- **Tray ring** — currently *drawn programmatically* (cairo, per
  snapshot; no file): viewBox 64, radius 24, stroke 8, round caps; arc =
  VRAM used of the card; neutral white / amber `#fbb315` (warning:
  paused or crashed-empty) / red `#c83839` (swap unreachable); dimmed to
  40% when the reading is stale. If the commission includes a redraw of
  the ring language, deliver geometry + palette notes and the drawing
  code will follow them.

## How to check your work on the live panel

From the repo root:

```
env -u LD_LIBRARY_PATH /usr/bin/python3 -m perch
```

(plain `/usr/bin/python3 -m perch` in a normal terminal). The mock
provider cycles all six states every 4 s; pin one with
`PERCH_MOCK_STATE=<state>` — valid: `normal`, `preloading`, `down`,
`paused`, `crash`, `render`, `comfy-starting` (the pending-start
window), `comfy-start-failed` (the failed-start notice and its
"start log" link). Expand Models / More to see every surface; hover any
button for its tooltip.

## Plug-in procedure (on delivery)

1. Drop the SVGs into `perch/icons/` with the names above.
2. One commit rewires the lookup constants (chips `KIND_ICONS`, the
   sections' button construction, the banner call sites) to the new
   `perch-*` keys — no layout, logic, or contract changes.
3. Restart the app; every state is re-verified with the standard
   regression check (every visible button must carry an icon in all
   eight mock states).
