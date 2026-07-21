# Quickstart: Autonomous SRE & DevOps Incident Response Agents

Validates the feature end-to-end once implemented, per the acceptance
scenarios in spec.md. This is a validation/run guide, not an implementation
reference — see data-model.md and contracts/ for the shapes involved.

## Prerequisites

- Existing Video-Streaming-App backend and Neon Postgres reachable (this
  feature adds tables to the same database — see data-model.md).
- Redis reachable (same instance the Node backend's BullMQ already uses).
- `agents-service/.env` populated: Neon connection string, Redis URL,
  SigNoz webhook shared secret, GitHub App/PAT credentials scoped per
  research.md §5, Docker socket access for sandbox provisioning.
- Docker available on the host running `agents-service` (sandbox
  containers).

## 1. Start the agents service

```bash
cd agents-service
uv sync   # or pip install -e . — dependency manager finalized in tasks.md
uv run uvicorn app.main:app --reload --port 9000
```

Expected: service starts, logs a successful Neon connection, Redis
connection, and Graphify graph load/build against the Video-Streaming-App
repository checkout.

## 2. Point the frontend at it

```bash
cd Video-Streaming-App/frontend/streaming-application
npm run dev
```

Expected: the sidebar now shows an "Incidents" entry (new icon) alongside
the existing "Library" and "Uploads" entries. Navigating to it loads the
Incidents page via `GET /incidents` (empty list on a fresh install).

## 3. Simulate a qualifying SigNoz alert (User Story 1)

```bash
curl -X POST http://localhost:9000/webhooks/signoz \
  -H "Content-Type: application/json" \
  -H "X-Signoz-Signature: <valid HMAC per contracts/signoz-webhook.md>" \
  -d '{
    "alert_rule_id": "upload-5xx-rate",
    "alert_rule_tags": ["code-related"],
    "service": "video-streaming-app-backend",
    "severity": "critical",
    "fired_at": "2026-07-21T12:00:00Z",
    "raw": {}
  }'
```

**Expected outcome** (spec.md Acceptance Scenario 1.1–1.3):
- Response `202 Accepted` with an `incident_id`.
- The Incidents page shows a new incident, status progressing
  `received → analyzing` within the bounded window without any manual
  step.
- Once analysis completes, the incident detail view shows a recorded root
  cause summary and a Fix Proposal with `validation_result: passed`.

## 4. Confirm the review gate (User Story 2)

Once a Fix Proposal passes validation:

**Expected outcome** (spec.md Acceptance Scenario 2.1–2.4):
- A pull request appears on the Video-Streaming-App repository, its
  description containing the incident ID and root cause summary
  (`GET /incidents/:id` → `pull_request.github_pr_url`).
- The Reviewer Agent records an approve/reject decision
  (`pull_request.review_decision`) with rationale within the same bounded
  window.
- If rejected, verify a second Fix Proposal (`attempt_number: 2`) appears
  and the incident detail's `state_history` shows `reviewed →
  fix_proposed`.

## 5. Confirm autonomous deploy + failure routing (User Story 3)

Merge the approved PR (or simulate via the callback contract directly):

```bash
curl -X POST http://localhost:9000/callbacks/deployment-result \
  -H "Authorization: Bearer <deploy pipeline token>" \
  -H "Content-Type: application/json" \
  -d '{
    "deployment_id": "<from incident detail>",
    "github_actions_run_id": "12345",
    "status": "succeeded"
  }'
```

**Expected outcome** (spec.md Acceptance Scenario 3.1): incident status
reaches `resolved` with no manual pipeline trigger having been run.

Then simulate a code-caused failure and a config-caused failure using the
same endpoint with `"status": "failed"` and different `failed_step`
values (contracts/watchdog-callback.md), and confirm:

- Code-caused → incident's `state_history` shows `deploying → analyzing`
  (SC-004: within 5 minutes).
- Config-caused → incident's `state_history` shows `deploying →
  fix_proposed`, skipping a full RCA re-run.

## 6. Confirm the escalation path

Force three consecutive validation failures for one incident (or three
reviewer rejections). Expected: `attempt_count` reaches 3, incident status
becomes `escalated`, `escalated_at` is set, and a notification fires on the
configured human/on-call channel (FR-013, FR-025, SC-006).

## Success

All six steps above matching their expected outcomes constitutes an
end-to-end validation of User Stories 1–3 and the constitution-mandated
honesty guarantee: every status shown on the Incidents page traces back to
a real, persisted state transition (data-model.md), never a fabricated
client-side value.
