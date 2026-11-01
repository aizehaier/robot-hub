"""SerialTransport tests using a fake serial object (no real COM port)."""

import time

import serial

from adapters.serial_biped.transport import CLOSED, SerialTransport


class FakeSerial:
    def __init__(self, chunks=(), in_waiting=0):
        self._chunks = list(chunks)
        self.in_waiting = in_waiting
        self.writes = []
        self.closed = False

    def read(self, n=1):
        if not self._chunks:
            time.sleep(0.01)  # simulate real serial read timeout; avoid busy-loop
            return b""
        item = self._chunks.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def close(self):
        self.closed = True

    def write(self, data):
        self.writes.append(data)


def _transport(fake, queue_size=8):
    return SerialTransport(
        "TEST", 460800, read_timeout=0.05, queue_size=queue_size,
        serial_factory=lambda: fake,
    )


def test_read_and_bytes_received():
    fake = FakeSerial(chunks=[b"hello\n", b"world\n"])
    t = _transport(fake)
    t.open()
    time.sleep(0.2)
    t.close()
    assert t.bytes_received == len(b"hello\nworld\n")
    assert fake.closed


def test_close_delivers_closed_sentinel():
    fake = FakeSerial(chunks=[])
    t = _transport(fake)
    t.open()
    time.sleep(0.1)
    t.close()
    # drain buffered data; must eventually see CLOSED (not block forever)
    while True:
        item = t.get_chunk()
        if item is CLOSED:
            break


def test_unplug_sets_error():
    fake = FakeSerial(chunks=[b"data\n", serial.SerialException("device unplugged")])
    t = _transport(fake)
    t.open()
    time.sleep(0.3)
    assert t.last_error is not None
    t.close()


def test_queue_full_drops_chunks():
    fake = FakeSerial(chunks=[b"x" * 10 for _ in range(20)])
    t = _transport(fake, queue_size=1)  # tiny queue forces drops
    t.open()
    time.sleep(0.3)
    t.close()
    assert t.dropped_chunks > 0


def test_read_only_no_write():
    fake = FakeSerial(chunks=[b"data\n"])
    t = _transport(fake)
    t.open()
    time.sleep(0.2)
    t.close()
    assert fake.writes == []  # the transport never wrote to the serial port


def test_close_signals_is_closed_even_when_queue_full():
    fake = FakeSerial(chunks=[b"x" * 10 for _ in range(10)])
    t = _transport(fake, queue_size=1)  # queue full -> CLOSED sentinel may fail
    t.open()
    time.sleep(0.3)
    t.close()
    # shutdown is signalled via _ended (is_closed), independent of the sentinel
    assert t.is_closed
