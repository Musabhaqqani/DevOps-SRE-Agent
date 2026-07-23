import json
from typing import Any

import redis.asyncio as redis

STREAM_NAME = "incidents:events"


class EventBus:
    """Redis Streams producer/consumer wrapper around `incidents:events`.
    Consumer groups give at-least-once, resumable delivery (Constitution
    Principle IV) — an unacked message stays in a group's pending entries list
    until a consumer acks it, so a crashed/restarted worker can pick up
    exactly where it left off rather than losing or duplicating incident
    events."""

    def __init__(self, redis_client: redis.Redis) -> None:
        self._redis = redis_client

    async def publish(self, event_type: str, payload: dict[str, Any]) -> bytes:
        fields = {"event_type": event_type, "payload": json.dumps(payload)}
        return await self._redis.xadd(STREAM_NAME, fields)

    async def ensure_consumer_group(self, group: str) -> None:
        try:
            await self._redis.xgroup_create(STREAM_NAME, group, id="0", mkstream=True)
        except redis.ResponseError as exc:
            if "BUSYGROUP" not in str(exc):
                raise

    async def read(
        self, group: str, consumer: str, count: int = 10, block_ms: int = 5000
    ) -> list[tuple[bytes, dict[str, Any]]]:
        await self.ensure_consumer_group(group)
        response = await self._redis.xreadgroup(
            group, consumer, {STREAM_NAME: ">"}, count=count, block=block_ms
        )
        events: list[tuple[bytes, dict[str, Any]]] = []
        for _stream_name, messages in response or []:
            for message_id, fields in messages:
                event_type = fields[b"event_type"].decode()
                payload = json.loads(fields[b"payload"])
                events.append((message_id, {"event_type": event_type, "payload": payload}))
        return events

    async def ack(self, group: str, message_id: bytes) -> None:
        await self._redis.xack(STREAM_NAME, group, message_id)
