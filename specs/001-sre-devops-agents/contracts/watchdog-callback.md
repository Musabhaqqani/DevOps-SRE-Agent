# Contract: Deploy Pipeline → WatchDog Callback

Implements FR-018–FR-021. This is the Python-service equivalent of the
existing `POST /api/v1/updateVideoStatus` callback the transcode GitHub
Actions workflow already calls on the Node backend — same pattern, new
pipeline.

## `POST /callbacks/deployment-result`

Called by the `deploy-dev.yml` GitHub Actions workflow (new — see
plan.md's Project Structure) at the end of a deployment run triggered by
the WatchDog agent after a Reviewer-approved PR merges.

### Authentication

Called from GitHub Actions using a repository secret bearer token, checked
against a value configured on the agents service (same class of mechanism
as the SigNoz webhook's shared secret, scoped separately).

### Request Body

```json
{
  "deployment_id": "uuid, required — the Deployment row this run corresponds to",
  "github_actions_run_id": "string, required",
  "status": "succeeded | failed, required",
  "failed_step": "string, required when status = failed — the named pipeline step that failed"
}
```

### Classification

When `status = failed`, the WatchDog agent classifies `failed_step`
against the pipeline's known step names (research.md §6):

- Build/test/application-start steps → `failure_classification = code_caused`
  → the originating Incident transitions `deploying → analyzing` (FR-020,
  a new RCA cycle; a fresh Sandbox is provisioned against the
  currently-deployed, failing commit).
- Environment/secrets/infrastructure-provisioning steps →
  `failure_classification = config_caused` → routed directly to the fixer
  (FR-021): the originating Incident transitions `deploying → fix_proposed`
  without re-running Log/Context/Dependency Agent analysis.

### Responses

| Status | Condition | Body |
|---|---|---|
| `200 OK` | `status = succeeded`. Deployment marked `succeeded`, Incident transitions `deploying → resolved`. | `{ "incident_status": "resolved" }` |
| `200 OK` | `status = failed`. Deployment marked `failed` with its classification, Incident routed per the table above. | `{ "incident_status": "analyzing" \| "fix_proposed", "failure_classification": "code_caused" \| "config_caused" }` |
| `400 Bad Request` | `status = failed` with no `failed_step`, or `deployment_id` unknown. | `{ "error": "string" }` |
| `401 Unauthorized` | Missing/invalid bearer token. | `{ "error": "invalid token" }` |

### Contract test obligations (Constitution Principle II)

- A `failed_step` matching a known build/test step → `code_caused`,
  Incident re-enters `analyzing`.
- A `failed_step` matching a known environment/secrets step →
  `config_caused`, Incident goes to `fix_proposed` directly, skipping RCA.
- `status = succeeded` → Incident reaches `resolved`, `resolved_at` is set.
- Unknown `deployment_id` → `400`, no Incident state mutated.
