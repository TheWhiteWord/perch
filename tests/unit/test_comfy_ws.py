"""WS observer tests — the receive-only stdlib client against a fake
websocket server: handshake, frame decoding (extended lengths,
fragmentation, skipped binaries), ping answered, and reconnection
after a server-side close. The frames are RFC 6455 wire bytes, built
by hand on the server side.

Run: python3 -m unittest discover -s tests/unit
"""

import base64
import hashlib
import json
import socket
import threading
import time
import unittest

from perch.providers import comfy_ws

_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


def _accept_key(key: str) -> str:
    digest = hashlib.sha1((key + _GUID).encode()).digest()
    return base64.b64encode(digest).decode()


def _frame(opcode: int, payload: bytes, fin: bool = True) -> bytes:
    b1 = (0x80 if fin else 0) | opcode
    n = len(payload)
    if n < 126:
        return bytes([b1, n]) + payload
    if n < 1 << 16:
        return bytes([b1, 126]) + n.to_bytes(2, "big") + payload
    return bytes([b1, 127]) + n.to_bytes(8, "big") + payload


class _FakeServer(threading.Thread):
    """One queued script per accepted connection, in order: connection
    N runs script N — the reconnection test depends on that."""

    def __init__(self):
        super().__init__(daemon=True)
        self.listener = socket.socket()
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen(4)
        self.port = self.listener.getsockname()[1]
        self._lock = threading.Lock()
        self._scripts = []
        self.pongs = []

    def queue_script(self, script):
        with self._lock:
            self._scripts.append(script)

    def run(self):
        while True:
            try:
                conn, _ = self.listener.accept()
            except OSError:
                return
            threading.Thread(target=self._serve, args=(conn,), daemon=True).start()

    def _serve(self, conn):
        conn.settimeout(5)
        request = b""
        while b"\r\n\r\n" not in request:
            request += conn.recv(4096)
        key = next(line.split(b": ")[1] for line in request.split(b"\r\n")
                   if line.startswith(b"Sec-WebSocket-Key"))
        conn.sendall(
            b"HTTP/1.1 101 Switching Protocols\r\n"
            b"Upgrade: websocket\r\nConnection: Upgrade\r\n"
            b"Sec-WebSocket-Accept: " + _accept_key(key.decode()).encode()
            + b"\r\n\r\n")
        with self._lock:
            script = self._scripts.pop(0) if self._scripts else None
        if script is not None:
            script(conn, self)
        try:
            while True:
                data = conn.recv(4096)
                if not data:
                    break
                if data[0] & 0x0F == 0xA:
                    with self._lock:
                        self.pongs.append(data)
        except OSError:
            pass

    def close(self):
        self.listener.close()


class WsObserverTests(unittest.TestCase):
    def setUp(self):
        self.server = _FakeServer()
        self.server.start()
        self.stop = threading.Event()
        self.received = []
        self.thread = threading.Thread(
            target=lambda: comfy_ws.observe(
                "127.0.0.1", self.server.port, self._on_text, self.stop,
                retry_s=0.05),
            daemon=True)
        self.thread.start()

    def tearDown(self):
        self.stop.set()
        self.server.close()

    def _on_text(self, message):
        self.received.append(message)

    def _wait_received(self, count, timeout_s=5):
        deadline = time.monotonic() + timeout_s
        while len(self.received) < count and time.monotonic() < deadline:
            time.sleep(0.02)
        return len(self.received) >= count

    def test_text_message_arrives(self):
        payload = json.dumps({"type": "status", "data": {}}).encode()
        self.server.queue_script(
            lambda conn, srv: conn.sendall(_frame(0x1, payload)))
        self.assertTrue(self._wait_received(1))
        self.assertEqual(self.received[0], payload.decode())

    def test_large_and_fragmented_and_binary(self):
        big = json.dumps({"type": "progress", "data": {"v": "x" * 300}}).encode()
        first = b'{"type": "progress_state", "data"'
        second = b': {"nodes": {}}}'

        def script(conn, srv):
            conn.sendall(_frame(0x2, b"\x89PNG" + b"0" * 200))  # binary: skipped
            conn.sendall(_frame(0x1, big))                       # 126-length path
            conn.sendall(_frame(0x1, first, fin=False))          # fragmented
            conn.sendall(_frame(0x0, second))
        self.server.queue_script(script)
        self.assertTrue(self._wait_received(2))
        self.assertEqual(self.received[0], big.decode())
        self.assertEqual(self.received[1], first.decode() + second.decode())

    def test_ping_is_answered(self):
        marker = threading.Event()

        def script(conn, srv):
            conn.sendall(_frame(0x9, b"ping!"))
            marker.set()
        self.server.queue_script(script)
        self.assertTrue(marker.wait(5))
        deadline = time.monotonic() + 5
        while not self.server.pongs and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertEqual(len(self.server.pongs), 1)
        pong = self.server.pongs[0]
        self.assertEqual(pong[0] & 0x0F, 0xA)
        # client frames are masked (RFC 6455 §5.1)
        self.assertEqual(pong[1] & 0x80, 0x80)

    def test_close_reconnects(self):
        first = b'{"a": 1}'
        second = b'{"b": 2}'

        def script(conn, srv):
            conn.sendall(_frame(0x1, first))
            conn.close()  # the observer must come back for the second
        self.server.queue_script(script)

        def script2(conn, srv):
            conn.sendall(_frame(0x1, second))
        self.server.queue_script(script2)
        self.assertTrue(self._wait_received(2), self.received)
        self.assertEqual(self.received[:2], [first.decode(), second.decode()])


if __name__ == "__main__":
    unittest.main()
