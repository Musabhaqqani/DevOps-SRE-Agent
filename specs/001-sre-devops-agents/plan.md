# Implementation Plan: Autonomous SRE & DevOps Incident Response Agents

**Branch**: `001-sre-devops-agents` | **Date**: 2026-07-21 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/001-sre-devops-agents/spec.md`

**Note**: This template is filled in by the `/speckit-plan` command; its definition describes the execution workflow.

## Summary

Add an autonomous incident-response pipeline for the Video-Streaming-App: a
new, separately deployed Python backend hosts the RCA sub-agents (Log,
Context, Dependency), the RCA+Fixer orchestrator, the Reviewer Agent, and
the WatchDog/DevOps agent. SigNoz alerts land on a webhook, incidents flow
through a Redis-backed event bus, get investigated and fixed inside an
ephemeral sandbox against a Graphify-built knowledge graph of the
Video-Streaming-App codebase plus historical incidents, and — once
validated and PR-reviewed — are deployed to the dev environment through
GitHub Actions, fully autonomously. The existing React frontend gains a new
"Incidents" page and sidebar entry, reusing the app's existing honest
pipeline-status pattern (`PipelineStepper`, adaptive-poll context) against
the new backend's incident API.

## Technical Context

**Language/Version**: Python 3.12 (new agents service); JavaScript/JSX via
React 19 + Vite 7 (existing frontend, extended — no new frontend language)

**Primary Dependencies**:
- Agents service: FastAPI (async HTTP API + webhook intake), an agent
  orchestration framework for the multi-agent RCA/Fixer/Reviewer workflow,
  Graphify (Python SDK, codebase + incident knowledge graph), PyGithub
  (PR creation/review), redis-py (event bus + incident state cache),
  SQLAlchemy + a Neon Postgres driver (incident/audit persistence),
  Docker SDK for Python (ephemeral sandbox containers)
- Frontend: no new runtime dependency — reuses existing `react`,
  `tailwindcss`; adds `fetch`-based polling against the agents service the
  same way `UploadsContext` already polls the Node backend

**Storage**: Neon Postgres (existing "VOD" project, additive tables —
see data-model.md) for incident/audit state; Graphify's own graph store
(on-disk, embedded — see research.md) for the codebase + incident knowledge
graph; Redis (existing deployment already used by the Node backend's
BullMQ) reused as the event bus for the new service, via a separate logical
namespace/stream

**Testing**: pytest (new — the agents service has no existing test
framework to inherit); Vitest + React Testing Library (new — the frontend
currently has no test framework either; introducing it is Foundational
work required by the constitution's Testing Standards principle, not
optional polish)

**Target Platform**: Linux containers (agents service, sandbox containers);
existing frontend build target unchanged

**Project Type**: Web application — extended to three codebases: the
existing Node/Express backend (unchanged), the existing React frontend
(extended with one new page + one new sidebar entry), and a new,
independently deployed Python backend (this feature's primary surface)

**Performance Goals**: Not throughput-bound (see Assumptions in spec.md —
incident volume is low relative to typical web traffic). Bound instead by
the spec's pipeline-latency success criteria: SC-001 (validated PR opened
within 30 min for 80% of incidents), SC-004 (code-caused deploy failures
back into an active cycle within 5 min), SC-006 (escalation within 5 min of
exhausting the retry cap). The incident-status API the frontend polls MUST
meet the constitution's existing p95 < 500ms budget for polled endpoints.

**Constraints**: Sandbox execution MUST fully isolate fix attempts from the
live/dev environment (FR-004); no agent may push directly to a protected
branch (FR-024); autonomous end-to-end with no human deploy gate, per the
resolved autonomy-boundary assumption in spec.md — Reviewer Agent approval,
sandbox validation, and the 3-attempt escalation cap are the safety
controls in place of a human gate; only SigNoz alerts on rules explicitly
tagged code-related may trigger the pipeline (FR-001)

**Scale/Scope**: Single monitored/remediated repository
(Video-Streaming-App) for this iteration; one new backend service; one new
frontend page; the RCA/Fixer/Reviewer/WatchDog agents and their pipelines
are being created from scratch per the user's explicit instruction

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Gate | Assessment |
|---|---|---|
| I. Code Quality | New service boundaries stay separated by responsibility; no CPU/LLM-heavy work in a request handler; parameterized SQL; no hardcoded secrets | **PASS.** The agents service mirrors the existing Node backend's pattern of keeping request handlers thin and pushing heavy work onto a queue/worker (here: Redis event bus → agent workers), matching the pattern already established by `transcodingQueue.js`/`worker.js`. SQLAlchemy with bound parameters; secrets via `.env`. |
| II. Testing Standards | Every route/state transition needs tests; webhook contract tests required; frontend components rendering live/derived state need component tests; CI gate on lint+tests | **GAP, ADDRESSED.** Neither the agents service nor the frontend has a test framework today. This plan treats introducing pytest (backend) and Vitest+RTL (frontend) as Foundational work (Phase 2 of tasks.md), not optional — required before any user-story implementation is considered done. The SigNoz webhook and the WatchDog→backend deployment-result callback both get contract tests (this project already has direct precedent: the GitHub Actions→backend `/updateVideoStatus` webhook). |
| III. User Experience Consistency | UI must reflect real backend state only; shared layout/interaction primitives; accessible focus/contrast; explicit empty/loading/error states | **PASS.** The Incidents page reuses `AppShell`/`Sidebar`/`PipelineStepper`-style components and the existing adaptive-poll Context pattern (`UploadsContext` → new `IncidentsContext`) rather than inventing new UI primitives. Incident lifecycle states map to real backend-recorded state transitions (FR-023), so no fabricated progress is possible by construction. |
| IV. Performance Requirements | No blocking event-loop work in request handlers; polled endpoints meet p95 < 500ms; idempotent/resumable jobs | **PASS.** FastAPI handlers only enqueue/read; all RCA/Fix/Review/Deploy work runs in async background workers consuming the Redis event bus, mirroring the existing Node backend's queue/worker split. Incident processing is idempotent and resumable via the same orphaned-job-recovery pattern already used by `recoverOrphanedJobs.js` (an incident stuck mid-cycle on service restart is re-queued from its last recorded state, not restarted from scratch or dropped). |

**Result**: No unjustified violations. One complexity item (new Python
service alongside the existing Node backend) is recorded below per the
constitution's Technology & Delivery Constraints section, which requires
any stack addition to be justified in Complexity Tracking.

**Post-Phase 1 re-check**: data-model.md, contracts/, and quickstart.md
were reviewed against the same four gates after design. No new violations
were introduced — the state machine in data-model.md enforces FR-023's
full audit trail (Principle III), all three contracts specify their
contract-test obligations up front (Principle II), and the Incidents API
contract explicitly restates the p95 < 500ms polling budget (Principle
IV). Gate result unchanged: **PASS**.

## Project Structure

### Documentation (this feature)

```text
specs/001-sre-devops-agents/
├── plan.md              # This file (/speckit-plan command output)
├── research.md          # Phase 0 output (/speckit-plan command)
├── data-model.md         # Phase 1 output (/speckit-plan command)
├── quickstart.md         # Phase 1 output (/speckit-plan command)
├── contracts/            # Phase 1 output (/speckit-plan command)
│   ├── signoz-webhook.md
│   ├── incidents-api.md
│   └── watchdog-callback.md
└── tasks.md              # Phase 2 output (/speckit-tasks command - NOT created by /speckit-plan)
```

### Source Code (repository root)

```text
# Existing — extended, not restructured
Video-Streaming-App/
├── frontend/streaming-application/src/
│   ├── layout/
│   │   ├── Sidebar.jsx            # add one NAV_ITEMS entry: "incidents"
│   │   └── AppShell.jsx           # add PAGE_META["incidents"]
│   ├── pages/
│   │   └── IncidentsPage.jsx      # NEW — mirrors UploadsPage.jsx
│   ├── context/
│   │   ├── IncidentsContext.jsx   # NEW — mirrors UploadsContext.jsx
│   │   └── useIncidents.js        # NEW — mirrors useUploads.js
│   ├── components/
│   │   ├── icons.jsx              # add one new icon (incidents/alert)
│   │   └── IncidentPipelineStepper.jsx  # NEW — incident-lifecycle variant
│   │                                     # of the existing PipelineStepper
│   │                                     # pattern (own stage list, same
│   │                                     # honest-status approach)
│   └── lib/
│       ├── useHashRoute.js        # add "incidents" to VALID_ROUTES
│       └── incidentPipeline.js    # NEW — mirrors lib/pipeline.js
│   └── src/__tests__/…            # NEW — Vitest + RTL, introduced by this
│                                     feature per the Constitution Check gap
├── vite.config.js                 # add proxy entry for the agents service
│                                     (mirrors the existing '/api' → :8000
│                                     proxy)
├── routes/, index.js, worker.js…  # UNCHANGED — existing Node backend is
│                                     not modified by this feature
└── .github/workflows/
    └── deploy-dev.yml             # NEW — WatchDog-triggered deploy pipeline
                                      (separate from the existing
                                      transcode.yml)

# New — this feature's primary surface, deployed independently
agents-service/
├── app/
│   ├── main.py                    # FastAPI app entrypoint
│   ├── api/
│   │   ├── webhook.py             # POST /webhooks/signoz (FR-001, FR-022)
│   │   ├── incidents.py           # GET incident list/detail for the UI
│   │   └── callbacks.py           # WatchDog deployment-result callback
│   ├── agents/
│   │   ├── rca/
│   │   │   ├── log_agent.py
│   │   │   ├── context_agent.py
│   │   │   └── dependency_agent.py
│   │   ├── fixer.py                # RCA+Fixer orchestrator (FR-008, FR-009)
│   │   ├── reviewer.py             # Reviewer Agent (FR-015, FR-016)
│   │   └── watchdog.py             # DevOps/WatchDog agent (FR-018–FR-021)
│   ├── orchestration/
│   │   ├── event_bus.py            # Redis stream producer/consumer
│   │   └── incident_workflow.py    # state machine driving FR-023
│   ├── knowledge_base/
│   │   ├── graphify_client.py      # Graphify SDK wrapper (FR-026)
│   │   └── incident_history.py     # KB read/write for FR-008, FR-017
│   ├── sandbox/
│   │   ├── provisioner.py          # ephemeral sandbox lifecycle (FR-004)
│   │   └── validator.py            # test-suite + repro validation (FR-010, FR-011)
│   ├── integrations/
│   │   ├── signoz_client.py        # log retrieval (FR-005)
│   │   ├── github_client.py        # PR creation + branch protection (FR-014, FR-024)
│   │   └── db.py                   # SQLAlchemy session/engine (Neon)
│   └── models/                     # SQLAlchemy models — see data-model.md
├── tests/
│   ├── contract/                   # webhook + callback contract tests
│   ├── integration/                # full incident-cycle tests against a
│   │                                  fake SigNoz alert + fake sandbox
│   └── unit/
├── pyproject.toml
└── .env.example
```

**Structure Decision**: Three codebases, one new. The existing Node backend
is untouched (this feature does not need it — SigNoz talks directly to the
new Python service). The existing React frontend is extended in place using
its established page/sidebar/context pattern rather than introducing a
second frontend app. The new `agents-service/` lives at the repository root
alongside `Video-Streaming-App/`, since it is an independently deployed
service per the feature's own explicit instruction ("the backend will be
separate"), not a module of the existing Node app.

## Complexity Tracking

> **Fill ONLY if Constitution Check has violations that must be justified**

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| New Python backend service (`agents-service/`) alongside the existing Node/Express backend | The agent-orchestration ecosystem (LLM agent frameworks, Graphify, sandboxing/tree-sitter tooling) is Python-first and the user explicitly directed "the agents will be made using python backend" | Building the RCA/Fixer/Reviewer/WatchDog agents inside the existing Node backend was rejected: Node's agent-framework and Graphify ecosystem support is materially weaker, and mixing a long-running, LLM-call-heavy, sandbox-provisioning workload into the existing lightweight Express API would also violate Principle IV's event-loop-blocking constraint for that service |
