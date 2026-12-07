"""Machine-specific settings — the one place paths differ between
installations.

Hybrid resolution: an explicit value in the config file always wins;
what has real conventions (the ComfyUI launcher, comfy-cli) is
auto-discovered — `~/.local/bin`, then `PATH`, and the venv derived
from the CLI's own location. llama-swap is a compiled binary in an
arbitrary directory with no convention to discover: `swap_dir` must be
explicit (binary/config/log default to the conventional names inside
it). A missing path fails at the moment the intent that needs it runs,
with a message naming the exact key — never a silent no-op.

Config: `~/.config/perch/perch.toml` (stdlib `tomllib`; `make install`
writes a commented template if absent). Re-read per action, so edits
apply without restarting perch. The service ports (8080/8188) are the
services' own defaults and are not configurable.
"""

from __future__ import annotations

import os
import shutil
import tomllib
from pathlib import Path

CONFIG_PATH = (
    Path(os.environ.get("XDG_CONFIG_HOME", "~/.config")).expanduser()
    / "perch" / "perch.toml"
)

_SWAP_BIN_NAME = "llama-swap"
_SWAP_DEFAULTS = {"swap_binary": "./llama-swap", "swap_config": "config.yaml",
                  "swap_log": "llama-swap.log"}


def _load() -> dict:
    try:
        with open(CONFIG_PATH, "rb") as f:
            return tomllib.load(f)
    except FileNotFoundError:
        return {}
    except (tomllib.TOMLDecodeError, OSError) as e:
        print(f"config: cannot read {CONFIG_PATH}: {e}", flush=True)
        return {}


def _explicit(key: str) -> str | None:
    value = _load().get(key)
    return os.path.expanduser(str(value)) if value else None


# --- llama-swap (explicit swap_dir; the rest defaults inside it) ---

def swap_dir() -> Path | None:
    value = _explicit("swap_dir")
    return Path(value) if value else None


def swap_binary() -> str | None:
    value = _explicit("swap_binary")
    if value:
        return value
    directory = swap_dir()
    if directory is not None and (directory / _SWAP_BIN_NAME).exists():
        return _SWAP_DEFAULTS["swap_binary"]
    return None


def swap_config() -> str | None:
    value = _explicit("swap_config")
    if value:
        return value
    return _SWAP_DEFAULTS["swap_config"] if swap_dir() is not None else None


def swap_log() -> str | None:
    value = _explicit("swap_log")
    if value:
        return value
    return _SWAP_DEFAULTS["swap_log"] if swap_dir() is not None else None


# --- ComfyUI (auto-discovered where conventions exist) ---

def comfy_launcher() -> str | None:
    value = _explicit("comfy_launcher")
    if value:
        return value
    conventional = Path.home() / ".local" / "bin" / "comfyui"
    if conventional.exists():
        return str(conventional)
    return shutil.which("comfyui")


def comfy_cli() -> str | None:
    value = _explicit("comfy_cli")
    if value:
        return value
    conventional = Path.home() / ".local" / "bin" / "comfy"
    if conventional.exists():
        return str(conventional)
    return shutil.which("comfy")


def comfy_venv() -> str | None:
    value = _explicit("comfy_venv")
    if value:
        return value
    cli = comfy_cli()
    if cli is None:
        return None
    # a venv install puts the CLI at <venv>/bin/comfy
    venv = Path(cli).resolve().parent.parent
    return str(venv) if (venv / "bin" / "comfy").exists() else None
