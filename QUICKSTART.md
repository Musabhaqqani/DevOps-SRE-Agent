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
  `GITHUB_APP_PRIVATE_KEY` (`REDIS_URL`/`DOCKER_HOST` are set by `docker-compose.yml`)
- `Video-Streaming-App/.env`: `DATABASE_URL`, `GITHUB_TOKEN`, storage credentials
  (`APPLICATION_KEY_ID`, `APPLICATION_KEY`, `BUCKET_ID`, `BUCKET_NAME`)

## 2. Create the database tables (first run only)

`agents-api` will crash-loop on startup if these don't exist yet — nothing creates them
automatically:

```bash
cd agents-service
uv sync --extra dev
uv run --env-file .env python -m app.models.migrations.create_all
```

## 3. Run everything

**Backend + Redis — Docker Compose:**

```bash
docker compose up --build agents-api agents-worker fake-signoz node-backend redis
```

`agents-worker` is what actually *runs* incidents (RCA → Fixer → sandbox validation → retry/escalation) — `agents-api` only creates them. `fake-signoz` is a local stand-in for SigNoz's log-query API (`scripts/fake_signoz.py`) so the Log Agent has real evidence to fetch; there's no real SigNoz in this stack.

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

## 4. Run each service individually (faster iteration)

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

Runs at http://localhost:5173, proxying `/api` → the Node backend (`:8000`) and
`/incidents`, `/webhooks`, `/callbacks` → the agents-service (`:9000`).

## 5. Tests & lint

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

## 6. Simulate a SigNoz alert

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
(RCA ran for real against the dummy log evidence from `fake-signoz`, and
`root_cause_summary` reflects it), then either loop back to `fix_proposed` and retry, or
— on a fresh checkout with no `GITHUB_OWNER`/`GITHUB_REPO`/`GITHUB_APP_INSTALLATION_ID`
configured, or no real test suite for the sandbox to validate against — exhaust 3
attempts and land on `escalated`, with an `incident.escalated` line in `agents-worker`'s
logs (`docker compose logs agents-worker`). That's expected, not a bug — see the note
below. The incident is also visible on the frontend's Incidents page.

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
  working end-to-end; PR/review/deploy (User Stories 2–3) only engage once
  `GITHUB_OWNER`/`GITHUB_REPO`/`GITHUB_APP_INSTALLATION_ID` are configured.
- No real SigNoz runs in this stack — `fake-signoz` (`agents-service/scripts/fake_signoz.py`)
  stands in for it, returning a fixed dummy error log for any service queried. It's a
  local testing aid only, never meant to ship.
- `agents-worker` also can't mount a `Video-Streaming-App` checkout for Graphify on
  macOS+Colima (same `~/Desktop` restriction as the frontend service, above) — it falls
  back to an empty codebase graph and logs a warning, so Context/Dependency Agent
  evidence is empty on this setup.
