# Phase 1 Data Model: Autonomous SRE & DevOps Incident Response Agents

All tables below are new and additive in the existing Neon Postgres "VOD"
project (see research.md §7); none modify the existing `videos` table.
Timestamps follow the lesson already learned on this project: every
timestamp column is `timestamptz`, never a timezone-naive `timestamp`
(see the `videos.created_at` incident fixed earlier — that failure mode is
exactly what this rule prevents).

## Incident

The central tracked record for one detected failure (spec.md Key
Entities). One row per deduplicated incident (FR-022).

| Field | Type | Notes |
|---|---|---|
| `id` | uuid, PK | |
| `status` | text | One of: `received`, `analyzing`, `fix_proposed`, `validating`, `pr_raised`, `reviewed`, `deploying`, `resolved`, `escalated` (FR-023) |
| `service` | text | Affected Video-Streaming-App component, from the alert signal |
| `root_cause_summary` | text, nullable | Populated once RCA completes (FR-008) |
| `attempt_count` | integer, default 0 | Counts sandbox-validation failures + reviewer rejections; capped at 3 (FR-013) |
| `escalated_at` | timestamptz, nullable | Set when `attempt_count` exhausts the cap (FR-013, FR-025) |
| `resolved_at` | timestamptz, nullable | Set when status reaches `resolved` |
| `created_at` | timestamptz, default now() | |
| `updated_at` | timestamptz, default now() | Updated on every state transition |

**State transitions** (FR-023, enforced by `orchestration/incident_workflow.py`):

```text
received → analyzing → fix_proposed → validating
  validating --(fail, attempt_count < 3)--> fix_proposed   [FR-012]
  validating --(pass)--> pr_raised
pr_raised → reviewed
  reviewed --(reject, attempt_count < 3)--> fix_proposed    [FR-016]
  reviewed --(approve)--> deploying
deploying --(fail, code-caused)--> analyzing               [FR-020, new cycle]
deploying --(fail, config-caused)--> fix_proposed           [FR-021]
deploying --(success)--> resolved
any state --(attempt_count reaches 3)--> escalated          [FR-013]
```

## Alert Signal

The raw SigNoz-originating trigger (spec.md Key Entities). Many-to-one with
Incident to support deduplication (FR-022).

| Field | Type | Notes |
|---|---|---|
| `id` | uuid, PK | |
| `incident_id` | uuid, FK → Incident | Nullable until dedup resolves which incident it belongs to |
| `signoz_alert_rule_id` | text | Must be tagged code-related for the pipeline to proceed (FR-001) |
| `severity` | text | As reported by SigNoz |
| `fired_at` | timestamptz | Time SigNoz reports the alert firing |
| `raw_payload` | jsonb | Full webhook payload, retained for audit/debugging |
| `received_at` | timestamptz, default now() | |

## Sandbox

An isolated, disposable working copy of the codebase for one Incident
(spec.md Key Entities; FR-004).

| Field | Type | Notes |
|---|---|---|
| `id` | uuid, PK | |
| `incident_id` | uuid, FK → Incident | |
| `container_ref` | text | Docker container/image identifier |
| `source_commit` | text | Commit SHA the sandbox was checked out at |
| `status` | text | `provisioning`, `ready`, `failed`, `torn_down` |
| `created_at` | timestamptz, default now() | |
| `torn_down_at` | timestamptz, nullable | |

## Fix Proposal

One candidate code change for an Incident (spec.md Key Entities;
FR-009–FR-011).

| Field | Type | Notes |
|---|---|---|
| `id` | uuid, PK | |
| `incident_id` | uuid, FK → Incident | |
| `attempt_number` | integer | 1–3 (FR-013) |
| `diff` | text | The proposed patch |
| `sandbox_id` | uuid, FK → Sandbox | |
| `validation_result` | text | `pending`, `passed`, `failed_repro`, `failed_tests`, `failed_coverage_reduction` (FR-011) |
| `validation_notes` | text, nullable | Detail returned to the fixer on failure (FR-012) |
| `created_at` | timestamptz, default now() | |

## Pull Request

The git PR opened for a validated Fix Proposal (spec.md Key Entities;
FR-014–FR-017).

| Field | Type | Notes |
|---|---|---|
| `id` | uuid, PK | |
| `fix_proposal_id` | uuid, FK → Fix Proposal | |
| `github_pr_number` | integer | |
| `github_pr_url` | text | |
| `review_decision` | text, nullable | `approved`, `rejected`, pending until reviewed |
| `review_rationale` | text, nullable | Reviewer Agent's written rationale (FR-015) |
| `feedback_notes` | text, nullable | Present when `review_decision = rejected` (FR-016) |
| `merged_at` | timestamptz, nullable | |
| `created_at` | timestamptz, default now() | |

## Knowledge Base Entry

A node in the Graphify-backed graph (spec.md Key Entities; FR-026). Most
codebase-structure nodes (services, modules, dependency edges) are
generated and owned by Graphify itself; this table indexes the
**incident-history** nodes this feature writes on top of that graph so
Postgres-side queries (e.g. "similar incidents") can join against
Incident/Fix Proposal without round-tripping through the graph store for
every lookup.

| Field | Type | Notes |
|---|---|---|
| `id` | uuid, PK | |
| `graph_node_ref` | text | Reference into the Graphify graph store |
| `entry_type` | text | `codebase_structure` or `incident_history` |
| `incident_id` | uuid, FK → Incident, nullable | Set for `incident_history` entries |
| `summary` | text | Root cause + fix summary, written on approval (FR-017) |
| `outcome` | text | `approved`, `rejected`, `rolled_back` — recorded even for failed attempts so the KB doesn't repeat a known-wrong fix |
| `created_at` | timestamptz, default now() | |

## Deployment

One pipeline run deploying an approved Fix Proposal to dev (spec.md Key
Entities; FR-018–FR-021).

| Field | Type | Notes |
|---|---|---|
| `id` | uuid, PK | |
| `pull_request_id` | uuid, FK → Pull Request | |
| `github_actions_run_id` | text | |
| `status` | text | `running`, `succeeded`, `failed` |
| `failure_classification` | text, nullable | `code_caused` or `config_caused`, set only when `status = failed` (FR-019) |
| `started_at` | timestamptz, default now() | |
| `completed_at` | timestamptz, nullable | |

## Validation Rules Summary

- `Incident.attempt_count` MUST NOT exceed 3 (FR-013); the workflow
  transitions to `escalated` exactly when it would.
- `Incident.status` MUST only move along the edges listed in the state
  transition diagram above — no other transition is valid (FR-023 requires
  a complete, honest audit trail, so invalid/skipped transitions are a
  data-integrity bug, not a UI concern).
  `Deployment.failure_classification` MUST be set when — and only when —
  `Deployment.status = 'failed'` (FR-019).
- `Pull Request.feedback_notes` MUST be present whenever
  `review_decision = 'rejected'` (FR-016).
- Every `Alert Signal` MUST resolve to exactly one `Incident` (deduplication
  target of FR-022), never create a second concurrent Incident for a
  signal sharing the same `service` + overlapping time window as an
  already-open Incident.
