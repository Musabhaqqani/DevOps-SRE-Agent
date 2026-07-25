# Phase 0 Research: Autonomous SRE & DevOps Incident Response Agents

## 1. What "Graphify" refers to

**Decision**: Use Graphify (graphify.net) — an open-source Python tool
that builds a persistent, queryable knowledge graph from an entire codebase
using AST-level extraction (tree-sitter) across 30+ languages, entirely
on-device — as the knowledge-base layer named in the system design's
"Knowledge Base Graphify" node. Integrate it as an embedded Python
dependency inside `agents-service` (via its Python SDK), not as a
separately hosted service, and extend its graph with incident/fix history
nodes alongside its native codebase nodes (functions, classes, call graphs,
dependencies).

**Rationale**: The user explicitly named "graphify" and the diagram labels
the knowledge-base node "Knowledge Base Graphify." Web research confirms
this is a current, real, purpose-built tool for exactly this job: turning a
codebase into a queryable graph for AI coding agents, with a Python SDK
designed to be called from agent frameworks (LangChain, LlamaIndex, CrewAI,
AutoGen). Its output format (`graph.json`, incremental cache) is
file-based/embedded, so it does not require standing up and operating a
separate graph database server (e.g. Neo4j) for this iteration — that
keeps the new service's operational surface smaller, consistent with
Principle I (avoid unnecessary complexity).

**Alternatives considered**:
- *GraphAware `neo4j-nlp`* — an older, JVM/Neo4j-plugin-based project also
  sometimes called "Graphify" in search results. Rejected: it targets
  NLP-driven entity extraction from unstructured text on the Neo4j
  platform, requires running and operating a Neo4j server plus a JVM
  plugin, and doesn't natively do AST-level code-structure extraction —
  a mismatch for "split the codebase on graphify" and a heavier
  operational footprint than the Python-native tool above.
- *Hand-rolled graph (networkx/graphology) with custom AST parsing* —
  rejected as unnecessary reinvention; Graphify already provides
  tree-sitter-based extraction, incremental caching, and an agent-facing
  SDK/HTTP API out of the box.
- *A generic vector-embedding RAG store instead of a graph* — rejected
  because the spec's Dependency Agent (FR-007) and Context Agent (FR-006)
  need explicit relationship traversal (call graphs, dependency edges),
  which a graph structure represents naturally and a flat vector store
  does not.

## 2. Agent orchestration framework

**Decision**: LangGraph for the multi-agent RCA/Fixer/Reviewer workflow.

**Rationale**: The incident lifecycle in spec.md is explicitly a state
machine (FR-023: received → analyzing → fix-proposed → validating →
PR-raised → reviewed → resolved/escalated) with conditional branches
(sandbox failure loops back to the fixer, reviewer rejection loops back to
the fixer). LangGraph
models exactly this shape (a graph of nodes with conditional edges and
built-in state persistence/checkpointing), which maps directly onto
`orchestration/incident_workflow.py` and gives resumability for free —
supporting the idempotent/resumable requirement from the Constitution
Check (Principle IV) and mirroring the existing orphaned-job-recovery
pattern in `recoverOrphanedJobs.js`. Graphify's own documentation
explicitly lists LangGraph-adjacent frameworks (LangChain, CrewAI, AutoGen)
as supported integration points, so this is a well-trodden pairing.

**Alternatives considered**:
- *CrewAI* — simpler role-based agent abstraction, but weaker native
  support for the explicit conditional-retry state machine this feature
  needs (sandbox-fail loop, review-reject loop); would require bolting on
  custom state management anyway.
- *AutoGen* — strong for open-ended multi-agent conversation, but this
  pipeline's control flow is a fixed, auditable state machine (FR-023
  requires a full audit trail of transitions), which is a better fit for
  LangGraph's explicit graph model than AutoGen's more free-form chat
  orchestration.
- *Fully custom orchestration (no framework)* — rejected: would mean
  re-implementing state persistence, retry-count tracking, and resumable
  checkpointing from scratch, duplicating what LangGraph already provides.

## 3. Event bus / message queue for the agents service

> **Superseded in part by §12.** The "reuse the existing Redis deployment"
> half of this decision assumed the agents service and the Node backend
> would run on reachable infrastructure together. Once the agents service
> moved to AWS (this revision), the existing Redis's location/reachability
> from AWS is no longer guaranteed, so the agents service now provisions
> its own AWS ElastiCache Redis instance instead. The choice of **Redis
> Streams** as the mechanism (vs. Celery, vs. a separate broker) is
> unchanged — only *which* Redis changed.

**Decision**: Redis Streams, reusing the same Redis deployment the
existing Node backend already provisions for BullMQ, under a distinct key
namespace/stream (e.g. `incidents:events`).

**Rationale**: The system design's "Message Queue / Event Bus" node needs
durable, at-least-once delivery with consumer-group semantics so incident
events survive a worker restart — Redis Streams provides this natively via
consumer groups (matching the idempotent/resumable requirement in the
Constitution Check) without introducing a second message-broker technology
to operate. Reusing the existing Redis instance (rather than provisioning a
second one) keeps the operational footprint additive rather than
duplicative, consistent with the constitution's Technology & Delivery
Constraints section.

**Alternatives considered**:
- *Celery + Redis* — a full task-queue framework is heavier than needed
  here; the workflow is a single incident-per-event state machine
  (LangGraph-managed), not a large pool of independent fire-and-forget
  tasks, so Celery's scheduling/routing features are unused complexity.
- *A second, dedicated message broker (e.g. RabbitMQ/Kafka)* — rejected:
  introduces an entirely new operational dependency for a workload this
  feature's scale/scope (spec.md: low incident volume) does not justify.

## 4. Sandbox execution for fix validation

**Decision**: Ephemeral, per-incident Docker containers managed by
`agents-service` via the Docker SDK for Python, provisioned from a
checked-out copy of the Video-Streaming-App repository at the commit the
incident was detected against.

**Rationale**: FR-004 requires an isolated sandbox to exist *before* a
pull request is raised, i.e. pre-PR — this can't be GitHub Actions/CI,
which only runs against a pushed branch or PR. A locally (to the agents
service) orchestrated container gives full control over applying a
candidate fix, re-running the failure scenario, and running the full test
suite (FR-010, FR-011) without ever touching the dev environment, and it
can be torn down deterministically per attempt (up to the 3-attempt cap,
FR-013).

**Alternatives considered**:
- *GitHub Actions as the sandbox* — rejected: Actions runs are inherently
  tied to a pushed ref/PR, which would mean pushing unvalidated,
  potentially broken fix attempts to the repository before validation,
  violating the "sandbox before PR" ordering in FR-004/FR-010.
- *In-process execution (no container)* — rejected: no isolation guarantee
  between a candidate fix attempt and the agents service's own process,
  and no clean way to run the app's real dependencies (ffmpeg, etc.)
  without contaminating the host.

## 5. GitHub PR automation

**Decision**: PyGithub, authenticated as a dedicated GitHub App (or a
scoped PAT as a fallback for local development) with `contents: write` and
`pull_requests: write` permissions only — explicitly no permission to push
to or manage branch protection on `main`/`dev`.

**Rationale**: A typed REST client is easier to unit-test (contract tests
in `tests/contract/`) than shelling out to the `gh` CLI, and scoping the
credential's permissions is the concrete mechanism that enforces FR-024
(no agent may push directly to a protected branch) — the credential simply
cannot do it, rather than relying on application logic alone.

**Alternatives considered**: `gh` CLI via subprocess — rejected as harder
to mock in tests and harder to constrain to least-privilege than a scoped
App/PAT plus a typed client.

## 6. Stress-test scenario design and threshold evaluation

**Decision**: Each of the four stress-test scenarios (CPU spike, memory
exhaustion, latency injection, error injection) is an external load
generator — a fixed worker-pool of real concurrent `fetch` calls against
Video-Streaming-App's own already-mounted routes in `routes/
authorizeRoute.js` — never a new synthetic fault-injection endpoint. A run
evaluates its real aggregate metrics (error rate for cpu/memory/error, p95
latency for latency) against a per-scenario threshold at the end of the
run; only a genuine breach calls `reportIncident()` (FR-020, FR-021).

**Rationale**: Hitting real routes means the load actually exercises
node-backend's real DB/B2 code paths — genuine CPU/IO pressure, genuine
buffer growth, genuine queuing, genuine error responses — rather than a
fabricated signal. Evaluating against real, run-scoped metrics (not a
fixed request count or a guaranteed-to-trigger design) means a stress test
that doesn't actually degrade the service correctly reports nothing,
matching the Constitution's "never fabricate" principle applied to this
feature's own tooling.

**Alternatives considered**:
- *In-process fault injection (a dedicated CPU-burn/memory-balloon
  endpoint)* — rejected per explicit product direction: the point of this
  feature is to be more realistic than the canned incident it replaces, and
  a purpose-built fault endpoint is no more "real" than the fixture it's
  replacing, just a different fabrication.
- *Always reporting an incident on every run* — rejected: would turn the
  stress-test button back into a disguised version of the old
  always-fabricates-an-incident simulate button; the threshold check is
  what keeps the reported incident honest.

**Alternatives considered**: Free-text log classification via an LLM call
— rejected as a first iteration; step-identity is a much cheaper and more
reliable signal than natural-language failure interpretation, and can be
layered in later if step-identity alone proves insufficient.

## 7. Where incident/audit state is persisted

**Decision**: Reuse the existing Neon Postgres project ("VOD") with new,
additive tables (see data-model.md) rather than provisioning a second
database.

**Rationale**: "The backend will be separate" (user input) describes the
agents service as an independently deployed *process*, not a mandate for a
separate *database*. The schema is purely additive (new tables, no changes
to `videos`), Neon is already provisioned and reachable, and consolidating
operational/incident audit data in one place keeps cross-referencing an
incident against the video pipeline it affected straightforward.

**Alternatives considered**: A second Postgres instance dedicated to the
agents service — rejected as unnecessary operational duplication for an
additive schema with no scale pressure justifying isolation.

## 8. Frontend integration point

**Decision**: Extend the existing React app in place — add
`pages/IncidentsPage.jsx`, `context/IncidentsContext.jsx`, a new sidebar
nav entry, and a new Vite dev-server proxy rule pointing at the agents
service — following the exact pattern already established by
`UploadsPage`/`UploadsContext`/the existing `/api` proxy rule.

**Rationale**: This is what the user asked for directly ("integrated into
the Video-Streaming-App on a different page with another icon in the
sidebar"), and the existing codebase already has a clean, reusable
page/sidebar/context/adaptive-polling pattern (Constitution Principle III)
to extend rather than reinvent.

**Alternatives considered**: A standalone second frontend app for
incidents — rejected: contradicts the explicit instruction to integrate
into the existing app, and would duplicate `AppShell`/`Sidebar`/design
tokens instead of reusing them.

## 9. SigNoz webhook authentication

**Decision**: Two credentials, either of which authenticates a request to
`POST /webhooks/signoz` — an HMAC-signed payload (`X-Signoz-Signature`)
for self-signed callers, and HTTP Basic Auth for real SigNoz alert-rule
deliveries.

**Rationale**: The original design assumed a single caller that could
compute an HMAC over the request body — true for self-signed callers
(`Video-Streaming-App/lib/reportIncident.js`, which constructs and signs
its own payload) but not for SigNoz itself: its alert rules deliver
webhooks through an Alertmanager-compatible notifier whose `webhook_configs`
schema supports only a static credential (HTTP Basic Auth), never custom
headers — it cannot compute a per-request signature because it never has
the shared secret in a form it can sign with, only a static username/
password it's configured with. A real SigNoz alert rule pointed at this
endpoint gets `401`'d by signature-only auth every time, confirmed
empirically against a running SigNoz instance. Basic Auth is the only
mechanism SigNoz can actually send, so it's accepted as an alternate,
narrower-scoped credential specifically for that path, while HMAC stays in
place (and preferred) for callers that can support it.

Real SigNoz deliveries also arrive in Alertmanager's generic webhook shape,
not the flat shape self-signed callers send — `_normalize_signoz_payload`
(app/api/webhook.py) translates one into the other before the rest of the
pipeline runs; see contracts/signoz-webhook.md for the exact mapping.

**Alternatives considered**: No authentication (network-level trust only)
— rejected as insufficient given this endpoint can trigger code changes
and deployments; mTLS — rejected as more operational overhead than this
integration's risk profile warrants for a first iteration; dropping HMAC
entirely in favor of Basic Auth everywhere — rejected because self-signed
callers can support the stronger per-request signature, and there's no
reason to weaken their auth to match SigNoz's more limited capability.

## 10. Local multi-service composition

**Decision**: A single `docker-compose.yml` at the repository root defining
the agents-service API, the agents-service worker (same image, different
entrypoint command), Redis, and the existing Node backend + frontend dev
servers. Neon Postgres stays an external managed connection (`DATABASE_URL`
pointed at the cloud instance) rather than being containerized — matching
how local development already works today. The agents-service container
mounts the host's Docker socket (Docker-outside-of-Docker) so it can
provision sibling sandbox containers exactly the way it will provision
them against the real Docker daemon on the EC2 sandbox pool in AWS (§11) —
local dev exercises the same code path production uses, not a mocked one.

**Rationale**: The user asked to "include docker as well to compose the
codebase." A single compose file that brings up the entire stack with one
command is the standard, lowest-friction way to do that, and reusing the
same container images locally and in AWS (§12's ECR) means "works in
compose" is a meaningful signal that it will also work in Fargate/EC2.

**Alternatives considered**: Separate compose files per service —
rejected as unnecessary fragmentation for a stack this size; a fully
mocked/faked Docker layer for local sandbox testing instead of DooD —
rejected because it would let sandbox-provisioning bugs pass locally and
only surface once deployed, defeating the point of local validation.

## 11. AWS compute target

**Decision**: Split compute. ECS Fargate runs the agents-service API
(webhook intake, `GET /incidents*`, callbacks) and the LangGraph
orchestration workers (RCA, Fixer, Reviewer logic) as two Fargate
services behind an internal setup, autoscaled on queue depth/CPU. A
separate, capacity-bounded EC2 Auto Scaling group runs Sandbox Validation
specifically — the one component that needs to launch and manage sibling
Docker containers per incident (Docker-in-Docker), which Fargate's
managed, non-privileged runtime does not support.

**Rationale**: Splitting keeps the majority of the service (API +
orchestration, no privileged-container requirement) on Fargate, which
needs no host patching, AMI management, or capacity planning — the
straightforwardly "less to operate" choice for that workload (Constitution
Principle I). The one component with a genuine privileged-execution
requirement (Sandbox Validation, FR-004) gets its own small, deliberately
capacity-bounded EC2 pool instead — bounded because sandbox concurrency is
already logically capped by the 3-attempt-per-incident rule (FR-013) and
low expected incident volume, so unbounded autoscaling here would be
provisioning for a load pattern that can't occur.

**Alternatives considered**: Everything on EC2 — rejected, gives up
Fargate's operational simplicity for the ~80% of the workload that has no
privileged-container need. Everything on Fargate — rejected outright,
cannot execute the sandbox workload at all. AWS Lambda for the API layer —
rejected: webhook/API handlers here are already async and lightweight, but
Lambda's execution-time limits and cold-start behavior are a worse fit
than a long-running Fargate service for a system that also needs to run
persistent LangGraph orchestration workers, and splitting API (Lambda) from
workers (Fargate/EC2) would mean three compute models instead of two for
no clear benefit.

## 12. AWS supporting infrastructure

**Decision**: 
- **ECR** for the agents-service container image (same image used by
  Fargate, the EC2 sandbox pool's launch template, and local Compose —
  §10).
- **ElastiCache for Redis** as the event bus (supersedes the "reuse the
  Node backend's Redis" half of §3, now that the agents service runs on
  AWS and that Redis's reachability from AWS isn't guaranteed).
- **Secrets Manager** for the SigNoz webhook shared secret, GitHub App
  credentials, and the Neon connection string — referenced by ECS task
  definitions and the EC2 launch template, never baked into the image or
  checked into `infra/` (Constitution Principle I: no hardcoded secrets).
- **VPC** with private subnets for the Fargate tasks and the EC2 sandbox
  pool, plus a NAT gateway for their outbound calls to SigNoz, GitHub,
  Neon, and the LLM provider.
- **Application Load Balancer** in front of the agents-service API Fargate
  service, terminating the SigNoz webhook and the frontend's `/incidents*`
  calls.
- **CloudWatch Logs** for the agents service's own operational logs — a
  distinct concern from SigNoz, which monitors the Video-Streaming-App
  being remediated, not this remediation service itself.

**Rationale**: Each of these is the direct, managed AWS counterpart of
something the service already needs (a registry for images it already
builds, a cache for the event bus already designed in §3, a secrets store
for credentials already required by §5/§9's auth decisions) — no new
capability was invented to justify infrastructure, every resource maps to
an existing requirement.

**Alternatives considered**: Self-managed Redis on EC2 instead of
ElastiCache — rejected as unnecessary operational burden (patching,
failover) for a managed alternative that costs little more. Storing
secrets in ECS task environment variables directly — rejected as it would
put credentials in plaintext task definitions, violating Principle I.

## 13. Infrastructure-as-code tool and repository layout

**Decision**: Terraform, with a new `infra/` directory containing
per-concern modules (`network`, `ecs-service`, `ecs-worker`,
`sandbox-pool`, `elasticache`, `ecr`, `secrets`) and a single environment
root, `infra/environments/dev`, composing those modules. State is stored
in an S3 backend with a DynamoDB lock table. `terraform validate` and
`terraform plan` run in CI on every change under `infra/`, treated as this
domain's equivalent of the test gate the constitution requires elsewhere.

**Rationale**: Terraform is the explicit, named choice ("terraform for
writing aws infra code"). Modules-per-concern keep each piece of
infrastructure independently reviewable and reusable if a second
environment root is added later; a single `dev` environment root today
matches spec.md's assumption that production is explicitly out of scope
for this feature, without structurally blocking a future `prod` root from
being added alongside it.

**Alternatives considered**: AWS CDK / Pulumi — rejected as the user
explicitly named Terraform. A single flat Terraform root with no modules —
rejected as harder to review incrementally and harder to reuse if a second
environment is added later, for a codebase that otherwise treats
maintainability as a first-class constraint (Constitution Principle I).
