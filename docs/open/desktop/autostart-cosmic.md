# Does `cosmic-session` honor XDG autostart?

**Category:** desktop · **Status:** pending one check inside a COSMIC session

## Question

Does COSMIC's session honor `~/.config/autostart/` (XDG autostart)? The
gnome-session side is standard spec and not in doubt.

## Context

Decided distribution for perch: a `.desktop` launcher plus session autostart —
perch starts with the session as an **observer only** (user decision 2026-12-07,
amending "never started at boot" in `docs/design-intent.md`). The servers are
never started by perch.

## How to settle

Log into a COSMIC session with the autostart entry present and observe whether
perch (or any test entry) launches. One check, no tooling.

## Why it matters

Without it, perch's session-autostart silently degrades to manual launch on the
machine's default desktop ("standard Pop!_OS setting" is COSMIC Wayland).
