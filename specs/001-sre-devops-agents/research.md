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

**Decision**: LangGraph for the multi-agent RCA/Fixer/Reviewer/WatchDog
workflow.

**Rationale**: The incident lifecycle in spec.md is explicitly a state
machine (FR-023: received → analyzing → fix-proposed → validating →
PR-raised → reviewed → deploying → resolved/escalated) with conditional
branches (sandbox failure loops back to the fixer, reviewer rejection loops
back to the fixer, deploy failure branches on code-vs-config). LangGraph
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
  needs (sandbox-fail loop, review-reject loop, deploy-fail branch); would
  require bolting on custom state management anyway.
- *AutoGen* — strong for open-ended multi-agent conversation, but this
  pipeline's control flow is a fixed, auditable state machine (FR-023
  requires a full audit trail of transitions), which is a better fit for
  LangGraph's explicit graph model than AutoGen's more free-form chat
  orchestration.
- *Fully custom orchestration (no framework)* — rejected: would mean
  re-implementing state persistence, retry-count tracking, and resumable
  checkpointing from scratch, duplicating what LangGraph already provides.

## 3. Event bus / message queue for the agents service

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
  GitHub Actions remains the right tool for the *post-merge deploy*
  pipeline (WatchDog, User Story 3), which is a different job.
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

## 6. Deployment failure classification (code-caused vs. configuration-caused)

**Decision**: The WatchDog agent classifies a deployment failure by which
pipeline step failed, mirroring the existing step-separated structure
already used in `.github/workflows/transcode.yml`: failures in
build/test/application-start steps are code-caused (FR-020, re-open
incident for a new RCA cycle); failures in environment/secrets/
infrastructure-provisioning steps are configuration-caused (FR-021, routed
directly back to the fixer without a full RCA re-run).

**Rationale**: This reuses a classification signal the repository's own
CI already exposes (which named step failed) rather than inventing a new
heuristic or requiring the WatchDog to parse arbitrary log text to guess
intent — cheaper, more reliable, and consistent with how the existing
pipeline is already organized into discrete named steps.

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

**Decision**: A shared-secret header (HMAC-signed payload, verified by the
webhook handler) on the `POST /webhooks/signoz` endpoint.

**Rationale**: SigNoz is a single, known, trusted caller for this
endpoint — a shared-secret/HMAC scheme is the standard, low-overhead
pattern for a single trusted webhook source (the same class of mechanism
GitHub itself uses for webhook signatures), and it avoids building a full
OAuth flow for a machine-to-machine, single-caller integration.

**Alternatives considered**: No authentication (network-level trust only)
— rejected as insufficient given this endpoint can trigger code changes
and deployments; mTLS — rejected as more operational overhead than this
integration's risk profile warrants for a first iteration.
