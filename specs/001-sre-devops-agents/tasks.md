---

description: "Task list for Autonomous SRE & DevOps Incident Response Agents"
---

# Tasks: Autonomous SRE & DevOps Incident Response Agents

**Input**: Design documents from `/specs/001-sre-devops-agents/`
**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md, `.specify/memory/constitution.md`

**Tests**: Constitution Principle II makes tests **non-optional** for anything merged to `main` — every route/state transition, the SigNoz webhook, and every frontend component rendering live/derived state MUST have tests. Test tasks below are mandatory, not illustrative.

**Organization**: Tasks are grouped by user story (spec.md priorities P1/P2/P3) so each story is independently implementable, testable, and shippable — per explicit steering for this feature: land Foundational work (test frameworks, DB schema, event bus, CI gate) as its own verifiable increment before any RCA/Fixer/Reviewer agent work lands on top, rather than one giant PR.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: US1 (RCA + fix), US2 (PR review gate), US3 (stress-testing platform)
- Every task includes its exact file path

## Path Conventions

Three codebases plus infrastructure, per plan.md's Project Structure:
- `agents-service/` — new Python/FastAPI backend (this feature's primary surface)
- `Video-Streaming-App/frontend/streaming-application/src/` — existing React app, extended
- `Video-Streaming-App/` root — one new `Dockerfile` only, no app-code changes
- `infra/` — new Terraform tree
- `docker-compose.yml`, `.github/workflows/` — repository root

---

## Phase 1: Setup

**Purpose**: Scaffolding for the new service and its tooling — no business logic yet.

- [X] T001 Create `agents-service/` package skeleton (`app/__init__.py`, `app/main.py` stub, `app/api/`, `app/agents/rca/`, `app/orchestration/`, `app/knowledge_base/`, `app/sandbox/`, `app/integrations/`, `app/models/`, `tests/contract/`, `tests/integration/`, `tests/unit/`) per plan.md's Project Structure
- [X] T002 Create `agents-service/pyproject.toml` with dependencies: fastapi, uvicorn, langgraph, graphify, pygithub, redis, sqlalchemy, psycopg (Neon driver), docker (Docker SDK for Python), pytest, pytest-asyncio, ruff
- [X] T003 [P] Create `agents-service/.env.example` listing `DATABASE_URL`, `REDIS_URL`, `SIGNOZ_WEBHOOK_SECRET`, `GITHUB_APP_ID`, `GITHUB_APP_PRIVATE_KEY`, `DOCKER_HOST`, `SANDBOX_EXECUTION_TARGET` per contracts/aws-infra.md's variable table
- [X] T004 [P] Configure `agents-service` linting: ruff config in `agents-service/pyproject.toml` (zero-error gate per Constitution Principle I)
- [X] T005 [P] Create `Video-Streaming-App/Dockerfile` — thin image for the existing Node backend so Compose can run it, no application-code changes (research.md §10)
- [X] T006 Create `docker-compose.yml` at repository root composing: agents-service API, agents-service worker (same image, different entrypoint), Redis, existing Node backend, existing frontend dev server (research.md §10) — agents-service container mounts the host Docker socket per research.md §10's Docker-outside-of-Docker decision
- [X] T007 [P] Add proxy entry for the agents service in `Video-Streaming-App/frontend/streaming-application/vite.config.js` (mirrors the existing `/api` → `:8000` proxy)

**Checkpoint**: `docker compose up --build` brings up all containers (empty/no-op app logic is fine at this point) — quickstart.md step 1 boots without error.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Everything every user story needs — DB schema, event bus, test frameworks for both new stacks, base FastAPI app, CI gate. This phase is the "ships and is verifiable on its own" increment: at the end of it, nothing RCA/Fixer/Reviewer-specific exists yet, but the skeleton is provably wired together and tested.

**⚠️ CRITICAL**: No user story work may begin until this phase's checkpoint is met.

### Backend foundation

- [X] T008 Configure pytest in `agents-service/pyproject.toml` (`[tool.pytest.ini_options]`) and create `agents-service/tests/conftest.py` with fixtures for a test DB session and a fake Redis
- [X] T009 Create SQLAlchemy engine/session setup in `agents-service/app/integrations/db.py` (Neon Postgres, parameterized queries only per Constitution Principle I)
- [X] T010 [P] Create SQLAlchemy models for `Incident`, `AlertSignal`, `Sandbox`, `FixProposal`, `PullRequest`, `KnowledgeBaseEntry` in `agents-service/app/models/` per data-model.md's field tables (all `timestamptz`, never timezone-naive)
- [X] T011 Create the initial migration (Alembic or SQLAlchemy metadata create-all, per T002's chosen tooling) for all Phase-2 tables in `agents-service/app/models/migrations/`
- [X] T012 [P] Unit test: `Incident.status` transitions only follow the state diagram in data-model.md — invalid transitions raise, in `agents-service/tests/unit/test_incident_state_machine.py`
- [X] T013 Implement the incident state machine in `agents-service/app/orchestration/incident_workflow.py` enforcing exactly the transition graph in data-model.md (received→analyzing→fix_proposed→validating→pr_raised→reviewed→resolved/escalated, plus the failure-loop edges) — this is what T012 tests against
- [X] T014 Create Redis Streams producer/consumer wrapper in `agents-service/app/orchestration/event_bus.py` (`incidents:events` stream, consumer groups for at-least-once, resumable delivery per Constitution Principle IV)
- [X] T015 [P] Integration test: an event published to `event_bus.py` is durably readable by a new consumer group after a simulated worker restart, in `agents-service/tests/integration/test_event_bus_resumability.py`
- [X] T016 Create the FastAPI app entrypoint in `agents-service/app/main.py` wiring routers, DB session lifecycle, and Redis connection startup/shutdown hooks
- [X] T017 [P] Create the Graphify SDK wrapper skeleton in `agents-service/app/knowledge_base/graphify_client.py` — builds/loads the codebase graph from a Video-Streaming-App checkout at startup (research.md §1); connection/load only, no query methods yet
- [X] T018 [P] Create the ephemeral sandbox provisioner skeleton in `agents-service/app/sandbox/provisioner.py` using the Docker SDK for Python, reading `SANDBOX_EXECUTION_TARGET`/`DOCKER_HOST` per contracts/aws-infra.md — provision/tear-down only, no fix-application logic yet
- [X] T019 [P] Create the GitHub client wrapper in `agents-service/app/integrations/github_client.py` using PyGithub, authenticated as a scoped GitHub App/PAT with `contents:write` + `pull_requests:write` only (research.md §5) — no push-to-protected-branch capability by construction

### Frontend foundation

- [X] T020 [P] Configure Vitest + React Testing Library in `Video-Streaming-App/frontend/streaming-application` (`vite.config.js` test block, `src/setupTests.js`) — this is Foundational per the Constitution Check gap, required before any component work
- [X] T021 [P] Create `Video-Streaming-App/frontend/streaming-application/src/lib/incidentPipeline.js` mirroring `lib/pipeline.js` — maps incident `status` values to stepper stages
- [X] T022 [P] Unit test for `incidentPipeline.js` stage-mapping logic in `Video-Streaming-App/frontend/streaming-application/src/__tests__/incidentPipeline.test.js`
- [X] T023 [P] Add one new icon (incidents/alert) in `Video-Streaming-App/frontend/streaming-application/src/components/icons.jsx`
- [X] T024 Add `"incidents"` to `VALID_ROUTES` in `Video-Streaming-App/frontend/streaming-application/src/lib/useHashRoute.js`, one new `NAV_ITEMS` entry in `src/layout/Sidebar.jsx`, and `PAGE_META["incidents"]` in `src/layout/AppShell.jsx`

### CI gate

- [X] T025 Create `.github/workflows/agents-service-ci.yml` running ruff + pytest on every PR touching `agents-service/**`, failing the build on lint errors or red tests (Constitution Principle II)
- [X] T026 [P] Extend frontend CI (new workflow or existing lint step) to run `npm run lint` + `vitest run` on every PR touching `Video-Streaming-App/frontend/streaming-application/**`

**Checkpoint**: `docker compose up --build` boots a real FastAPI app with working DB/Redis connections; `pytest` (backend) and `vitest run` (frontend) both pass with the tests written so far; CI enforces both. Nothing incident-specific works yet — this is the verifiable foundation the user asked to land before agent logic.

---

## Phase 3: User Story 1 - Automatic root cause analysis and fix proposal (Priority: P1) 🎯 MVP

**Goal**: A qualifying SigNoz alert autonomously produces a sandbox-validated code fix, with no manual investigation step.

**Independent Test**: POST a signed, code-related-tagged alert to `/webhooks/signoz` (quickstart.md step 3) and verify an Incident is created, a Sandbox is provisioned, RCA evidence + a root cause hypothesis are recorded, and a Fix Proposal reaches `validation_result: passed` — or, on failure, a revised attempt is produced, up to 3 attempts, before escalation.

### Tests for User Story 1

- [X] T027 [P] [US1] Contract test: valid signature + code-related tag → `202`, Incident created, event enqueued, in `agents-service/tests/contract/test_signoz_webhook.py`
- [X] T028 [P] [US1] Contract test: valid signature + non-code-related tag → `200`, no Incident created, in `agents-service/tests/contract/test_signoz_webhook.py`
- [X] T029 [P] [US1] Contract test: invalid/missing signature → `401`, nothing persisted, in `agents-service/tests/contract/test_signoz_webhook.py`
- [X] T030 [P] [US1] Contract test: second alert for the same `service` within the dedup window while an Incident is open → `202` with `deduplicated: true`, no second Incident row, in `agents-service/tests/contract/test_signoz_webhook.py`
- [X] T031 [P] [US1] Integration test: full incident cycle against a fake SigNoz alert + fake sandbox — Incident reaches `validating` with `validation_result: passed` in one attempt, in `agents-service/tests/integration/test_rca_fix_cycle.py`
- [X] T032 [P] [US1] Integration test: a fix that fails sandbox validation triggers a revised attempt (attempt_number increments, prior `validation_notes` reach the fixer), capped at 3 attempts then escalated, in `agents-service/tests/integration/test_rca_retry_and_escalation.py`
- [X] T033 [P] [US1] Integration test: a fix that reduces test coverage of the failing scenario is rejected as `failed_coverage_reduction`, not accepted as validated, in `agents-service/tests/integration/test_sandbox_coverage_guard.py`
- [X] T034 [P] [US1] Component test: `IncidentsPage`/`IncidentPipelineStepper` render each known incident status correctly and never fabricate a status not present in the fetched data, in `Video-Streaming-App/frontend/streaming-application/src/__tests__/IncidentPipelineStepper.test.jsx`

### Implementation for User Story 1

- [X] T035 [US1] Implement `POST /webhooks/signoz` in `agents-service/app/api/webhook.py`: HMAC signature verification (research.md §9), request validation, Alert Signal persistence, code-related-tag gate (FR-001), dedup-window lookup against open Incidents for the same `service` (FR-022), Incident creation + event enqueue (FR-002, FR-003) — implements contracts/signoz-webhook.md and satisfies T027–T030
- [X] T036 [US1] Implement sandbox lifecycle (provision from the incident's source commit, checkout, teardown) in `agents-service/app/sandbox/provisioner.py`, building on the T018 skeleton (FR-004)
- [X] T037 [P] [US1] Implement the SigNoz log-retrieval client in `agents-service/app/integrations/signoz_client.py` (FR-005)
- [X] T038 [P] [US1] Implement the Log Agent in `agents-service/app/agents/rca/log_agent.py` — gathers log evidence for the incident's service/timeframe via `signoz_client.py` (FR-005)
- [X] T039 [P] [US1] Implement the Context Agent in `agents-service/app/agents/rca/context_agent.py` — queries `graphify_client.py` for the affected component's code/service context (FR-006)
- [X] T040 [P] [US1] Implement the Dependency Agent in `agents-service/app/agents/rca/dependency_agent.py` — queries `graphify_client.py` for upstream/downstream dependencies (FR-007)
- [X] T041 [US1] Implement incident-history query methods in `agents-service/app/knowledge_base/incident_history.py` — retrieves prior similar incidents from the Knowledge Base Entry table for reuse in RCA (FR-008, feeds SC-005)
- [X] T042 [US1] Implement the RCA+Fixer LangGraph orchestrator in `agents-service/app/agents/fixer.py`: combines Log/Context/Dependency Agent output + incident history into a root cause hypothesis (FR-008), produces a concrete Fix Proposal diff (FR-009), and on sandbox-validation failure, resubmits a revised fix using the failure detail (FR-012)
- [X] T043 [US1] Implement sandbox validation in `agents-service/app/sandbox/validator.py`: applies the Fix Proposal diff in the sandbox, confirms the original failure no longer reproduces, runs the full test suite, and rejects fixes that reduce test coverage of the failing scenario (FR-010, FR-011) — satisfies T031, T033
- [X] T044 [US1] Wire the incident workflow state machine (T013) to the Fixer/Validator cycle: `received → analyzing → fix_proposed → validating`, with the `validating --fail--> fix_proposed` loop capped at `attempt_count < 3` and an `escalated` transition + on-call notification when the cap is reached (FR-012, FR-013, FR-025) — satisfies T032
- [X] T045 [US1] Implement `GET /incidents` and `GET /incidents/:id` in `agents-service/app/api/incidents.py` per contracts/incidents-api.md, including `state_history` and linked Fix Proposals — meets the p95 < 500ms polling budget (Constitution Principle IV)
- [X] T046 [P] [US1] Create `Video-Streaming-App/frontend/streaming-application/src/context/IncidentsContext.jsx` and `src/context/useIncidents.js` mirroring `UploadsContext.jsx`/`useUploads.js`, polling `GET /incidents` adaptively (active vs. resolved/escalated, per `isActiveIncident`)
- [X] T047 [US1] Create `Video-Streaming-App/frontend/streaming-application/src/components/IncidentPipelineStepper.jsx` — incident-lifecycle variant of `PipelineStepper.jsx`, driven only by real fetched state (Constitution Principle III) — satisfies T034
- [X] T048 [US1] Create `Video-Streaming-App/frontend/streaming-application/src/pages/IncidentsPage.jsx` mirroring `UploadsPage.jsx`, listing incidents and rendering `IncidentPipelineStepper` for the selected incident's detail, with explicit empty/loading/error states (Constitution Principle III)

**Checkpoint**: User Story 1 is independently functional and testable — quickstart.md steps 1–3 pass end-to-end (alert in, validated Fix Proposal out), including the 3-attempt retry/escalation path, without User Story 2 or 3 existing yet.

---

## Phase 4: User Story 2 - Reviewed pull request before anything ships (Priority: P2)

**Goal**: Every sandbox-validated fix is raised as a PR, evaluated by an automated Reviewer Agent, and only an approval lets it proceed; rejection feeds back into a new fix attempt under the same 3-attempt cap.

**Independent Test**: Feed a validated Fix Proposal (from US1, or a pre-built fixture) into the review step (quickstart.md step 4) and verify the PR is raised with the incident's root cause summary + evidence, the Reviewer Agent records an approve/reject decision with rationale, and rejection produces feedback consumed by a retried fix attempt.

### Tests for User Story 2

- [X] T049 [P] [US2] Integration test: a passed Fix Proposal results in a PR whose description contains the incident ID, root cause summary, and RCA evidence, in `agents-service/tests/integration/test_pr_creation.py`
- [X] T050 [P] [US2] Integration test: Reviewer Agent approval records `review_decision: approved` + rationale and triggers a Knowledge Base write of the confirmed root cause/fix/outcome, in `agents-service/tests/integration/test_reviewer_approval.py`
- [X] T051 [P] [US2] Integration test: Reviewer Agent rejection records `review_decision: rejected` + `feedback_notes`, and a new Fix Proposal (`attempt_number + 1`) is generated consuming those notes, subject to the 3-attempt cap, in `agents-service/tests/integration/test_reviewer_rejection.py`
- [X] T052 [P] [US2] Contract test: `state_history` on `GET /incidents/:id` shows `reviewed → fix_proposed` on rejection and never an invalid transition, in `agents-service/tests/contract/test_incidents_api.py`

### Implementation for User Story 2

- [X] T053 [US2] Implement PR creation in `agents-service/app/integrations/github_client.py`: opens a PR for a validated Fix Proposal's diff with a description containing incident ID, root cause summary, and evidence (FR-014) — never pushes directly to a protected branch (FR-024)
- [X] T054 [US2] Implement the Reviewer Agent in `agents-service/app/agents/reviewer.py`: evaluates an open PR, records an approve/reject decision with written rationale (FR-015)
- [X] T055 [US2] Wire reviewer rejection feedback into the Fixer orchestrator (`agents-service/app/agents/fixer.py`): rejection notes flow back as revised-fix input, subject to the same `attempt_count < 3` cap as sandbox failures (FR-016, FR-013)
- [X] T056 [US2] Implement Knowledge Base write-on-approval in `agents-service/app/knowledge_base/incident_history.py`: on Reviewer approval, write the confirmed root cause, fix, and outcome as a new `incident_history` Knowledge Base Entry (FR-017)
- [X] T057 [US2] Extend the incident workflow state machine (T013/T044) with `validating → pr_raised → reviewed`, the `reviewed --reject--> fix_proposed` loop, and `reviewed --approve--> resolved` (data-model.md state diagram) — merging is the pipeline's final step, so approval resolves the incident directly rather than handing off to a further automated stage
- [X] T058 [US2] Ensure `PullRequest.merged_at` is set on merge, in `agents-service/app/orchestration/review_cycle.py`'s `approve()`
- [X] T059 [P] [US2] Surface `pull_request` (URL, review decision, rationale) in the `IncidentsPage`/`IncidentPipelineStepper` detail view in `Video-Streaming-App/frontend/streaming-application/src/pages/IncidentsPage.jsx`

**Checkpoint**: User Stories 1 AND 2 both work independently — a validated fix reliably reaches an approved-or-rejected PR with the retry loop intact, without User Story 3 existing yet.

---

## Phase 5: User Story 3 - Stress-testing platform for realistic incident triggers (Priority: P3)

**Goal**: A user can trigger real CPU/memory/latency/error load against the Video-Streaming-App's own APIs; a threshold breach reports a genuine incident through the same real-time path a production failure uses, and a run that doesn't breach its threshold creates nothing.

**Independent Test**: Trigger each of the four stress-test scenarios against a running Video-Streaming-App instance (quickstart.md step 5) and verify real request volume reaches the target routes, the run summary reflects real metrics, and a threshold breach — and only a threshold breach — produces a real incident via the webhook path.

### Tests for User Story 3

- [X] T060 [P] [US3] Unit test: `reportIncident` returns the parsed webhook response body (or `null` on failure/unreachable), in `Video-Streaming-App/test/reportIncident.test.js`
- [X] T061 [P] [US3] Contract test: `POST /api/v1/dev/stress-test/run` with an unknown `scenario` → `400`, in `Video-Streaming-App/test/stressTest.test.js`
- [X] T062 [P] [US3] Component test: the stress-test panel renders its run summary and, on `incidentReported: true`, refreshes the incident list and jumps to `incidentId`, in `Video-Streaming-App/frontend/streaming-application/src/__tests__/IncidentsPage.test.jsx`

### Implementation for User Story 3

- [X] T063 [US3] Implement the load-generator module in `Video-Streaming-App/lib/stressTest.js`: four scenarios (cpu, memory, latency, error), each mapped to already-mounted `routes/authorizeRoute.js` routes, a fixed worker-pool of real concurrent `fetch` calls for a duration capped at 30s, aggregate metrics (requests, error rate, avg/p95 latency, process memory/loadavg), and threshold evaluation that calls `reportIncident()` only on a real breach (FR-018, FR-019, FR-021)
- [X] T064 [US3] Implement `POST /api/v1/dev/stress-test/run` in `Video-Streaming-App/routes/stressTestRoute.js`: scenario/duration/concurrency validation, delegates to `stressTest.js`, returns the real run summary
- [X] T065 [US3] Make `reportIncident()`/`fireWebhookAlert()` in `Video-Streaming-App/lib/reportIncident.js` return the webhook response body (`incident_id`) instead of discarding it, so a stress-test breach can surface the resulting incident (FR-020) — satisfies T060
- [X] T066 [US3] Wire `AGENTS_API_URL`/`SIGNOZ_API_URL` into `node-backend`'s environment in `docker-compose.yml`, and `SIGNOZ_WEBHOOK_SECRET` into `Video-Streaming-App/.env`/`.env.example` (must match `agents-service/.env`'s value) — without these, `reportIncident()` silently no-ops
- [X] T067 [P] [US3] Replace the "Simulate an incident (test)" button with a stress-test panel (scenario selector, duration/concurrency inputs, run summary) in `Video-Streaming-App/frontend/streaming-application/src/pages/IncidentsPage.jsx` — satisfies T062
- [X] T068 [US3] Remove the deploy-pipeline UI and API surface superseded by this story: `agents-service/app/agents/{devops_pipeline,watchdog,live_deploy}.py`, `app/api/{deployments,callbacks,dev_tools}.py`, `app/models/deployment.py`, `.github/workflows/deploy-dev.yml`, `Video-Streaming-App/frontend/streaming-application/src/pages/PipelinePage.jsx` — the flow now ends at PR merge (FR-023's state list drops `deploying`)

**Checkpoint**: All three user stories are independently functional. quickstart.md steps 1–5 pass end-to-end: alert → validated fix → reviewed PR (merge resolves the incident) → stress test → genuine incident on threshold breach; step 6 (escalation) unaffected.

---

## Phase 6: AWS Infrastructure (Terraform)

**Purpose**: Provision this feature's own AWS hosting. Not a blocking prerequisite for any user story — all of Phases 3–5 are developed and tested against local Docker Compose per research.md §10 — but required before the agents-service runs anywhere other than a developer's machine. Can be developed in parallel with Phases 3–5 by a different contributor since it touches no shared files.

- [X] T072 [P] Create `infra/modules/network/` (VPC, private subnets, NAT gateway) per research.md §12
- [X] T073 [P] Create `infra/modules/ecr/` (container registry for the agents-service image) per research.md §12
- [X] T074 [P] Create `infra/modules/secrets/` (Secrets Manager entries: SigNoz webhook secret, GitHub App credentials, Neon connection string) per research.md §12 — no secret values committed, referenced only
- [X] T075 [P] Create `infra/modules/elasticache/` (Redis event bus, supersedes reusing the Node backend's Redis per research.md §3/§12)
- [X] T076 [P] Create `infra/modules/ecs-service/` (Fargate service + ALB for the agents-service API) per research.md §11
- [X] T077 [P] Create `infra/modules/ecs-worker/` (Fargate service for orchestration workers) per research.md §11
- [X] T078 [P] Create `infra/modules/sandbox-pool/` (capacity-bounded EC2 ASG for Sandbox Validation, `max_size` justified against the 3-attempt-per-incident concurrency bound per contracts/aws-infra.md's Capacity contract) per research.md §11
- [X] T079 Create `infra/environments/dev/` (`main.tf`, `variables.tf`, `backend.tf` with S3 state + DynamoDB lock) composing all modules above, exposing the outputs required by contracts/aws-infra.md: `agents_api_url`, `ecr_repository_url`, `redis_endpoint`, `sandbox_pool_asg_name`, `secrets_arns`
- [X] T080 [P] Create `infra/README.md` with apply/plan instructions, referenced by quickstart.md step 7
- [X] T081 Create `.github/workflows/infra-ci.yml` running `terraform validate` + `terraform plan` on every change under `infra/`, failing the build on error (contracts/aws-infra.md's Contract test / validation obligations)
- [X] T082 Smoke-test task: confirm the agents-service image boots identically against Compose-resolved and Terraform-output-resolved environment values (contracts/aws-infra.md), documented as a manual/CI step run after `terraform apply`

**Checkpoint**: `terraform validate` and `terraform plan` pass cleanly against `infra/environments/dev`; quickstart.md step 7 succeeds; the same container image runs unmodified in Compose and in the deployed AWS environment.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Final hardening across all stories.

- [ ] T083 [P] Add structured logging (correlation by `incident_id`) across all agent modules in `agents-service/app/agents/`
- [ ] T084 Verify idempotent/resumable recovery: an incident stuck mid-cycle on agents-service worker restart is re-queued from its last recorded state (not restarted from scratch or dropped), mirroring `recoverOrphanedJobs.js` — add recovery logic in `agents-service/app/orchestration/incident_workflow.py` and a regression test in `agents-service/tests/integration/test_incident_recovery.py`
- [ ] T085 [P] Accessibility pass on `IncidentsPage`/`IncidentPipelineStepper`: visible keyboard focus states and WCAG AA contrast (Constitution Principle III)
- [ ] T086 Run full `quickstart.md` validation end-to-end (all 7 steps) against both Docker Compose and the deployed AWS environment
- [ ] T087 [P] Security pass: confirm no secret ever appears in `terraform plan` output, committed `.tfvars`, or agents-service logs (Constitution Principle I, contracts/aws-infra.md)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies — start immediately.
- **Foundational (Phase 2)**: Depends on Setup. **BLOCKS Phases 3, 4, 5.** This is the increment the user asked to land and verify first: DB schema, event bus, both test frameworks, base FastAPI app, and CI all pass before any agent-specific code exists.
- **User Story 1 (Phase 3)**: Depends only on Foundational. No dependency on US2/US3.
- **User Story 2 (Phase 4)**: Depends on Foundational; consumes US1's Fix Proposal/validation output as input, so build order should be US1 → US2, but US2's own code (PR creation, Reviewer Agent, KB write) touches different files than US1 and its tests can be written in parallel with US1 implementation.
- **User Story 3 (Phase 5)**: Depends on Foundational and on `reportIncident.js`'s real-time webhook path (shared with the real-crash reporting path), but not functionally on US1/US2's output — a stress-test-induced incident enters the same US1/US2 pipeline once created, so US1 → US2 landing first makes the resulting incident's journey observable end-to-end, though US3's own files are independent of US1/US2's.
- **Infrastructure (Phase 6)**: Depends only on Setup (needs the agents-service image/Dockerfile to exist conceptually, not on any user-story logic). Can run fully in parallel with Phases 3–5.
- **Polish (Phase 7)**: Depends on whichever of Phases 3–6 are in scope for the current milestone.

### User Story Dependencies

- **US1 (P1)**: Independent — buildable and testable in isolation once Foundational is done.
- **US2 (P2)**: Functionally builds on US1's output (a validated Fix Proposal) but its code changes are isolated to `github_client.py`, `reviewer.py`, PR-related state transitions, and its own tests/fixtures — it does not require US1's *code* to be complete, only a Fix Proposal fixture, so it is independently testable per its own Independent Test criterion.
- **US3 (P3)**: Independently testable on its own — a stress-test run and its threshold evaluation don't require US1/US2's code, only the shared `reportIncident.js` webhook path; US1/US2 make the resulting incident's RCA journey observable once created.

### Within Each User Story

- Tests are written first and MUST fail before implementation (Constitution Principle II).
- Agents/services before the workflow wiring that connects them.
- Backend implementation before the frontend surface that displays its state.
- Story's checkpoint validated before moving to the next priority.

### Parallel Opportunities

- All `[P]`-marked Setup tasks (T003–T005, T007) run in parallel.
- Within Foundational: the backend track (T008–T019) and frontend track (T020–T024) are independent and can run in parallel; within the backend track, T010, T012, T015, T017, T018, T019 are mutually parallel (different files).
- Within each user story, all `[P]`-marked test tasks run in parallel before implementation begins.
- Phase 6 (Infrastructure) can be staffed entirely in parallel with Phases 3–5 by a different contributor.

---

## Parallel Example: User Story 1

```bash
# Tests for User Story 1 (write and confirm failing, together):
Task: "Contract test: valid signature + code-related tag → 202 in agents-service/tests/contract/test_signoz_webhook.py"
Task: "Contract test: non-code-related tag → 200, no Incident in agents-service/tests/contract/test_signoz_webhook.py"
Task: "Contract test: invalid signature → 401 in agents-service/tests/contract/test_signoz_webhook.py"
Task: "Integration test: full RCA+fix cycle in agents-service/tests/integration/test_rca_fix_cycle.py"

# Sub-agents for User Story 1 (independent files, launch together):
Task: "Implement Log Agent in agents-service/app/agents/rca/log_agent.py"
Task: "Implement Context Agent in agents-service/app/agents/rca/context_agent.py"
Task: "Implement Dependency Agent in agents-service/app/agents/rca/dependency_agent.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Phase 1: Setup
2. Phase 2: Foundational — **stop and verify**: Compose boots, pytest + vitest both green, CI enforces both, before writing any agent logic
3. Phase 3: User Story 1 — **stop and validate** against quickstart.md steps 1–3
4. Ship/demo: autonomous RCA + validated fix, human still merges/deploys manually

### Incremental Delivery

1. Setup + Foundational → foundation verified independently (test frameworks, schema, event bus, CI — this is the explicit checkpoint requested for this feature, landed as its own reviewable increment)
2. Add User Story 1 → validate independently → demo (MVP)
3. Add User Story 2 → validate independently → demo (adds the review gate)
4. Add User Story 3 → validate independently → demo (adds the stress-testing platform)
5. Add Infrastructure (Phase 6) whenever convenient — independent of the story sequence above
6. Polish (Phase 7) last

### Parallel Team Strategy

With multiple contributors:

1. Everyone completes Setup + Foundational together (do not split this phase — it's the shared contract every story depends on).
2. Once Foundational's checkpoint is verified:
   - Contributor A: User Story 1
   - Contributor B: Infrastructure (Phase 6) — fully decoupled from story work
   - Contributor C: starts User Story 2's tests/fixtures against a stubbed Fix Proposal while US1 lands, then wires up real integration
3. User Story 3 can start any time after Foundational — it doesn't depend on US1/US2's code, only the shared `reportIncident.js` path.

---

## Notes

- `[P]` tasks touch different files with no unfinished-task dependency.
- `[Story]` labels exist only on Phase 3–5 tasks, per the spec's P1/P2/P3 organization.
- Every task in Phases 3–5 that mutates or exposes incident state has a corresponding test task, per Constitution Principle II — this is not optional for this project.
- No agent in this pipeline may push directly to a protected branch (FR-024); this is enforced at the credential-scope level (T019), not only in application logic.
- Commit after each task or logical group; stop at any checkpoint to validate a story independently before continuing.
- Avoid: vague tasks, same-file conflicts inside a `[P]` group, and cross-story dependencies that would break a story's independent testability.
