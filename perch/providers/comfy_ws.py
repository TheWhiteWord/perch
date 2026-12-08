"""Minimal stdlib WebSocket observer for ComfyUI's `/ws` — receive-only.

The venv carries no websocket library, so this is the smallest honest
RFC 6455 client: upgrade handshake, then a frame loop that surfaces
text messages and discards everything else. ComfyUI addresses
progress events to the submitting client's socket; perch connects
without a `clientId` and receives them only when the submitter sent
none (`execution.py`: a missing `client_id` leaves the server's
`client_id` None, and a None sid broadcasts to every socket —
source-verified 0.34.2, live-verified in `docs/comfyui-api.md`).

Binary frames are large (preview images) and skipped without reading
them into memory twice; ping frames are answered so the server keeps
the socket. Reconnection is owned by `observe` — a down or restarted
server is the normal paused state of the observer, never an error.
"""

from __future__ import annotations

import base64
import os
import socket
import threading

_HANDSHAKE_TIMEOUT_S = 5
_RECEIVE_BYTES = 65536

_TEXT = 0x1
_BINARY = 0x2
_CLOSE = 0x8
_PING = 0x9
_PONG = 0xA


class _Frame:
    __slots__ = ("fin", "opcode", "payload")

    def __init__(self, fin: bool, opcode: int, payload: bytes):
        self.fin = fin
        self.opcode = opcode
        self.payload = payload


def _recv_exact(rfile, count: int) -> bytes:
    buf = rfile.read(count)
    if buf is None or len(buf) < count:
        raise ConnectionError("socket closed mid-frame")
    return buf


def _read_frame(rfile) -> _Frame:
    b1, b2 = _recv_exact(rfile, 2)
    fin = bool(b1 & 0x80)
    opcode = b1 & 0x0F
    length = b2 & 0x7F
    if length == 126:
        length = int.from_bytes(_recv_exact(rfile, 2), "big")
    elif length == 127:
        length = int.from_bytes(_recv_exact(rfile, 8), "big")
    if b2 & 0x80:  # masked server frames are nonstandard, tolerated anyway
        key = _recv_exact(rfile, 4)
        payload = bytes(b ^ key[i % 4] for i, b in enumerate(
            _recv_exact(rfile, length)))
    else:
        payload = _recv_exact(rfile, length)
    return _Frame(fin, opcode, payload)


def _send_frame(sock: socket.socket, opcode: int, payload: bytes) -> None:
    # every client→server frame must be masked (RFC 6455 §5.1)
    key = os.urandom(4)
    header = bytes([0x80 | opcode])
    n = len(payload)
    if n < 126:
        header += bytes([0x80 | n])
    elif n < 1 << 16:
        header += bytes([0x80 | 126]) + n.to_bytes(2, "big")
    else:
        header += bytes([0x80 | 127]) + n.to_bytes(8, "big")
    sock.sendall(header + key + bytes(b ^ key[i % 4] for i, b in enumerate(payload)))


class _Connection:
    """One live websocket to ComfyUI; text messages via `read_text`."""

    def __init__(self, host: str, port: int):
        self._sock = socket.create_connection((host, port), timeout=_HANDSHAKE_TIMEOUT_S)
        self._sock.settimeout(None)  # a long render can be silent for minutes
        self._rfile = self._sock.makefile("rb", buffering=_RECEIVE_BYTES)
        self._handshake(host)
        self._frag_opcode: int | None = None
        self._frag_buf: list[bytes] = []

    def _handshake(self, host: str) -> None:
        key = base64.b64encode(os.urandom(16)).decode()
        request = (
            f"GET /ws HTTP/1.1\r\n"
            f"Host: {host}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self._sock.sendall(request.encode())
        status = self._rfile.readline().decode("latin-1")
        if "101" not in status:
            raise ConnectionError(f"upgrade refused: {status.strip()}")
        while True:  # drain headers up to the blank line
            if not self._rfile.readline().strip(b"\r\n"):
                break

    def read_text(self) -> str | None:
        """Next text message, or None when the server closed. Binary
        frames (preview images) are drained, pings answered."""
        while True:
            frame = _read_frame(self._rfile)
            if frame.opcode == _CLOSE:
                return None
            if frame.opcode == _PING:
                _send_frame(self._sock, _PONG, frame.payload)
                continue
            if frame.opcode == _BINARY:
                continue
            if frame.fin and self._frag_opcode is None:
                return frame.payload.decode("utf-8")
            # fragmented message: first frame carries the opcode
            if frame.opcode != 0x0:
                self._frag_opcode = frame.opcode
                self._frag_buf = []
            self._frag_buf.append(frame.payload)
            if frame.fin:
                message = b"".join(self._frag_buf).decode("utf-8")
                self._frag_opcode, self._frag_buf = None, []
                return message

    def close(self) -> None:
        try:
            _send_frame(self._sock, _CLOSE, b"")
        except OSError:
            pass
        try:
            self._sock.close()
        except OSError:
            pass


def observe(host: str, port: int, on_text, stop: threading.Event,
            retry_s: float = 5.0) -> None:
    """Connect, hand every text message to `on_text`, reconnect until
    `stop`. A refused or dropped connection is a normal state — the
    observer is idle, not broken."""
    while not stop.is_set():
        conn = None
        try:
            conn = _Connection(host, port)
            while not stop.is_set():
                message = conn.read_text()
                if message is None:
                    break
                on_text(message)
        except (OSError, ConnectionError):
            pass
        finally:
            if conn is not None:
                conn.close()
        stop.wait(retry_s)
