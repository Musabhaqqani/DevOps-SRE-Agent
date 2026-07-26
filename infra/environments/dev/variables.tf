variable "aws_region" {
  type    = string
  default = "us-east-1"
}

variable "name_prefix" {
  type    = string
  default = "signoz-agents"
}

variable "environment" {
  type    = string
  default = "dev"
}

# --- Secrets --------------------------------------------------------
# No default: must be supplied via a gitignored dev.tfvars (copy
# dev.tfvars.example) or TF_VAR_secret_values. Never commit real values.
variable "secret_values" {
  description = <<-EOT
    Map of app secret name -> value. Required keys: database_url,
    signoz_webhook_secret, signoz_webhook_basic_auth_user,
    signoz_webhook_basic_auth_password, signoz_api_token, github_app_id,
    github_app_private_key, github_app_installation_id, gemini_api_key.
  EOT
  type        = map(string)
  sensitive   = true
}

# --- Plain config -----------------------------------------------------

variable "signoz_api_url" {
  description = "Base URL of an externally-reachable SigNoz instance the Log Agent queries. Not provisioned by this Terraform."
  type        = string
}

variable "github_owner" {
  type = string
}

variable "github_repo" {
  type = string
}

variable "gemini_model" {
  type    = string
  default = "gemini-flash-latest"
}

variable "extra_env_vars" {
  description = "Additional plain env vars merged into both agents-api and agents-worker task definitions (e.g. OTEL_EXPORTER_OTLP_ENDPOINT for an externally-reachable OTel collector)."
  type        = map(string)
  default     = {}
}

# --- Image tags ---------------------------------------------------------

variable "agents_service_image_tag" {
  description = "Tag of the agents-service image already pushed to the agents-service ECR repo."
  type        = string
  default     = "latest"
}

variable "sandbox_image_tag" {
  description = "Tag of the video-streaming-app-sandbox image already pushed to its ECR repo."
  type        = string
  default     = "latest"
}

# --- Sizing (dev defaults — see infra/README.md's cost notes) -----------

variable "ecs_cpu" {
  type    = number
  default = 256
}

variable "ecs_memory" {
  type    = number
  default = 512
}

variable "api_desired_count" {
  type    = number
  default = 1
}

variable "worker_desired_count" {
  type    = number
  default = 1
}

variable "redis_node_type" {
  type    = string
  default = "cache.t4g.micro"
}

variable "sandbox_instance_type" {
  type    = string
  default = "t3.medium"
}

variable "sandbox_min_size" {
  type    = number
  default = 1
}

variable "sandbox_desired_capacity" {
  type    = number
  default = 1
}

# Hard-capped at 3 by the Capacity contract (FR-013: at most 3 sandbox
# attempts per incident) — do not raise without re-justifying against that
# contract in contracts/aws-infra.md.
variable "sandbox_max_size" {
  type    = number
  default = 3
}

# --- Video transcoding (Lambda replacing transcode.yml) -----------------

# No default: required keys are database_url, b2_application_key_id,
# b2_application_key, transcode_trigger_secret. database_url is
# intentionally the same Neon connection string as secret_values above —
# a separate Secrets Manager entry, not a shared reference (see
# infra/README.md).
variable "transcoder_secret_values" {
  type      = map(string)
  sensitive = true
}

variable "b2_bucket_id" {
  description = "Same B2 bucket ID Video-Streaming-App's BUCKET_ID already uses. Not secret."
  type        = string
}

variable "b2_bucket_name" {
  description = "Same B2 bucket name Video-Streaming-App's BUCKET_NAME already uses. Not secret."
  type        = string
}

variable "transcoder_image_tag" {
  type    = string
  default = "latest"
}

variable "transcoder_memory_size" {
  type    = number
  default = 3008
}

variable "transcoder_timeout" {
  type    = number
  default = 900
}

# --- Public frontend + node-backend hosting ------------------------------

# No default: required keys are database_url, application_key_id,
# application_key, transcode_trigger_secret, signoz_webhook_secret. No
# "b2_" prefix on the B2 keys (unlike transcoder_secret_values) - these
# get uppercased directly into env var names by ecs-service, and
# authorizeRoute.js reads plain APPLICATION_KEY_ID, not B2_APPLICATION_KEY_ID.
variable "video_streaming_app_secret_values" {
  type      = map(string)
  sensitive = true
}

variable "node_backend_desired_count" {
  type    = number
  default = 1
}

variable "frontend_price_class" {
  description = "CloudFront price class for the frontend distribution."
  type        = string
  default     = "PriceClass_100"
}
