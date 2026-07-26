# `infra/` — AWS hosting for `agents-service` and video transcoding

Terraform for two independent pieces of AWS infrastructure:

1. The autonomous SRE agents service's own hosting (§1-10 below) — scoped
   **only** to `agents-service` and its supporting infrastructure. Does not
   provision or re-host `Video-Streaming-App` (Node backend/frontend), Neon
   Postgres, or the SigNoz/OTel observability stack (`observability/`);
   those stay wherever they already run today, per
   [`specs/001-sre-devops-agents/plan.md`](../specs/001-sre-devops-agents/plan.md)'s
   Project Structure section.
2. A single Lambda function that transcodes uploaded video into HLS (§11),
   replacing the old `.github/workflows/transcode.yml`. This is a separate,
   later addition — it doesn't re-host `Video-Streaming-App` either, it
   just adds one tightly-scoped piece of AWS compute for one job.

See [`specs/001-sre-devops-agents/contracts/aws-infra.md`](../specs/001-sre-devops-agents/contracts/aws-infra.md)
for the binding contract this implements (required env vars, required
Terraform outputs, the sandbox-pool capacity rule) and
[`research.md §10-13`](../specs/001-sre-devops-agents/research.md) for the
full rationale behind each decision below.

## 1. Overview / architecture

```
                         ┌────────────────────┐
  SigNoz/GitHub/Frontend │        ALB          │
        ───────────────▶ │  (agents-api :80)   │
                         └──────────┬──────────┘
                                    │ 9000/tcp
                         ┌──────────▼──────────┐        ┌───────────────┐
                         │  ECS Fargate         │        │  ECS Fargate  │
                         │  agents-api          │        │  agents-worker│
                         └──────────┬──────────┘        └───────┬───────┘
                                    │                             │ 2376/tcp+TLS
                         ┌──────────▼──────────┐        ┌────────▼────────┐
                         │  ElastiCache Redis   │        │  EC2 ASG        │
                         │  (event bus)          │        │  sandbox-pool   │
                         └───────────────────────┘        │  (Docker-in-    │
                                                            │   Docker)       │
                                                            └─────────────────┘
```

Both Fargate services run the **same** `agents-service` container image
(`agents-api`'s default command vs. `agents-worker`'s
`python -m app.worker` override) — the same image also runs unmodified
locally via the root `docker-compose.yml`. `agents-worker` is the service
that eventually drives sandbox provisioning, so it — not `agents-api` — is
the one with a security-group path to the sandbox pool and the
`ec2:DescribeInstances` permission described in §9.

## 2. Prerequisites

- Terraform >= 1.7
- AWS CLI configured with credentials that can create VPC/ECS/EC2/
  ElastiCache/ECR/Secrets Manager/IAM resources
- (For CI `plan`) an AWS IAM role configured for GitHub OIDC, set as the
  `AWS_ROLE_ARN` repository variable — until that's set up, CI only runs
  `terraform validate` (no credentials needed), see §9

## 3. One-time state bootstrap

Terraform's own state needs somewhere to live before `environments/dev`
can use a remote backend — `infra/bootstrap` is a small, separate
Terraform config (its own **local** state, not S3) that creates that S3
bucket + DynamoDB lock table:

```bash
cd infra/bootstrap
terraform init
terraform apply
```

Run this exactly once per AWS account. If you don't override
`name_prefix`/`environment`, this produces a bucket/table matching the
literal values already in `environments/dev/backend.tf`
(`signoz-agents-tfstate-dev` / `signoz-agents-tflock-dev`); if you do
override them, pass the new names to `terraform init` in `environments/dev`
via `-backend-config` instead of editing `backend.tf` (backend blocks can't
reference variables).

## 4. Building & pushing the two ECR images

Two separate images are needed, and neither is built by this Terraform:

- **`agents-service`** — built from `agents-service/Dockerfile`. This is
  the natural next step for `.github/workflows/agents-service-ci.yml`
  (currently lint+test only) to add a build-and-push-on-merge job to.
- **`video-streaming-app-sandbox`** — built from the existing, unmodified
  `Video-Streaming-App/Dockerfile`. Needed because the sandbox pool's
  Docker daemon has to run *something* as the sandbox itself; locally this
  is `docker-compose.yml`'s own build step (`video-streaming-app:latest`),
  which has no AWS equivalent. Recommend a similar build-and-push job
  triggered on changes under `Video-Streaming-App/**`, pushing to the
  `sandbox_ecr_repository_url` output below — this is a documented
  extension beyond `contracts/aws-infra.md`'s original singular
  `ecr_repository_url` output, added because the app's `.env.example`
  (`SANDBOX_IMAGE`) grew this requirement after that contract was written.

Both repository URLs are Terraform outputs (`ecr_repository_url`,
`sandbox_ecr_repository_url`) — reference them from CI, don't hand-copy.

## 5. `plan`/`apply`

```bash
cd infra/environments/dev
terraform init
cp dev.tfvars.example dev.tfvars   # then fill in real values — gitignored
terraform plan  -var-file=dev.tfvars
terraform apply -var-file=dev.tfvars
```

`secret_values` has no default and is marked `sensitive` — supply it via
`dev.tfvars` (gitignored) or `TF_VAR_secret_values`, never a committed
file. See §6 for the full variable list.

## 6. Variable reference

| Variable | Required | Notes |
|---|---|---|
| `aws_region` | no (default `us-east-1`) | |
| `name_prefix` / `environment` | no | Combine into every resource name/tag |
| `secret_values` | **yes** | Sensitive map — see `dev.tfvars.example` for the 9 required keys |
| `signoz_api_url` | **yes** | Externally-reachable SigNoz — not provisioned here |
| `github_owner` / `github_repo` | **yes** | Target repo for Reviewer Agent PRs |
| `gemini_model` | no | Default `gemini-flash-latest` |
| `extra_env_vars` | no | e.g. `OTEL_EXPORTER_OTLP_ENDPOINT` for an external collector |
| `agents_service_image_tag` / `sandbox_image_tag` | no (default `latest`) | Must already exist in ECR before `apply` |
| `ecs_cpu` / `ecs_memory` | no | Fargate task sizing, both services |
| `api_desired_count` / `worker_desired_count` | no | Default `1` each |
| `redis_node_type` | no | Default `cache.t4g.micro` |
| `sandbox_instance_type` | no | Default `t3.medium` |
| `sandbox_min_size` / `sandbox_desired_capacity` / `sandbox_max_size` | no | Defaults `1`/`1`/`3` — see §8 |

## 7. Outputs reference

| Output | Contract? | Consumed by |
|---|---|---|
| `agents_api_url` | yes | Frontend proxy/production build, replacing `http://localhost:9000` |
| `ecr_repository_url` | yes | CI's agents-service build/push job |
| `sandbox_ecr_repository_url` | **extension** | CI's sandbox-image build/push job (§4) |
| `redis_endpoint` | yes | Informational — already wired into both services' `REDIS_URL` internally |
| `sandbox_pool_asg_name` | yes | A future deploy pipeline, to trigger an instance refresh when the sandbox image changes |
| `secrets_arns` | yes | Informational — already wired into both ECS task definitions internally |

## 8. Capacity & cost notes

- **Single NAT gateway**, not one per AZ — dev has no HA requirement (prod
  is explicitly out of scope per `spec.md`'s Assumptions); a second NAT
  buys AZ-resilience nothing else in this stack needs.
- **Single-node ElastiCache** (`cache.t4g.micro`, no replication group) —
  same reasoning.
- **Fixed `desired_count=1`** for both Fargate services — no autoscaling
  configured for this phase; both are cheap to bump via `variables.tf` when
  needed.
- **Sandbox-pool ASG: `min=1, desired=1, max=3`.** `max_size=3` is not an
  arbitrary number — it's set exactly to the Capacity contract's hard
  ceiling (FR-013: at most 3 sandbox attempts in flight per incident) and
  must be re-justified against that contract before raising it, per
  `contracts/aws-infra.md`. `min=1` keeps one warm instance so the first
  sandbox attempt of the day isn't blocked on a ~1-2 minute EC2 boot.

## 9. Sandbox-pool Docker access model

`agents-service/app/sandbox/provisioner.py` uses `docker.from_env()`,
which is driven entirely by the standard `DOCKER_HOST`/`DOCKER_TLS_VERIFY`/
`DOCKER_CERT_PATH` env vars — so a correctly-configured remote Docker
daemon needs **zero application code changes** to be usable.

This Terraform:

- Generates a CA + server + client mutual-TLS cert chain via the `tls`
  provider (`infra/modules/secrets`) — nothing is hand-minted.
- Configures each sandbox-pool instance's `dockerd` to listen on
  `tcp://0.0.0.0:2376` with `--tlsverify`, using the generated server cert
  (`infra/modules/sandbox-pool/user_data.sh.tpl`).
- Restricts inbound access on 2376 to `agents-worker`'s own security group
  only — nothing else in the VPC (or internet) can reach it.
- Grants `agents-worker`'s ECS task role a tag-scoped `ec2:DescribeInstances`
  policy (see `infra/modules/ecs-worker/main.tf`) so a live sandbox-pool
  instance's private IP can be discovered at runtime. **Known limitation**:
  `ec2:DescribeInstances` doesn't support resource-level ARN scoping, so
  the practical restriction is the request-level `Condition` on the ASG's
  tag, not a hard IAM resource boundary.

**Known gap — application code, out of scope for this Terraform**:
`SANDBOX_EXECUTION_TARGET=ec2-pool` is not implemented in
`provisioner.py` today (only `local` is). Wiring `agents-worker` to
actually fetch its client TLS cert (`sandbox_tls_client_secret_arn`,
already injected as the `SANDBOX_TLS_CLIENT_BUNDLE` secret) and set
`DOCKER_HOST=tcp://<discovered-ip>:2376` +
`DOCKER_TLS_VERIFY=1`/`DOCKER_CERT_PATH` at startup is a small, separate
follow-up. Until then, deploying `agents-worker` to AWS with
`SANDBOX_EXECUTION_TARGET=ec2-pool` will not actually provision sandboxes —
the *infrastructure* is ready; the *code path* isn't yet.

## 10. Smoke test (T082)

Confirm the same `agents-service` image boots identically against
Compose-resolved and Terraform-output-resolved env values
(`contracts/aws-infra.md`'s "no environment-specific branching" rule):

1. `docker compose up --build agents-api` locally — confirm `/docs` returns
   200 and the app logs "Connected to the database"/"Connected to Redis".
2. After `terraform apply`, hit `${agents_api_url}/docs` — same 200,
   confirm via `aws logs tail /ecs/<name_prefix>-agents-api --follow` that
   the same two connection log lines appear.
3. Confirm no image rebuild or code change was needed between the two —
   only the env values (`DATABASE_URL`, `REDIS_URL`, etc.) differ, exactly
   as the contract table in `contracts/aws-infra.md` describes.

## 11. Video transcoding (`transcoder-lambda`)

Replaces `.github/workflows/transcode.yml`. `Video-Streaming-App/worker.js`
(a BullMQ job) invokes the Lambda directly instead of firing a GitHub
`repository_dispatch` event; the Lambda downloads the raw upload from
Backblaze B2, transcodes it into 3-rendition HLS with a bundled ffmpeg
binary (`@ffmpeg-installer/ffmpeg` — no ffmpeg layer/custom image build
needed), uploads the output back to B2, deletes the raw file, and
**writes each pipeline-stage status update directly to Neon Postgres** —
not over an HTTP callback. This is the key difference from the old GitHub
Actions design: a GH Actions runner (and, equally, a Lambda) can't reach a
locally-running `node-backend` directly, so the old workflow tunneled
callbacks through ngrok. Neon is already a public, cloud-reachable
database (the same one `agents-service`'s Fargate tasks already use), so
the Lambda just runs the same `UPDATE videos SET status = ...` statements
`authorizeRoute.js`'s `/updateVideoStatus` route already runs, in-process
— no tunnel required. **The `ngrok` docker-compose service and
`NGROK_AUTHTOKEN`/`NGROK_DOMAIN` have been removed entirely** as a result
— nothing else in the repo used them.

**Invocation mechanism: standard `lambda:InvokeFunction`, not a Function
URL.** This wasn't the first design tried — see the Troubleshooting entry
below for the full investigation, but in short: this AWS account rejects
Lambda Function URL invocations from assumed-role sessions (which is how
essentially any real ECS/EC2/Lambda workload authenticates) with a
platform-level `403 Forbidden`, for **both** `authorization_type = "NONE"`
and `"AWS_IAM"` — confirmed by reproducing the exact failure using the
calling task role's own real assumed-role credentials, tested directly
against AWS from outside ECS entirely, which rules out the ECS
runtime/network and confirms it's specific to Function URLs on this
account. `worker.js` instead calls `@aws-sdk/client-lambda`'s
`InvokeCommand` with `InvocationType: "Event"` (async, matching the
original fire-and-forget shape) — a much more standard, heavily-used API
surface, unaffected by whatever the Function URL restriction is.
Node-backend's ECS task role is granted `lambda:InvokeFunction` scoped to
this function (`infra/environments/dev/main.tf`'s `node_backend_service`
module call). The `Payload` sent is constructed as the same
`{body, headers}` shape a Function URL invocation would have produced
(`Video-Streaming-App/transcoder-lambda/index.mjs` reads `event.body`/
`event.headers["x-transcode-signature"]`), so the **Lambda handler code
itself needed zero changes** across this whole investigation — only the
caller (`worker.js`) and the Terraform auth wiring changed. The original
HMAC check (`x-transcode-signature`, mirroring the SigNoz-webhook pattern
in `agents-service/app/api/webhook.py`) is kept as a second layer on top
of IAM auth — `transcode_trigger_secret` still needs to match between
`transcoder_secret_values` and `Video-Streaming-App/.env`.

**Local dev note**: invoking the Lambda requires real AWS credentials with
`lambda:InvokeFunction` on this function. On ECS this is automatic (task
role, via the container credentials endpoint — `@aws-sdk/client-lambda`'s
`LambdaClient` resolves it the same way any AWS SDK v3 client does). For
local/standalone runs (`docker-compose.yml`, plain `npm start`), whatever
the SDK's default credential chain picks up (`~/.aws/credentials`,
`AWS_ACCESS_KEY_ID`/`AWS_SECRET_ACCESS_KEY` env vars, etc.) needs
`lambda:InvokeFunction` on this function too.

**Handler source**: `Video-Streaming-App/transcoder-lambda/` (own
`package.json`/`Dockerfile` — a separate container image build from
`agents-service`'s and `Video-Streaming-App`'s own; not part of either's
npm workspace).

**Deploying**:
1. Build & push `Video-Streaming-App/transcoder-lambda/`'s image to the
   `transcoder_ecr_repository_url` output (a `build-and-push` CI job here
   is a natural follow-up, same as §4's agents-service image).
2. Supply `transcoder_secret_values` (`database_url`,
   `b2_application_key_id`, `b2_application_key`,
   `transcode_trigger_secret`) and `b2_bucket_id`/`b2_bucket_name` in
   `dev.tfvars` — see `dev.tfvars.example`.
3. `terraform apply`, then set `Video-Streaming-App/.env`'s
   `TRANSCODE_LAMBDA_FUNCTION_NAME` to the `transcoder_lambda_function_name`
   output and `TRANSCODE_TRIGGER_SECRET` to match `transcoder_secret_values`'s
   `transcode_trigger_secret` exactly.

**Sizing**: `memory_size = 3008` (also scales CPU share — relevant for
ffmpeg encode speed), `timeout = 900` (the AWS maximum), `ephemeral_storage
= 3072` MB (default Lambda `/tmp` is only 512MB). These comfortably cover
the existing 100MB upload cap (`authorizeRoute.js`'s `multer` limit) — if
that cap is ever raised significantly, revisit whether Lambda's 15-minute
ceiling still holds before increasing it.

## 12. Public frontend + node-backend hosting

Gives `Video-Streaming-App` (frontend + node-backend) a real public URL,
via one CloudFront distribution:

```
                    CloudFront (single public *.cloudfront.net domain)
                    ├─ /                    → S3 (built frontend, private, OAC)
                    ├─ /api/*               → node-backend ALB
                    ├─ /incidents*          → agents-api ALB (§1's existing service)
                    └─ /pull-requests*      → agents-api ALB
```

**Why this needs no frontend/backend code changes.** Two things were
verified directly against the source before designing this, not assumed:

1. The frontend uses **hash-based routing**
   (`frontend/streaming-application/src/lib/useHashRoute.js` —
   `#/incidents/...`). The browser never sends a different *path* to the
   server for client-side navigation, so the usual SPA-on-S3 "rewrite
   every 404 to `index.html`" trick isn't needed here.
2. Every `fetch()` call in the frontend uses a **relative path**
   (`/api/*` → node-backend, `/incidents*`/`/pull-requests*` → agents-api)
   with no build-time base-URL baked in —
   `vite.config.js`'s `VITE_NODE_BACKEND_URL`/`VITE_AGENTS_API_URL` only
   configure the *dev server* proxy, never the production build output.

So routing all three through one CloudFront distribution makes the browser
see a single origin — the existing relative fetches just work, and CORS
never enters the picture (same-origin requests aren't cross-origin).
`npm run build` needs **no special env vars** for this reason.

**node-backend's image**: reuses the *already-pushed*
`video-streaming-app-sandbox` ECR image (§4/§9) — it's the exact same
`Video-Streaming-App/Dockerfile` build `docker-compose.yml` already tags
once and uses for both node-backend and the sandbox pool locally. No new
image to build for this.

**node-backend's health check**: no dedicated `/healthz` endpoint exists
in `index.js` (only `authorizeRoute`/`stressTestRoute` are mounted, no
bare `/` handler), so a bare `GET /` 404s. Rather than add application
code for this, the ALB target group's health check accepts `200-404` at
`/` — same "reuse what exists" tradeoff already made for agents-api's
`/docs` health check (§1). A real `/healthz` is a good, small follow-up.

**`infra/modules/ecs-service` is now generic** — it originally hardcoded
`"agents-api"`/port `9000`/`/docs` throughout; genericized
(`service_name`/`container_port`/`health_check_path`/
`health_check_matcher` variables) so node-backend could reuse it as a
second instantiation instead of duplicating the module. The existing
agents-api call site passes today's exact values explicitly — verified via
`terraform plan` showing **zero changes** to any `module.ecs_service.*`
resource when this was introduced.

**Redis**: node-backend needs Redis for BullMQ — reuses the *existing*
ElastiCache instance rather than provisioning a second one (the
`elasticache` module's `allowed_security_group_ids` was already a map
specifically so a new consumer's security group could be added here
without restructuring anything).

**Deploying the frontend** (Terraform doesn't do this — same "you build/push
images yourself" boundary as §4):

```bash
cd Video-Streaming-App/frontend/streaming-application
npm run build
aws s3 sync dist/ "s3://$(terraform -chdir=../../../infra/environments/dev output -raw frontend_s3_bucket)/" --delete
aws cloudfront create-invalidation \
  --distribution-id "$(terraform -chdir=../../../infra/environments/dev output -raw frontend_cloudfront_distribution_id)" \
  --paths "/*"
```

Then open `terraform output frontend_url`.

## Troubleshooting

- **`terraform init` fails to find the S3 bucket/DynamoDB table** — run
  §3's bootstrap first, or check `-backend-config` values match its
  outputs.
- **ECS tasks stuck `PENDING`/failing health checks** — check
  `aws logs tail /ecs/<name_prefix>-agents-api` first; a missing/incorrect
  secret ARN or a `DATABASE_URL` that can't reach Neon from the VPC (check
  NAT gateway route) are the most common causes.
- **Sandbox-pool instances can't pull the sandbox image on boot** —
  confirm `sandbox_image_tag` actually exists in the
  `sandbox_ecr_repository_url` repo (§4) before `apply`; the instance role
  only has pull rights, not the image itself.
- **Transcoder Lambda: don't use a Function URL on this AWS account at
  all — use `lambda:InvokeFunction` instead.** Root-caused across three
  stages, kept here so it's never re-investigated from scratch:
  1. **`authorization_type = "NONE"`**: verified genuinely `NONE`
     (`get-function-url-config`), the resource policy exactly matched
     AWS's documented public-access example, a duplicate console-added
     permission statement was ruled out, the account isn't in an AWS
     Organization (no SCP possible), and no account-level "block public
     access" setting exists for Lambda (unlike S3) — yet every anonymous
     request, including a bare `curl`, got `403 Forbidden
     (AccessDeniedException)` before reaching the handler. **Tried next**:
     `authorization_type = "AWS_IAM"`, requiring the caller to SigV4-sign
     requests instead of relying on anonymous access.
  2. **`AWS_IAM` still 403'd**, even after confirming (via `iam
     simulate-principal-policy` and a from-scratch resource-based
     permission statement) that the calling task role's IAM policy
     correctly allowed `lambda:InvokeFunctionUrl`, and after proving the
     SigV4 signing code itself was correct by replaying the exact same
     request construction locally with real (including temporary/
     session-token) credentials, which passed AWS's auth layer and
     reached the Lambda handler. Suspected cause at the time: the
     `aws_lambda_function_url` resource had been updated in-place from
     `NONE` to `AWS_IAM` (Terraform's normal, minimal-diff behavior), and
     an in-place `AuthType` change seemed to leave a stale authorization
     state at whatever edge/serving layer actually evaluates invocations,
     distinct from the control plane (which reported `AWS_IAM` correctly
     the whole time). Deleting and recreating the Function URL config
     from scratch fixed it — **but only when tested with a regular IAM
     user's credentials**, not yet the real caller.
  3. **Testing with the actual caller's identity revealed the true cause.**
     `sts:get-session-token` (used in step 2's verification) only
     produces temporary credentials for the *same* IAM user — it does
     *not* test an assumed-role session, which is what ECS task roles
     actually are. Temporarily allowing the task role to be assumed
     directly (`iam update-assume-role-policy`, tested, then reverted)
     and testing with its **real** `sts:assume-role` credentials
     reproduced the exact same `403 Forbidden` **consistently, from
     outside ECS entirely** — ruling out the ECS runtime/network as a
     factor and confirming this AWS account rejects Function URL
     invocations from assumed-role sessions specifically, for both
     `NONE` and `AWS_IAM`, regardless of how correct the IAM policies
     are. This is undocumented and not a config mistake — it does not
     reproduce with a plain IAM user's credentials, only assumed-role
     sessions, which is how nearly every real AWS workload (ECS, EC2,
     Lambda-to-Lambda) authenticates.
  
  **Real fix**: don't use a Function URL for this integration at all.
  `worker.js` now calls the standard `lambda:InvokeFunction` API
  (`@aws-sdk/client-lambda`'s `InvokeCommand`, `InvocationType: "Event"`)
  instead — a much more standard, heavily-used API surface, unaffected by
  whatever this account's Function URL restriction is. The
  `aws_lambda_function_url` resource has been removed from
  `infra/modules/transcoder-lambda` entirely. If you ever consider a
  Function URL for anything on this account again, test with the actual
  calling principal's real assumed-role credentials before trusting it —
  IAM policy simulation and testing with a regular user's credentials
  both gave false confidence here.
