"""Snapshot JSON codec — the demo's zero-drift guarantee.

One generic translation between `state.Snapshot` and JSON, walked off
the dataclasses themselves (fields, type hints, enums, tuples), so
the format cannot drift from the contract: a new field needs no codec
change and an old file simply keeps its default.

Both sides of live panel testing share it (`tests/README.md` → Live
panel demo):

- `from_json` builds the snapshot the demo panel renders
  (`PERCH_MOCK_FILE`, re-read while the demo runs), and
- `to_json` is what the live app writes (`PERCH_SNAPSHOT_DUMP` on the
  provider hub) — a captured state replays in the demo byte-for-byte,
  dimensions and all.

Only the state contract lives here; decoding surprises raise
`ValueError` with the field named — the demo keeps its last good
snapshot when a save lands half-edited.
"""

from __future__ import annotations

import dataclasses
import json
import os
import tempfile
import types
import typing
from enum import Enum

from perch import state


def to_json(snap: state.Snapshot) -> str:
    """The snapshot as readable JSON (stable key order: the
    dataclasses' field order)."""
    return json.dumps(_encode(snap), indent=2) + "\n"


def write_atomic(path: str, snap: state.Snapshot) -> None:
    """Dump-side write: temp then rename, so the reader (or a `cp`
    during live capture) never sees a half-written file."""
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(path)),
                               suffix=".part")
    try:
        with os.fdopen(fd, "w") as fh:
            fh.write(to_json(snap))
        os.replace(tmp, path)
    except OSError:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def from_json(text: str) -> state.Snapshot:
    return _build(state.Snapshot, json.loads(text))


# --- the generic walk (pure; unit-tested over every mock state) ---


def _encode(value) -> object:
    if dataclasses.is_dataclass(value):
        return {f.name: _encode(getattr(value, f.name))
                for f in dataclasses.fields(value)}
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, (tuple, list)):
        return [_encode(item) for item in value]
    return value  # None | bool | int | float | str


def _build(cls, data):
    if not isinstance(data, dict):
        raise ValueError(f"expected a JSON object for {cls.__name__}, "
                         f"got {type(data).__name__}")
    hints = typing.get_type_hints(cls)
    kwargs = {}
    for f in dataclasses.fields(cls):
        if f.name not in data:
            continue  # absent: the dataclass's own default answers
        try:
            kwargs[f.name] = _from(hints[f.name], data[f.name])
        except ValueError as e:
            raise ValueError(f"{cls.__name__}.{f.name}: {e}") from None
    try:
        return cls(**kwargs)
    except TypeError as e:
        raise ValueError(f"{cls.__name__}: {e}") from None


def _from(ann, value):
    origin = typing.get_origin(ann)
    # Optional[X]: spelled either way (Optional[X] / X | None)
    if origin is typing.Union or origin is types.UnionType:
        if value is None:
            return None
        inner = [a for a in typing.get_args(ann) if a is not type(None)]
        return _from(inner[0], value)
    if origin in (tuple, list):
        (inner,) = typing.get_args(ann)[:1] or (typing.Any,)
        return tuple(_from(inner, item) for item in value)
    if isinstance(ann, type) and issubclass(ann, Enum):
        try:
            return ann(value)
        except ValueError:
            raise ValueError(f"unknown {ann.__name__} value {value!r}") from None
    if isinstance(ann, type) and dataclasses.is_dataclass(ann):
        return _build(ann, value)
    return value  # None | bool | int | float | str
