# Contract: SigNoz → Agents Service Webhook

Implements FR-001, FR-002, FR-003, FR-022.

## `POST /webhooks/signoz`

Called by SigNoz when a code-related-tagged alert rule fires for the
Video-Streaming-App.

### Authentication

`X-Signoz-Signature` header: HMAC-SHA256 of the raw request body, keyed by
a shared secret configured on both sides (research.md §9). Requests with a
missing or invalid signature MUST be rejected with `401` before any
incident is created.

### Request Body

```json
{
  "alert_rule_id": "string, required — SigNoz alert rule identifier",
  "alert_rule_tags": ["string, ...", "must include \"code-related\" or the request is accepted but ignored — FR-001"],
  "service": "string, required — affected Video-Streaming-App component",
  "severity": "string, required — as reported by SigNoz",
  "fired_at": "string, required — ISO 8601 timestamp",
  "metric": "string, optional — triggering metric/signal name",
  "raw": "object, required — the full original SigNoz alert payload, stored verbatim for audit"
}
```

### Responses

| Status | Condition | Body |
|---|---|---|
| `202 Accepted` | Signature valid, `alert_rule_tags` includes a code-related tag. An Alert Signal is recorded and either attached to an existing open Incident for the same `service` within the dedup window, or a new Incident is created and enqueued (FR-003, FR-022). | `{ "incident_id": "uuid", "deduplicated": boolean }` |
| `200 OK` | Signature valid but the alert is not tagged code-related. The Alert Signal is recorded for audit but no Incident is created or enqueued (FR-001). | `{ "ignored": true, "reason": "not tagged code-related" }` |
| `400 Bad Request` | Malformed body (missing required field). | `{ "error": "string" }` |
| `401 Unauthorized` | Missing/invalid signature. | `{ "error": "invalid signature" }` |

### Contract test obligations (Constitution Principle II)

- Valid signature + code-related tag → `202`, Incident row created, event
  enqueued on the Redis stream.
- Valid signature + non-code-related tag → `200`, no Incident created, no
  event enqueued.
- Invalid signature → `401`, nothing persisted.
- A second alert for the same `service` within the dedup window while an
  Incident is already open → `202` with `deduplicated: true`, no second
  Incident row created (FR-022).
