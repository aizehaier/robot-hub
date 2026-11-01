"""Telemetry subscription and fan-out.

The adapter's own telemetry loop is the single producer. This hub fans each
frame out to any number of subscribers, each with its own bounded queue, so a
slow subscriber cannot block others or the producer.

Queue policy: **drop-oldest** when full -- the newest frame is always kept and
dropped frames are counted per subscription.
"""

import asyncio
from collections.abc import Callable

from ..core import TelemetryFrame
from ..device.adapter import DeviceAdapter

DEFAULT_QUEUE_SIZE = 64

_END = object()  # sentinel signalling end of stream (device disconnected)


class TelemetryClosed(Exception):
    """Raised when a subscription ends because the device disconnected."""


class TelemetrySubscription:
    """One consumer's bounded queue of telemetry frames."""

    def __init__(self, robot_id: str, maxsize: int) -> None:
        self.robot_id = robot_id
        self.maxsize = maxsize
        self._queue: asyncio.Queue = asyncio.Queue(maxsize=maxsize)
        self._dropped = 0
        self._closed = False

    @property
    def dropped(self) -> int:
        """Number of frames dropped due to a full queue (slow consumer)."""
        return self._dropped

    @property
    def pending(self) -> int:
        """Number of frames currently waiting in the queue."""
        return self._queue.qsize()

    def put(self, frame: TelemetryFrame) -> None:
        """Non-blocking push from the producer; drop-oldest when full."""
        if self._closed:
            return
        if self._queue.full():
            try:
                self._queue.get_nowait()
            except asyncio.QueueEmpty:
                pass
            self._dropped += 1
        try:
            self._queue.put_nowait(frame)
        except asyncio.QueueFull:
            self._dropped += 1

    def close(self) -> None:
        """Signal end of stream (device disconnected)."""
        if self._closed:
            return
        self._closed = True
        while self._queue.full():
            try:
                self._queue.get_nowait()
            except asyncio.QueueEmpty:
                break
            self._dropped += 1
        self._queue.put_nowait(_END)

    async def receive(self) -> TelemetryFrame:
        """Await the next frame; raises ``TelemetryClosed`` at end of stream."""
        item = await self._queue.get()
        if item is _END:
            raise TelemetryClosed(self.robot_id)
        return item

    def __aiter__(self) -> "TelemetrySubscription":
        return self

    async def __anext__(self) -> TelemetryFrame:
        try:
            return await self.receive()
        except TelemetryClosed:
            raise StopAsyncIteration


class TelemetryHub:
    """Fans out a device's telemetry to multiple bounded subscriptions."""

    def __init__(self, default_queue_size: int = DEFAULT_QUEUE_SIZE) -> None:
        self.default_queue_size = default_queue_size
        self._subs: dict[str, set[TelemetrySubscription]] = {}
        self._callbacks: dict[str, Callable[[TelemetryFrame], None]] = {}

    def attach(self, adapter: DeviceAdapter) -> None:
        """Register the fan-out callback on a connected adapter."""
        robot_id = adapter.robot_id
        if robot_id in self._callbacks:
            return
        callback = self._make_callback(robot_id)
        self._callbacks[robot_id] = callback
        adapter.subscribe(callback)

    def detach(self, adapter: DeviceAdapter) -> None:
        """Unregister the callback and close all subscriptions for the device."""
        robot_id = adapter.robot_id
        callback = self._callbacks.pop(robot_id, None)
        if callback is not None:
            adapter.unsubscribe(callback)
        for sub in self._subs.pop(robot_id, set()):
            sub.close()

    def subscribe(
        self, robot_id: str, maxsize: int | None = None
    ) -> TelemetrySubscription:
        sub = TelemetrySubscription(robot_id, maxsize or self.default_queue_size)
        self._subs.setdefault(robot_id, set()).add(sub)
        return sub

    def unsubscribe(self, sub: TelemetrySubscription) -> None:
        self._subs.get(sub.robot_id, set()).discard(sub)

    def active_subscriptions(self, robot_id: str | None = None) -> int:
        """Number of active subscriptions (optionally filtered by robot)."""
        if robot_id is None:
            return sum(len(s) for s in self._subs.values())
        return len(self._subs.get(robot_id, set()))

    def _make_callback(
        self, robot_id: str
    ) -> Callable[[TelemetryFrame], None]:
        def fanout(frame: TelemetryFrame) -> None:
            for sub in self._subs.get(robot_id, set()):
                sub.put(frame)

        return fanout
