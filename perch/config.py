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

import json
import os
import re
import shutil
import tempfile
import tomllib
from dataclasses import dataclass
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


class ConfigError(Exception):
    def __init__(self, key: str, message: str) -> None:
        self.key = key
        self.message = message
        super().__init__(message)


@dataclass(frozen=True)
class SwapPaths:
    directory: Path
    binary: Path
    config: Path
    log: Path


def _discover_swap_dir() -> Path | None:
    candidates = []
    found = shutil.which("llama-swap")
    if found:
        candidates.append(Path(found).parent)
    candidates.extend([Path.home() / ".local/bin", Path("/usr/local/bin")])
    for candidate in candidates:
        if (candidate / "llama-swap").is_file() and (candidate / "config.yaml").is_file():
            return candidate
    return None


def _resolve_path(value: str, base: Path | None = None) -> Path:
    path = Path(os.path.expanduser(value))
    if not path.is_absolute() and base is not None:
        path = base / path
    return path


def resolve_swap() -> SwapPaths:
    explicit_dir = _explicit("swap_dir")
    if explicit_dir:
        directory = Path(os.path.expanduser(explicit_dir))
        if not directory.is_dir():
            raise ConfigError("swap_dir", f"swap_dir is not a directory: {directory}")
    else:
        directory = _discover_swap_dir()
        if directory is None:
            raise ConfigError(
                "swap_dir",
                "not set and no llama-swap with config.yaml found in PATH, "
                "~/.local/bin or /usr/local/bin",
            )

    binary_value = _explicit("swap_binary")
    if binary_value:
        binary = _resolve_path(binary_value, directory)
        if not binary.is_file():
            raise ConfigError("swap_binary", f"swap_binary not found: {binary}")
    else:
        binary = directory / _SWAP_BIN_NAME
        if not binary.is_file():
            raise ConfigError("swap_binary", f"swap binary not found: {binary}")

    config_value = _explicit("swap_config")
    if config_value:
        config = _resolve_path(config_value, directory)
        if not config.is_file():
            raise ConfigError("swap_config", f"swap_config not found: {config}")
    else:
        config = directory / _SWAP_DEFAULTS["swap_config"]
        if not config.is_file():
            raise ConfigError("swap_config", f"swap config not found: {config}")

    log_value = _explicit("swap_log")
    log = _resolve_path(log_value, directory) if log_value else directory / _SWAP_DEFAULTS["swap_log"]
    if not log.parent.is_dir():
        raise ConfigError("swap_log", f"swap_log directory not found: {log.parent}")

    return SwapPaths(directory, binary, config, log)


# --- ComfyUI (auto-discovered where conventions exist) ---

def comfy_launcher() -> Path:
    value = _explicit("comfy_launcher")
    if value:
        path = Path(os.path.expanduser(value))
        if path.exists():
            return path
        raise ConfigError("comfy_launcher", f"comfy_launcher not found: {path}")
    conventional = Path.home() / ".local" / "bin" / "comfyui"
    if conventional.exists():
        return conventional
    found = shutil.which("comfyui")
    if found:
        return Path(found)
    raise ConfigError(
        "comfy_launcher",
        "not set and not found in ~/.local/bin or PATH",
    )


def comfy_cli() -> Path:
    value = _explicit("comfy_cli")
    if value:
        path = Path(os.path.expanduser(value))
        if path.exists():
            return path
        raise ConfigError("comfy_cli", f"comfy_cli not found: {path}")
    conventional = Path.home() / ".local" / "bin" / "comfy"
    if conventional.exists():
        return conventional
    found = shutil.which("comfy")
    if found:
        return Path(found)
    raise ConfigError(
        "comfy_cli",
        "not set and not found in ~/.local/bin or PATH",
    )


def comfy_venv() -> Path | None:
    value = _explicit("comfy_venv")
    if value:
        venv = Path(os.path.expanduser(value))
        if (venv / "bin" / "comfy").is_file():
            return venv
        raise ConfigError("comfy_venv", f"comfy_venv not found: {venv}")
    cli = comfy_cli()
    # a venv install puts the CLI at <venv>/bin/comfy
    venv = cli.resolve().parent.parent
    return venv if (venv / "bin" / "comfy").is_file() else None


# --- settings read/write (the UI) ---

_SETTING_KEYS = {
    "swap": ("swap_dir", "swap_binary", "swap_config", "swap_log"),
    "comfy": ("comfy_launcher", "comfy_cli", "comfy_venv"),
}


def read_swap_settings() -> dict[str, str]:
    """The configured strings, without resolving them."""
    data = _load()
    return {
        key: str(data[key])
        for key in _SETTING_KEYS["swap"]
        if key in data
    }


def read_comfy_settings() -> dict[str, str]:
    data = _load()
    return {
        key: str(data[key])
        for key in _SETTING_KEYS["comfy"]
        if key in data
    }


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        if path.exists():
            os.chmod(tmp, path.stat().st_mode)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _set_key(text: str, key: str, value: str | None) -> str:
    """Replace one top-level key, keeping every other line (comments,
    unrelated keys) intact. A None value deletes the key; a missing key
    is appended."""
    prefix = re.compile(rf"^(\s*{re.escape(key)}\s*=\s*)")
    lines = text.splitlines()
    out: list[str] = []
    seen = False
    for line in lines:
        match = prefix.match(line)
        if match is None:
            out.append(line)
            continue
        seen = True
        if value is not None:
            out.append(f"{match.group(1)}{json.dumps(value)}")
    if not seen:
        if value is None:
            return text
        if out and out[-1].strip():
            out.append("")
        out.append(f"{key} = {json.dumps(value)}")
    return "\n".join(out) + ("\n" if text.endswith("\n") else "")


def update_config_keys(updates: dict[str, str | None]) -> None:
    """Write keys atomically, validating the result before replacing the
    file. The config is hand-edited; a typo must not turn it into a
    file the next start cannot parse."""
    try:
        text = CONFIG_PATH.read_text(encoding="utf-8")
    except FileNotFoundError:
        text = ""
    except OSError as e:
        raise ConfigError("config", f"cannot read {CONFIG_PATH}: {e}") from e
    try:
        tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise ConfigError("config", f"cannot parse {CONFIG_PATH}: {e}") from e

    updated = text
    for key, value in updates.items():
        updated = _set_key(updated, key, value)
    try:
        tomllib.loads(updated)
    except tomllib.TOMLDecodeError as e:
        raise ConfigError("config", f"resulting config is invalid: {e}") from e
    _atomic_write(CONFIG_PATH, updated)


def write_swap_paths(
    *,
    directory: str,
    binary: str = "",
    config: str = "",
    log: str = "",
) -> None:
    """Persist the swap settings. Empty optional values remove the key,
    so the resolver falls back to its default instead of writing a blank
    path. swap_dir is required; the app validates it before calling."""
    if not directory:
        raise ValueError("swap_dir is required")
    update_config_keys({
        "swap_dir": directory,
        "swap_binary": binary or None,
        "swap_config": config or None,
        "swap_log": log or None,
    })
