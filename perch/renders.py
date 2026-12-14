"""The render preview cache — `.cache/perch/renders`.

One home for everything a completed render's saved output needs on
this side of the panel: fetching it over `/view`, verifying what
landed, reading its true pixel size, and deleting it on dismissal.
Both sides share it: the executor opens and drops previews, the
provider prefetches each record's output so its real dimensions reach
the records list (the jobs API carries none — `docs/comfyui-api.md`).

The cache copy is byte-identical to the render (the fetch streams the
`/view` body verbatim, nothing resizes it), so dimensions read from
it are the rendered image's own. What could not be trusted is a
half-written copy — an interrupted fetch used to leave one behind and
be opened forever after ("cached name opened as-is"). Two guards close
that: a copy only enters the cache through an atomic temp-then-rename
write, and it only enters at all after `image_dims` proves the bytes
are a complete, parseable image — the same verdict re-checks every
already-cached copy before it is used.
"""

from __future__ import annotations

import os
import struct
import tempfile
import urllib.error
import urllib.parse
import urllib.request

_BASE = "http://127.0.0.1:8188"
_TIMEOUT_S = 10

DIR = os.path.join(
    os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")),
    "perch", "renders",
)


# --- the image header boundary (pure; unit-tested against real bytes) ---


def image_dims(data: bytes) -> tuple[int, int] | None:
    """→ (width, height) for a complete, parseable image, else None.

    The one verdict both sides need: None means "not a preview" —
    truncated mid-write, corrupted, or a format perch cannot read
    (SaveImage emits png/jpeg/webp; anything exotic falls back to the
    `/view` URL rather than a cache perch cannot vouch for). Each
    format is checked for completeness first, then parsed: a file
    missing its end marker (PNG IEND, JPEG EOI, GIF trailer, WebP RIFF
    size, BMP size field) is a partial write no viewer will show."""
    if len(data) < 12:
        return None
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return _png_dims(data)
    if data[:3] == b"\xff\xd8\xff":
        return _jpeg_dims(data)
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return _gif_dims(data)
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return _webp_dims(data)
    if data[:2] == b"BM":
        return _bmp_dims(data)
    return None


def _png_dims(data: bytes) -> tuple[int, int] | None:
    # complete = the IEND chunk closes the file (the last 12 bytes:
    # zero length, the tag, its fixed CRC)
    if data[-12:] != b"\x00\x00\x00\x00IEND\xaeB`\x82":
        return None
    if len(data) < 24 or data[12:16] != b"IHDR":
        return None
    w, h = struct.unpack(">II", data[16:24])
    return (w, h) if w and h else None


def _jpeg_dims(data: bytes) -> tuple[int, int] | None:
    # complete = the EOI marker ends the stream
    if data[-2:] != b"\xff\xd9":
        return None
    # walk the segment markers to the first SOF; standalone markers
    # (RSTn, TEM) carry no length, everything else is length-prefixed
    sof = (b"\xc0", b"\xc1", b"\xc2", b"\xc3", b"\xc5", b"\xc6",
           b"\xc7", b"\xc9", b"\xca", b"\xcb", b"\xcd", b"\xce", b"\xcf")
    i = 2
    while i + 4 < len(data):
        if data[i] != 0xFF:
            return None
        marker = data[i + 1:i + 2]
        if marker == b"\xff":  # a fill byte before the real marker
            i += 1
            continue
        if marker in sof:
            h, w = struct.unpack(">HH", data[i + 5:i + 9])
            return (w, h) if w and h else None
        if marker in (b"\xd8",) or 0xD0 <= marker[0] <= 0xD7 or marker == b"\x01":
            i += 2
            continue
        seg_len = struct.unpack(">H", data[i + 2:i + 4])[0]
        if seg_len < 2:
            return None
        i += 2 + seg_len
    return None


def _gif_dims(data: bytes) -> tuple[int, int] | None:
    # complete = the stream trailer; the logical screen size is the
    # file's first field pair
    if data[-1:] != b"\x3b":
        return None
    w, h = struct.unpack("<HH", data[6:10])
    return (w, h) if w and h else None


def _webp_dims(data: bytes) -> tuple[int, int] | None:
    # complete = the RIFF size is fully present (a partial write is
    # short of it by definition)
    riff = struct.unpack("<I", data[4:8])[0]
    if len(data) - 8 < riff:
        return None
    tag = data[12:16]
    if tag == b"VP8X":
        w = int.from_bytes(data[24:27], "little") + 1
        h = int.from_bytes(data[27:30], "little") + 1
        return (w, h) if w > 1 and h > 1 else None
    if tag == b"VP8 ":
        # keyframe start code, then 14-bit dimensions
        if data[23:26] != b"\x9d\x01\x2a":
            return None
        w = data[26] | (data[27] & 0x3F) << 8
        h = data[28] | (data[29] & 0x3F) << 8
        return (w, h) if w and h else None
    if tag == b"VP8L":
        # signature byte, then width-1 and height-1 as 14-bit LE fields
        if data[20] != 0x2F:
            return None
        bits = int.from_bytes(data[21:25], "little")
        w = (bits & 0x3FFF) + 1
        h = ((bits >> 14) & 0x3FFF) + 1
        return (w, h)
    return None


def _bmp_dims(data: bytes) -> tuple[int, int] | None:
    # complete = the header's own size field matches the file; the
    # DIB width/height pair sits at offsets 18/22
    size = struct.unpack("<I", data[2:6])[0]
    if len(data) < size:
        return None
    w, h = struct.unpack("<ii", data[18:26])
    return (w, abs(h)) if w and h else None


# --- the cache ---


def view_url(filename: str, subfolder: str, base: str = _BASE) -> str:
    """The render's `/view` address — the fetch target and the
    degraded no-cache fallback the executor opens."""
    return (f"{base}/view?filename={urllib.parse.quote(filename)}"
            f"&subfolder={urllib.parse.quote(subfolder)}&type=output")


def _path(filename: str, dir: str | None) -> str:
    return os.path.join(dir or DIR, os.path.basename(filename))


def cached(filename: str, dir: str | None = None) -> bytes | None:
    """The valid cached copy's bytes, else None — an unreadable or
    truncated copy is not a preview, it is a stale artifact the next
    fetch replaces."""
    try:
        with open(_path(filename, dir), "rb") as fh:
            data = fh.read()
    except OSError:
        return None
    return data if image_dims(data) is not None else None


def store(filename: str, data: bytes, dir: str | None = None) -> str | None:
    """→ the cache path once `data` is proven a complete image, else
    None. The write is atomic — a unique temp file, verified first,
    renamed into place — so a fetch dying mid-write can never leave a
    partial copy under the render's name."""
    if image_dims(data) is None:
        return None
    target = _path(filename, dir)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(target), suffix=".part")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.replace(tmp, target)
    except OSError:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        return None
    return target


def fetch(filename: str, subfolder: str, base: str = _BASE) -> bytes | None:
    """The render over `/view`, or None (server stopped, artifact
    evicted, anything else) — the caller decides the fallback."""
    try:
        req = urllib.request.Request(view_url(filename, subfolder, base))
        with urllib.request.urlopen(req, timeout=_TIMEOUT_S) as resp:
            return resp.read()
    except (urllib.error.URLError, OSError):
        return None


def preview(filename: str, subfolder: str,
            base: str = _BASE, dir: str | None = None) -> tuple[str, tuple[int, int]] | None:
    """→ (cache path, dimensions) for the render's verified preview,
    else None. A valid cached copy is used as-is (renders are
    immutable); a missing or invalid one is fetched — and only stored
    once it verifies, so an incomplete download answers None instead
    of poisoning the cache."""
    data = cached(filename, dir)
    if data is None:
        data = fetch(filename, subfolder, base)
        path = store(filename, data, dir) if data is not None else None
        if path is None:
            return None
    path = _path(filename, dir)
    dims = image_dims(data)
    return (path, dims) if dims is not None else None


def drop(filenames: tuple[str, ...], dir: str | None = None) -> None:
    """Delete the cached previews (the X and the eraser): a dismissed
    record's goodbye removes its copy too — a missing file is not an
    error (never fetched, dropped already)."""
    for filename in filenames:
        try:
            os.unlink(_path(filename, dir))
        except OSError:
            pass
