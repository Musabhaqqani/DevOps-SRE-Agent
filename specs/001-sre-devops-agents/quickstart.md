# Quickstart: Autonomous SRE & DevOps Incident Response Agents

Validates the feature end-to-end once implemented, per the acceptance
scenarios in spec.md. This is a validation/run guide, not an implementation
reference — see data-model.md and contracts/ for the shapes involved.

## Prerequisites

- Existing Video-Streaming-App backend and Neon Postgres reachable (this
  feature adds tables to the same database — see data-model.md).
- Docker + Docker Compose installed for local composition (research.md
  §10); no separately running Redis needed locally — Compose provisions
  it.
- `agents-service/.env` populated: Neon connection string, SigNoz webhook
  shared secret, GitHub App/PAT credentials scoped per research.md §5.
  `REDIS_URL` and `DOCKER_HOST` are set by `docker-compose.yml`, not
  `.env` — see contracts/aws-infra.md's environment table.

## 1. Start the full stack with Docker Compose

```bash
docker compose up --build
```

Expected: one command brings up the agents-service API, its worker, Redis,
and the existing Node backend + frontend dev server together. Logs show
the agents-service API booting with a successful Neon connection, a
successful Redis connection to the Compose `redis` service, and a Graphify
graph load/build against the mounted Video-Streaming-App repository
checkout. This is the same set of application containers/images that run
in AWS (contracts/aws-infra.md) — only where `REDIS_URL`/`DATABASE_URL`
point, and how sandboxes are executed, differs by environment.

To run the agents-service API on its own instead (e.g. for faster
iteration against an already-running Compose `redis` + Node backend):

```bash
cd agents-service
uv sync   # or pip install -e . — dependency manager finalized in tasks.md
uv run uvicorn app.main:app --reload --port 9000
```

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

## 5. Confirm the stress-testing platform (User Story 3)

Approving a PR (step 4) now resolves the incident directly — there is no
further deploy step to confirm. Instead, trigger each real stress-test
scenario against the running node-backend:

```bash
curl -X POST http://localhost:8000/api/v1/dev/stress-test/run \
  -H "Content-Type: application/json" \
  -d '{"scenario": "cpu", "durationSeconds": 10, "concurrency": 20}'
```

**Expected outcome** (spec.md Acceptance Scenario 3.1, 3.4): `200 OK` with a
summary of what actually happened — real `requests`, `errors`, `errorRate`,
`avgLatencyMs`, `p95LatencyMs`. Repeat with `"scenario"` set to `memory`,
`latency`, and `error`.

If a run's real metrics breach its scenario's threshold (Acceptance
Scenario 3.2), the summary includes `incidentReported: true` and an
`incidentId`, and the Incidents page shows a new incident — created through
the exact same real-time path (`lib/reportIncident.js` → signed webhook) a
genuine production failure uses, within SC-004's 1-minute window. A run that
doesn't breach its threshold (Acceptance Scenario 3.3) returns
`incidentReported: false` and creates no incident.

## 6. Confirm the escalation path

Force three consecutive validation failures for one incident (or three
reviewer rejections). Expected: `attempt_count` reaches 3, incident status
becomes `escalated`, `escalated_at` is set, and a notification fires on the
configured human/on-call channel (FR-013, FR-025, SC-006).

## 7. Validate the AWS infrastructure (Terraform)

```bash
cd infra/environments/dev
terraform init
terraform validate
terraform plan
```

Expected: `validate` passes with no errors; `plan` shows the full set of
resources from research.md §11–§13 (VPC, ECS Fargate services, EC2 sandbox
pool ASG, ElastiCache, ECR, Secrets Manager entries) with no unexpected
diffs against the last applied state. Applying (`terraform apply`, run
deliberately, not part of this validation pass) should produce the outputs
listed in contracts/aws-infra.md (`agents_api_url`, `ecr_repository_url`,
`redis_endpoint`, `sandbox_pool_asg_name`, `secrets_arns`) — confirm the
frontend, pointed at `agents_api_url` instead of `localhost:9000`, can
repeat steps 3–6 above against the deployed AWS environment with identical
outcomes, proving the "same image, different environment" contract holds.

## Success

All seven steps above matching their expected outcomes constitutes an
end-to-end validation of User Stories 1–3, the constitution-mandated
honesty guarantee (every status shown on the Incidents page traces back to
a real, persisted state transition — data-model.md, never a fabricated
client-side value), and this revision's infrastructure contract: the same
containers run unmodified in Docker Compose and in the Terraform-provisioned
AWS environment.
