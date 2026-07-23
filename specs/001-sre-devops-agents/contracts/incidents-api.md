# Contract: Incidents API (consumed by the Incidents frontend page)

Implements the read side the `IncidentsPage`/`IncidentsContext` poll
against, mirroring the existing `GET /api/v1/getAllUploads` pattern used by
`UploadsContext`. All endpoints MUST meet the constitution's p95 < 500ms
budget for polled endpoints.

## `GET /incidents`

Returns every incident, newest first — the list view for the Incidents
page (equivalent of `getAllUploads`).

### Response `200 OK`

```json
[
  {
    "id": "uuid",
    "status": "received | analyzing | fix_proposed | validating | pr_raised | reviewed | deploying | resolved | escalated",
    "service": "string",
    "root_cause_summary": "string | null",
    "attempt_count": "integer",
    "pull_request_url": "string | null",
    "created_at": "ISO 8601 timestamptz",
    "updated_at": "ISO 8601 timestamptz",
    "resolved_at": "ISO 8601 timestamptz | null",
    "escalated_at": "ISO 8601 timestamptz | null"
  }
]
```

`isActiveIncident(incident)` on the frontend (mirroring the existing
`isActiveUpload` predicate) is `true` for every status except `resolved`
and `escalated`, driving the adaptive poll interval exactly as
`UploadsContext` already does for uploads.

## `GET /incidents/:id`

Full detail for one incident, including its state-transition history and
linked Fix Proposals/Pull Request/Deployment — backs the incident detail
view (equivalent of the per-video `PipelineStepper` detail).

### Response `200 OK`

```json
{
  "id": "uuid",
  "status": "…",
  "service": "string",
  "root_cause_summary": "string | null",
  "evidence": "object | null — the raw RCA evidence (logs, code/dependency context, similar prior incidents) root_cause_summary was derived from; null until analysis completes",
  "attempt_count": "integer",
  "state_history": [
    { "status": "received", "at": "ISO 8601 timestamptz" }
  ],
  "fix_proposals": [
    {
      "attempt_number": "integer",
      "diff": "string — the proposed patch this attempt tried",
      "validation_result": "pending | passed | failed_repro | failed_tests | failed_coverage_reduction",
      "validation_notes": "string | null"
    }
  ],
  "pull_request": {
    "github_pr_url": "string",
    "review_decision": "approved | rejected | null",
    "review_rationale": "string | null"
  } ,
  "deployment": {
    "status": "running | succeeded | failed",
    "failure_classification": "code_caused | config_caused | null"
  } 
}
```

### Response `404 Not Found`

Returned when `:id` does not match any Incident.

### Contract test obligations (Constitution Principle II)

- `GET /incidents` reflects an incident's real, currently persisted
  `status` — never a client-fabricated value (Constitution Principle III).
- `GET /incidents/:id` on an unknown id returns `404`, not a `200` with an
  empty/null body.
- `state_history` entries are append-only and match exactly the transitions
  defined in data-model.md's state diagram — a test asserts no invalid
  transition can appear in the history.
