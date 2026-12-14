"""The render preview cache boundary — `perch/renders.py`.

`image_dims` is the verdict both sides trust (the panel never opens,
lists, or keeps a copy it does not vouch for), so it is tested against
real image bytes: one per format ComfyUI's SaveImage emits, plus the
truncated and garbage shapes a dead fetch can leave behind. `store`,
`cached`, and `drop` are exercised over a tempdir — the fetch itself
needs a live server and stays a manual probe."""

import os
import struct
import tempfile
import unittest
import zlib

from perch import renders


def _png(w=64, h=32):
    def chunk(tag, payload):
        return (struct.pack(">I", len(payload)) + tag + payload
                + struct.pack(">I", zlib.crc32(tag + payload)))
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    raw = b"".join(b"\x00" + bytes(w * 3) for _ in range(h))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def _jpeg(w=64, h=32):
    return (b"\xff\xd8"
            + b"\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00" + bytes(9)
            + b"\xff\xc0" + struct.pack(">H", 17) + b"\x08"
            + struct.pack(">HH", h, w) + b"\x03"
            + b"\x01\x22\x00\x02\x11\x01\x03\x11\x01"
            + b"\xff\xd9")


def _gif(w=64, h=32):
    return (b"GIF89a" + struct.pack("<HH", w, h) + b"\x00\x00\x00"
            + b"\x2c" + struct.pack("<HHHH", 0, 0, w, h) + b"\x00"
            + b"\x02\x02\x44\x01\x00" + b"\x3b")


def _webp(w=64, h=32):
    vp8x = b"\x10\x00\x00\x00" + (w - 1).to_bytes(3, "little") \
        + (h - 1).to_bytes(3, "little")
    body = b"WEBP" + b"VP8X" + struct.pack("<I", len(vp8x)) + vp8x
    return b"RIFF" + struct.pack("<I", len(body)) + body


def _bmp(w=64, h=32):
    header = b"BM" + struct.pack("<IHHI", 70, 0, 0, 54)
    dib = struct.pack("<IiiHHIIiiII", 40, w, h, 1, 24, 0, 16, 0, 0, 0, 0)
    return header + dib + bytes(16)


class ImageDims(unittest.TestCase):
    """Every emitted format → its true (width, height)."""

    def test_png(self):
        self.assertEqual(renders.image_dims(_png(1344, 768)), (1344, 768))

    def test_jpeg(self):
        self.assertEqual(renders.image_dims(_jpeg(1024, 1024)), (1024, 1024))

    def test_gif(self):
        self.assertEqual(renders.image_dims(_gif(512, 256)), (512, 256))

    def test_webp(self):
        self.assertEqual(renders.image_dims(_webp(1536, 640)), (1536, 640))

    def test_bmp(self):
        self.assertEqual(renders.image_dims(_bmp(320, 240)), (320, 240))

    def test_garbage_is_not_an_image(self):
        self.assertIsNone(renders.image_dims(b""))
        self.assertIsNone(renders.image_dims(b"not an image at all"))
        self.assertIsNone(renders.image_dims(os.urandom(64)))


class TruncatedCopies(unittest.TestCase):
    """A partial write — the old failure mode this module exists to
    catch: a copy missing its end marker is not a preview, whatever
    its header says."""

    def test_png_without_iend(self):
        self.assertIsNone(renders.image_dims(_png()[:-12]))

    def test_png_header_only(self):
        self.assertIsNone(renders.image_dims(_png()[:24]))

    def test_jpeg_without_eoi(self):
        self.assertIsNone(renders.image_dims(_jpeg()[:-2]))

    def test_gif_without_trailer(self):
        self.assertIsNone(renders.image_dims(_gif()[:-1]))

    def test_webp_short_of_riff_size(self):
        data = _webp()
        self.assertIsNone(renders.image_dims(data[:len(data) - 4]))

    def test_bmp_short_of_declared_size(self):
        self.assertIsNone(renders.image_dims(_bmp()[:-8]))


class Cache(unittest.TestCase):
    """store/cached/drop over a tempdir — the atomic, verified cache."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = self._tmp.name

    def tearDown(self):
        self._tmp.cleanup()

    def test_store_then_cached_roundtrip(self):
        path = renders.store("ComfyUI_00001_.png", _png(640, 480), self.dir)
        self.assertIsNotNone(path)
        self.assertTrue(os.path.exists(path))
        self.assertEqual(renders.cached("ComfyUI_00001_.png", self.dir),
                         _png(640, 480))

    def test_store_refuses_truncated_bytes(self):
        """The verification ask: an incomplete download never lands in
        the cache — nothing under the render's name to open later."""
        self.assertIsNone(renders.store("x.png", _png()[:-12], self.dir))
        self.assertEqual(os.listdir(self.dir), [])
        self.assertIsNone(renders.cached("x.png", self.dir))

    def test_store_leaves_no_part_files(self):
        renders.store("x.png", _png(), self.dir)
        self.assertEqual(os.listdir(self.dir), ["x.png"])

    def test_cached_rejects_a_corrupt_copy_left_behind(self):
        """The re-check on every use: a truncated copy from an old
        interrupted run is not a preview, it is a stale artifact."""
        os.makedirs(self.dir, exist_ok=True)
        with open(os.path.join(self.dir, "x.png"), "wb") as fh:
            fh.write(_png()[:-12])
        self.assertIsNone(renders.cached("x.png", self.dir))

    def test_path_is_basename_only(self):
        """Server truth is path-safe anyway; the cache flat-names it
        so no subfolder ever escapes the directory."""
        path = renders.store("../../escape.png", _png(), self.dir)
        self.assertEqual(os.path.dirname(path), self.dir)
        self.assertEqual(os.listdir(self.dir), ["escape.png"])

    def test_drop_removes_the_copy(self):
        renders.store("x.png", _png(), self.dir)
        renders.drop(("x.png",), self.dir)
        self.assertIsNone(renders.cached("x.png", self.dir))

    def test_drop_tolerates_missing_names(self):
        renders.drop(("never-fetched.png", "x.png"), self.dir)


if __name__ == "__main__":
    unittest.main()
