# Contract: SigNoz → Agents Service Webhook

Implements FR-001, FR-002, FR-003, FR-022.

## `POST /webhooks/signoz`

Two distinct kinds of caller deliver to this endpoint, in two distinct
shapes — both authenticated, neither trusted by network location alone:

1. **Self-signed callers** (`Video-Streaming-App/lib/reportIncident.js`,
   real crashes and stress-test threshold breaches alike) construct the flat
   JSON body below themselves and HMAC-sign it, since they control the
   request end-to-end.
2. **A real SigNoz alert rule**, delivered by SigNoz's Alertmanager-based
   webhook notifier, which can only send HTTP Basic Auth (no custom
   headers — it cannot compute the HMAC signature) and can only send
   Alertmanager's generic webhook shape, never the flat one.

### Authentication

Either of two credentials verifies a request (research.md §9); the
signature is checked first, and requests satisfying neither MUST be
rejected with `401` before any incident is created:

- `X-Signoz-Signature` header: HMAC-SHA256 of the raw request body, keyed
  by `SIGNOZ_WEBHOOK_SECRET` — used by self-signed callers.
- HTTP Basic Auth (`Authorization: Basic ...`), checked against
  `SIGNOZ_WEBHOOK_BASIC_AUTH_USER`/`SIGNOZ_WEBHOOK_BASIC_AUTH_PASSWORD` —
  the only mechanism a real SigNoz alert rule's webhook channel supports.

### Request Body

Self-signed callers send this flat shape directly:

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

A real SigNoz alert rule instead sends Alertmanager's generic webhook shape
(`{status, receiver, commonLabels, alerts: [{labels, annotations,
startsAt, ...}], ...}`). The handler detects this by the presence of
`alerts` and normalizes it into the flat shape above before the rest of the
pipeline runs: `alert_rule_id` from `labels.ruleId` (falling back to
`labels.alertname`), `service` from a `service` label (falling back to the
single monitored service, `video-streaming-app-backend` — spec.md
Assumptions), `severity` from `labels.severity`, `fired_at` from
`startsAt`. Attaching the dedicated "RCA" webhook channel to an alert rule
*is* the code-related opt-in for this path — `alert_rule_tags` is always
`["code-related"]` for a normalized delivery, since Alertmanager has no
equivalent free-form tag-list concept to check instead. A batched delivery
(several firing alerts sharing group labels) uses only the first alert;
alert rules feeding this pipeline should stay scoped one rule per concern.
A `status: "resolved"` notification (Alertmanager's `send_resolved`) is
accepted and ignored — no incident is created or mutated, since nothing in
this pipeline reverses on an alert clearing.

### Responses

| Status | Condition | Body |
|---|---|---|
| `202 Accepted` | Credentials valid, `alert_rule_tags` includes a code-related tag. An Alert Signal is recorded and either attached to an existing open Incident for the same `service` within the dedup window, or a new Incident is created and enqueued (FR-003, FR-022). | `{ "incident_id": "uuid", "deduplicated": boolean }` |
| `200 OK` | Credentials valid but the alert is not tagged code-related, or is a resolved notification. The Alert Signal is recorded for audit (code-related case only) but no Incident is created or enqueued (FR-001). | `{ "ignored": true, "reason": "string" }` |
| `400 Bad Request` | Malformed body (missing required field after normalization). | `{ "error": "string" }` |
| `401 Unauthorized` | Neither the signature nor Basic Auth credential verifies. | `{ "error": "invalid credentials" }` |

### Contract test obligations (Constitution Principle II)

- Valid signature + code-related tag → `202`, Incident row created, event
  enqueued on the Redis stream.
- Valid signature + non-code-related tag → `200`, no Incident created, no
  event enqueued.
- Valid Basic Auth with no signature → `202` (real SigNoz delivery path).
- Invalid signature and no/invalid Basic Auth → `401`, nothing persisted.
- A real Alertmanager-shaped payload (`alerts: [...]`) is normalized and
  creates an Incident; a `resolved`-status delivery is ignored; a batch of
  several alerts uses only the first.
- A second alert for the same `service` within the dedup window while an
  Incident is already open → `202` with `deduplicated: true`, no second
  Incident row created (FR-022).
