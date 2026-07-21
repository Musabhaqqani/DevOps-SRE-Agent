# Contract: AWS Infrastructure ⇄ Agents Service

Implements research.md §11–§13. Unlike the other contracts in this
directory, this isn't an HTTP interface — it's the contract between what
`infra/` (Terraform) provisions and what `agents-service` (the
application) expects to find at runtime, in each of the two environments
that must both work: **local Docker Compose** and **AWS**.

## What the application requires, regardless of environment

The application code reads exactly these at startup — it MUST NOT contain
environment-specific branching (e.g. "if running in AWS, do X"); the same
image runs unmodified in Compose and in Fargate/EC2, differing only in
what these values resolve to:

| Variable | Local (Docker Compose) | AWS |
|---|---|---|
| `DATABASE_URL` | Neon connection string, from `.env` | Same Neon connection string, injected from Secrets Manager into the ECS task definition |
| `REDIS_URL` | `redis://redis:6379` (the Compose service name) | ElastiCache primary endpoint, injected from Secrets Manager/Terraform output |
| `SIGNOZ_WEBHOOK_SECRET` | `.env` value | Secrets Manager |
| `GITHUB_APP_ID` / `GITHUB_APP_PRIVATE_KEY` | `.env` value | Secrets Manager |
| `DOCKER_HOST` | unset (uses the mounted host socket — research.md §10) | unset on the EC2 sandbox pool (uses the instance's own Docker daemon); unused/absent on the Fargate API/worker services, which never provision sandboxes themselves |
| `SANDBOX_EXECUTION_TARGET` | `local` | `ec2-pool` — tells the sandbox provisioner which backend to talk to; the provisioner interface (research.md §4) is the same either way |

## What Terraform provisions and must output

`infra/environments/dev` MUST expose these as Terraform outputs, consumed
by the CI deploy step that renders ECS task definitions and the EC2
sandbox pool's launch template — never hand-copied:

- `agents_api_url` — the ALB DNS name fronting the agents-service API
  Fargate service (this is what the frontend's Vite proxy / production
  build points at, replacing `http://localhost:9000` from quickstart.md)
- `ecr_repository_url` — where CI pushes the agents-service image
- `redis_endpoint` — ElastiCache primary endpoint
- `sandbox_pool_asg_name` — for the deploy pipeline to trigger an instance
  refresh when the sandbox image changes
- `secrets_arns` — map of logical secret name → Secrets Manager ARN, for
  ECS task definitions' `secrets` block

## Capacity contract

The EC2 sandbox pool (research.md §11) MUST be sized so that its maximum
concurrent capacity does not exceed the pipeline's own logical concurrency
bound: at most 3 sandbox attempts can ever be in flight for a single
incident (FR-013), and incident volume is low (spec.md Assumptions). The
pool's `max_size` in `infra/modules/sandbox-pool` MUST be justified against
expected concurrent incidents, not set to an arbitrary large number —
over-provisioning here has no corresponding requirement to justify it.

## Contract test / validation obligations

- `terraform validate` and `terraform plan` MUST run in CI on every change
  under `infra/` and MUST pass before merge (mirrors Constitution Principle
  II's "CI gate on lint+tests," applied to infrastructure code).
- A smoke test MUST confirm the application boots identically against both
  sets of resolved values above (Compose vs. AWS) — i.e., the application
  contract table's "no environment-specific branching" rule is itself
  testable, not just aspirational.
- Secrets MUST never appear in `terraform plan` output in plaintext or in
  any committed `.tfvars` file — verified by the same "no hardcoded
  secrets" review gate the constitution already requires (Principle I).
