# Nothing starts llama-swap persistently — who does?

**Category:** inference · **Status:** undecided

## Question

After a reboot, all inference (LLM, TTS, ASR) is down until someone starts
llama-swap by hand. Nothing decides or owns that start: no systemd unit, no
autostart, no documented practice.

## Constraints already fixed

- **perch never starts it** (user decision 2026-12-07): perch starts with the
  session as an observer only — its boot path opens two sockets at most and
  renders whatever it finds, including "down".
- The agent session does not start it either; throughout the setup work swap
  was started manually per test and stopped after.

## Options (not decided)

- Accept the status quo: swap is started by hand when needed (lazy model load
  means a running-but-idle swap costs nothing but the process).
- A systemd user unit for swap itself — a machine-owner decision, not perch's;
  it must not pull ComfyUI or anything else along.

## Why it matters

Everything that talks to `:8080` (Hermes, perch, ad-hoc clients) fails with
connection refused until swap is up. perch must already render that state
honestly (`research/capabilities.md` → failure behavior), but how often it
occurs is this decision.
