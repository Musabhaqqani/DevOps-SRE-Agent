from app.orchestration.event_bus import EventBus


async def test_published_event_is_durably_readable_by_a_new_consumer_group(fake_redis):
    bus = EventBus(fake_redis)
    await bus.publish("incident_created", {"incident_id": "abc-123"})

    # A worker crash/restart means a fresh consumer group with no memory of
    # what's already been delivered — the stream itself must still hold the
    # event so recovery re-queues from real persisted state, not from
    # nothing (Constitution Principle IV, mirroring recoverOrphanedJobs.js).
    events = await bus.read(group="agents-workers-restarted", consumer="worker-1")

    assert len(events) == 1
    message_id, event = events[0]
    assert event["event_type"] == "incident_created"
    assert event["payload"] == {"incident_id": "abc-123"}

    await bus.ack("agents-workers-restarted", message_id)


async def test_unacked_event_remains_pending_for_the_same_group(fake_redis):
    bus = EventBus(fake_redis)
    await bus.publish("incident_created", {"incident_id": "abc-456"})

    first_read = await bus.read(group="agents-workers", consumer="worker-1")
    assert len(first_read) == 1

    # Without an ack, a re-read with a new consumer id in the SAME group must
    # not see it again via ">" (it's only delivered once per group until
    # acked or explicitly reclaimed) — durability lives in the pending
    # entries list, not in redelivery-by-default.
    second_read = await bus.read(group="agents-workers", consumer="worker-2")
    assert second_read == []
