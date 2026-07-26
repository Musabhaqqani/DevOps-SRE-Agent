# Quickstart

Practical run commands for all three codebases in this repo:
`agents-service` (Python/FastAPI), `Video-Streaming-App` (Node backend +
React frontend). For what the system does, see [README.md](./README.md)
(architecture) and [specs/001-sre-devops-agents/](./specs/001-sre-devops-agents/)
(spec/plan/tasks). For acceptance-scenario validation, see
[specs/001-sre-devops-agents/quickstart.md](./specs/001-sre-devops-agents/quickstart.md).

## Prerequisites

- [Docker](https://www.docker.com/) + Docker Compose (either option below uses it — the
  agents-service provisions sandbox containers via the Docker socket)
- [uv](https://docs.astral.sh/uv/) (Python 3.12) for `agents-service`
- [Node.js](https://nodejs.org/) v18+ for the Node backend and frontend
- [FFMPEG](https://ffmpeg.org/download.html) on your `PATH`, for the Node backend's transcoding
- A Neon Postgres connection string (same "VOD" project both `agents-service` and the
  Node backend use)

## 1. Configure environment files

```bash
cp agents-service/.env.example agents-service/.env
cp Video-Streaming-App/.env.example Video-Streaming-App/.env
```

Fill in at minimum:
- `agents-service/.env`: `DATABASE_URL`, `SIGNOZ_WEBHOOK_SECRET`, `GITHUB_APP_ID`,
  `GITHUB_APP_PRIVATE_KEY` (`REDIS_URL`/`DOCKER_HOST`/`SIGNOZ_API_URL` are set by
  `docker-compose.yml`). `SIGNOZ_API_TOKEN` is provisioned in step 3 below, once SigNoz
  itself is running.
- `Video-Streaming-App/.env`: `DATABASE_URL`, storage credentials
  (`APPLICATION_KEY_ID`, `APPLICATION_KEY`, `BUCKET_ID`, `BUCKET_NAME`), and
  `TRANSCODE_LAMBDA_URL`/`TRANSCODE_TRIGGER_SECRET` (the AWS Lambda that replaced
  the old GitHub Actions transcoding workflow — see `infra/README.md`)

## 2. Create the database tables (first run only)

`agents-api` will crash-loop on startup if these don't exist yet — nothing creates them
automatically:

```bash
cd agents-service
uv sync --extra dev
uv run --env-file .env python -m app.models.migrations.create_all
```

## 3. Start observability (SigNoz + OTel Collector)

A real, local SigNoz instance — not a stub — is what the Log Agent queries for evidence,
and what `node-backend` sends traces/logs to. It's a separate Compose project so it can
be left running across `docker compose down`/`up` cycles of the app stack:

```bash
docker compose -f observability/docker-compose.yml up -d
```

Wait for it to come up (`docker compose -f observability/docker-compose.yml ps` — `signoz`
should show `healthy`), then open http://localhost:8080 and create the first admin
account (email + password ≥12 chars, upper/lower/number/symbol). This first-run signup
is a one-time thing — SigNoz refuses `/api/v1/register` once an org exists.

The Log Agent authenticates as a **service account** (long-lived API key), not a user
login (those JWTs expire in 30 minutes). Log in first to get a session token, then create
the service account and key:

```bash
TOKEN=$(curl -sS -X POST http://localhost:8080/api/v2/sessions/email_password \
  -H 'Content-Type: application/json' \
  -d '{"email":"<your admin email>","password":"<your admin password>","orgId":"<orgId from registration>"}' \
  | python3 -c "import json,sys; print(json.load(sys.stdin)['data']['accessToken'])")

SA_ID=$(curl -sS -X POST http://localhost:8080/api/v1/service_accounts \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"name":"rca-log-agent"}' | python3 -c "import json,sys; print(json.load(sys.stdin)['data']['id'])")

VIEWER_ROLE=$(curl -sS http://localhost:8080/api/v1/roles -H "Authorization: Bearer $TOKEN" \
  | python3 -c "import json,sys; print(next(r['id'] for r in json.load(sys.stdin)['data'] if r['name']=='signoz-viewer'))")

curl -sS -X POST "http://localhost:8080/api/v1/service_accounts/$SA_ID/roles" \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -d "{\"id\":\"$VIEWER_ROLE\"}"

curl -sS -X POST "http://localhost:8080/api/v1/service_accounts/$SA_ID/keys" \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -d '{"name":"rca-log-agent-key"}'
```

Put the `key` from the last response into `agents-service/.env` as `SIGNOZ_API_TOKEN`.

## 4. Run everything

**Backend + Redis — Docker Compose:**

```bash
docker compose up --build agents-api agents-worker node-backend redis
```

`agents-worker` is what actually *runs* incidents (RCA → Fixer → sandbox validation →
retry/escalation) — `agents-api` only creates them. Both join the `signoz-net` network
created in step 3, so start the observability stack first — `agents-worker` needs it to
reach `signoz:8080` and `node-backend` needs `otel-collector:4317`/`4318`.

**Frontend — native (not Docker):**

```bash
cd Video-Streaming-App/frontend/streaming-application
npm install
npm run dev
```

| Service | How | URL |
|---|---|---|
| Frontend | native `npm run dev` | http://localhost:5173 |
| Node backend API | Docker | http://localhost:8000 |
| agents-service API | Docker | http://localhost:9000 |
| Redis | Docker | localhost:6379 |

Stop the Docker services with `Ctrl+C` (or `docker compose down` to also remove the
containers); stop the frontend with `Ctrl+C` in its own terminal.

> **macOS + Colima note**: if this repo lives under `~/Desktop`, `~/Documents`, or
> `~/Downloads`, `docker compose up --build` (i.e. including the `frontend` service)
> will fail with `mkdir ...: operation not permitted` — macOS's Full Disk Access
> protection blocks Colima's VM from bind-mounting those folders live, which is what
> the `frontend` service's hot-reload volume needs. The split commands above route
> around it entirely (no system settings changes needed) and are the supported path
> on macOS+Colima. If you're not on macOS+Colima, or your repo isn't under one of
> those protected folders, plain `docker compose up --build` (all four services) works
> too.

## 5. Run each service individually (faster iteration)

Use this instead of Compose when working on one piece at a time. Each service still
needs Redis reachable — either start it standalone (`docker run -itd -p 6379:6379 redis`)
or run `docker compose up redis` and point the others at it.

### agents-service (Python backend)

```bash
cd agents-service

uv sync --extra dev              # install dependencies

# one-time / after a model change: create the Postgres tables
uv run python -m app.models.migrations.create_all

# API server (reload on change)
uv run uvicorn app.main:app --reload --port 9000

# background worker (separate terminal)
uv run python -m app.worker
```

### Video-Streaming-App (Node backend)

```bash
cd Video-Streaming-App

npm install
npm start                        # runs the API (index.js) + transcode worker together
```

Runs at http://localhost:8000.

### Frontend

```bash
cd Video-Streaming-App/frontend/streaming-application

npm install
npm run dev
```

Runs at http://localhost:5173, proxying `/api` → the Node backend (`:8000`, this also
covers the stress-test endpoint) and `/incidents`, `/pull-requests` → the agents-service
(`:9000`).

## 6. Tests & lint

```bash
# agents-service
cd agents-service
uv run pytest                    # test suite
uv run ruff check .              # lint

# frontend
cd Video-Streaming-App/frontend/streaming-application
npm test                         # vitest run
npm run lint                     # eslint
```

CI runs these same commands on every PR
(`.github/workflows/agents-service-ci.yml`, `.github/workflows/frontend-ci.yml`).

## 7. Simulate a SigNoz alert

With the agents-service running (Compose or standalone) and `SIGNOZ_WEBHOOK_SECRET` set:

```bash
SECRET=<value of SIGNOZ_WEBHOOK_SECRET in agents-service/.env>
BODY='{"alert_rule_id":"upload-5xx-rate","alert_rule_tags":["code-related"],"service":"video-streaming-app-backend","severity":"critical","fired_at":"2026-07-21T12:00:00Z","raw":{}}'
SIGNATURE=$(printf '%s' "$BODY" | openssl dgst -sha256 -hmac "$SECRET" | sed 's/^.* //')

curl -X POST http://localhost:9000/webhooks/signoz \
  -H "Content-Type: application/json" \
  -H "X-Signoz-Signature: $SIGNATURE" \
  -d "$BODY"
```

Expect `202 Accepted` with an `incident_id`. With `agents-worker` running, that incident
gets picked up and actually processed within a few seconds — poll it to watch the real
cycle happen:

```bash
curl -s http://localhost:9000/incidents/<incident_id> | python3 -m json.tool
```

`state_history` will show it moving `received → analyzing → fix_proposed → validating`
(RCA ran for real against whatever error logs SigNoz actually has for
`video-streaming-app-backend` in the lookback window — trigger a real one first, e.g.
`curl -X POST http://localhost:8000/api/v1/updateVideoStatus?videoId=not-a-valid-uuid\&status=queued`,
and give SigNoz a few seconds to ingest it — and `root_cause_summary` reflects it), then
either loop back to `fix_proposed` and retry, or
— on a fresh checkout with no `GITHUB_OWNER`/`GITHUB_REPO`/`GITHUB_APP_INSTALLATION_ID`
configured, or no real test suite for the sandbox to validate against — exhaust 3
attempts and land on `escalated`, with an `incident.escalated` line in `agents-worker`'s
logs (`docker compose logs agents-worker`). That's expected, not a bug — see the note
below. The incident is also visible on the frontend's Incidents page.

## 8. Or trigger a real incident via the stress-testing platform

Instead of hand-signing a webhook payload, fire real load at `node-backend` and let a
genuine threshold breach report itself:

```bash
curl -X POST http://localhost:8000/api/v1/dev/stress-test/run \
  -H "Content-Type: application/json" \
  -d '{"scenario": "error", "durationSeconds": 10, "concurrency": 20}'
```

`scenario` is one of `cpu`, `memory`, `latency`, `error`. The response is a real run
summary (`requests`, `errors`, `errorRate`, `avgLatencyMs`, `p95LatencyMs`); if the
scenario's threshold is breached, `incidentReported: true` and `incidentId` are set, and
the same real-time path `node-backend`'s crash reporter uses (`lib/reportIncident.js` →
signed webhook) creates a real incident — same as step 7, but from genuine induced load
instead of a hand-crafted alert. Requires `AGENTS_API_URL`/`SIGNOZ_API_URL`/
`SIGNOZ_WEBHOOK_SECRET` set on `node-backend` (Docker Compose sets the first two
automatically; `SIGNOZ_WEBHOOK_SECRET` must be set in `Video-Streaming-App/.env` to match
`agents-service/.env`'s value).

## Notes

- `infra/` (Terraform, AWS hosting) doesn't exist yet — local Docker Compose is the only
  supported way to run the agents-service today.
- The RCA/Fixer pipeline's diff-generation step is currently a placeholder (no LLM
  provider is wired in yet) — it produces a real `root_cause_summary` from real evidence,
  but not a real, applicable code patch. Combined with `Video-Streaming-App` having no
  automated test suite yet, sandbox validation on this stack will legitimately fail every
  attempt and escalate after 3 — that's the honest, currently-reachable end of the
  pipeline, not a broken step. Everything up to and including that (webhook → RCA →
  sandbox validation → retry → escalation → on-call notification) is real and verified
  working end-to-end; PR/review (User Story 2) only engages once
  `GITHUB_OWNER`/`GITHUB_REPO`/`GITHUB_APP_INSTALLATION_ID` are configured.
  Approving a PR resolves the incident directly — there is no further
  automated deploy step. The stress-testing platform (User Story 3) works
  independently of GitHub configuration; see the note below.
- A real, local SigNoz + OTel Collector runs via `observability/docker-compose.yml` (step
  3) — `node-backend` is instrumented (`tracing.js`, `logger.js`) and the Log Agent
  queries SigNoz's real `POST /api/v5/query_range` API, not a stub. The old
  `fake-signoz` stub (`agents-service/scripts/fake_signoz.py`) still exists in the repo
  as an offline testing aid but is no longer wired into `docker-compose.yml`.
- `agents-worker` also can't mount a `Video-Streaming-App` checkout for Graphify on
  macOS+Colima (same `~/Desktop` restriction as the frontend service, above) — it falls
  back to an empty codebase graph and logs a warning, so Context/Dependency Agent
  evidence is empty on this setup.
