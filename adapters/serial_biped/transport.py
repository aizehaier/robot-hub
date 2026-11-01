"""Blocking serial transport bridged to asyncio via a bounded queue.

pyserial is synchronous/blocking, so it must NOT run on the FastAPI event loop.
A dedicated worker thread reads the port and pushes raw byte chunks into a
bounded ``queue.Queue``; the async consumer drains it via ``asyncio.to_thread``.

Bounded-buffer policy: when the queue is full the producer drops the newest
chunk (counted in ``dropped_chunks``). This only happens if the async consumer
falls behind; under normal 50 Hz load the consumer keeps up and nothing drops.

Strictly read-only: this transport never writes to the serial port.
"""

import queue
import threading

import serial

CLOSED = object()  # sentinel delivered once the transport has ended


class SerialTransport:
    def __init__(
        self,
        port: str,
        baudrate: int,
        *,
        read_timeout: float = 0.1,
        queue_size: int = 64,
        serial_factory=None,
    ) -> None:
        self.port = port
        self.baudrate = baudrate
        self.read_timeout = read_timeout
        self.queue_size = queue_size
        self._serial_factory = serial_factory or (
            lambda: serial.Serial(port, baudrate, timeout=read_timeout)
        )
        self._queue: queue.Queue = queue.Queue(maxsize=queue_size)
        self._serial = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._bytes_received = 0
        self._dropped_chunks = 0
        self._last_error: str | None = None
        self._ended = threading.Event()

    # --- stats (thread-safe) ---
    @property
    def bytes_received(self) -> int:
        with self._lock:
            return self._bytes_received

    @property
    def dropped_chunks(self) -> int:
        with self._lock:
            return self._dropped_chunks

    @property
    def last_error(self) -> str | None:
        with self._lock:
            return self._last_error

    @property
    def is_closed(self) -> bool:
        """True once the worker thread has exited (clean close or error)."""
        return self._ended.is_set()

    def open(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            raise RuntimeError("previous transport thread is still running")
        # Fresh queue + per-session counters: old session data must not leak in.
        self._queue = queue.Queue(maxsize=self.queue_size)
        with self._lock:
            self._bytes_received = 0
            self._dropped_chunks = 0
            self._last_error = None
        self._ended.clear()
        self._serial = self._serial_factory()
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="serial-transport", daemon=True)
        self._thread.start()

    def close(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            if self._thread.is_alive():
                self._set_error("transport thread did not stop cleanly within 2s")
            self._thread = None
        if self._serial is not None:
            try:
                self._serial.close()
            except Exception:
                pass
            self._serial = None

    def drain(self) -> None:
        """Drop any buffered bytes (used when starting a fresh session)."""
        try:
            while True:
                self._queue.get_nowait()
        except queue.Empty:
            pass

    def get_chunk(self):
        """Blocking: return the next byte chunk, or ``CLOSED`` when done."""
        return self._queue.get()

    def get_chunk_nowait(self):
        """Non-blocking: return the next chunk, ``CLOSED``, or ``None`` if empty."""
        try:
            return self._queue.get_nowait()
        except queue.Empty:
            return None

    # --- internal (worker thread) ---
    def _run(self) -> None:
        try:
            while not self._stop.is_set():
                try:
                    data = self._serial.read(self._serial.in_waiting or 1)
                except (serial.SerialException, OSError) as exc:
                    self._set_error(f"serial read error: {exc}")
                    break
                if not data:
                    continue  # read timeout
                with self._lock:
                    self._bytes_received += len(data)
                try:
                    self._queue.put_nowait(data)
                except queue.Full:
                    with self._lock:
                        self._dropped_chunks += 1
        finally:
            # Signal shutdown independently of the queue: the consumer also
            # checks ``is_closed``, so shutdown never depends on this sentinel
            # actually being enqueued (it can fail when the queue is full).
            self._ended.set()
            try:
                self._queue.put(CLOSED, timeout=1.0)
            except queue.Full:
                pass

    def _set_error(self, message: str) -> None:
        with self._lock:
            self._last_error = message
