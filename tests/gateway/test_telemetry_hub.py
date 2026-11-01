"""Telemetry subscription tests (producer fan-out, bounded queues)."""

import asyncio

import pytest

from adapters.mock_biped.adapter import MockBipedAdapter
from robot_hub.gateway.telemetry import TelemetryClosed, TelemetryHub


@pytest.fixture
async def connected():
    adapter = MockBipedAdapter()
    hub = TelemetryHub()
    await adapter.connect()
    hub.attach(adapter)
    yield adapter, hub
    hub.detach(adapter)
    await adapter.disconnect()


async def test_multiple_subscribers_receive_frames(connected):
    adapter, hub = connected
    s1 = hub.subscribe(adapter.robot_id, maxsize=8)
    s2 = hub.subscribe(adapter.robot_id, maxsize=8)
    f1 = await asyncio.wait_for(s1.receive(), timeout=1.0)
    f2 = await asyncio.wait_for(s2.receive(), timeout=1.0)
    assert f1.seq >= 1 and f2.seq >= 1


async def test_single_adapter_callback_regardless_of_subscribers(connected):
    adapter, hub = connected
    for _ in range(3):
        hub.subscribe(adapter.robot_id, maxsize=4)
    # one fan-out callback on the adapter, not one per subscriber
    assert len(adapter._telemetry_subscribers) == 1


async def test_slow_subscriber_does_not_block_others(connected):
    adapter, hub = connected
    slow = hub.subscribe(adapter.robot_id, maxsize=2)
    fast = hub.subscribe(adapter.robot_id, maxsize=8)
    await asyncio.sleep(0.2)  # let the slow queue fill and drop
    assert slow.dropped > 0
    frame = await asyncio.wait_for(fast.receive(), timeout=1.0)
    assert frame.seq >= 1


async def test_drop_oldest_keeps_queue_bounded(connected):
    adapter, hub = connected
    sub = hub.subscribe(adapter.robot_id, maxsize=4)
    await asyncio.sleep(0.3)
    assert sub.dropped > 0
    assert sub.pending <= 4


async def test_disconnect_closes_subscription(connected):
    adapter, hub = connected
    sub = hub.subscribe(adapter.robot_id, maxsize=8)
    await asyncio.wait_for(sub.receive(), timeout=1.0)
    hub.detach(adapter)
    await adapter.disconnect()
    with pytest.raises(TelemetryClosed):
        await sub.receive()


async def test_unsubscribe_releases_subscription(connected):
    adapter, hub = connected
    sub = hub.subscribe(adapter.robot_id, maxsize=8)
    assert hub.active_subscriptions(adapter.robot_id) == 1
    hub.unsubscribe(sub)
    assert hub.active_subscriptions(adapter.robot_id) == 0
