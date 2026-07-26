terraform {
  required_version = ">= 1.7.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
    tls = {
      source  = "hashicorp/tls"
      version = "~> 4.0"
    }
  }
}

provider "aws" {
  region = var.aws_region
}

locals {
  name_prefix = "${var.name_prefix}-${var.environment}"

  # Computed once here (not read back from the sandbox-pool module output)
  # and handed to both ecs-worker and sandbox-pool, so neither module has
  # to depend on the other's name output — see sandbox-pool/variables.tf's
  # asg_name description for why that would otherwise be circular.
  sandbox_pool_asg_name = "${local.name_prefix}-sandbox-pool"

  agents_service_image_uri = "${module.ecr_agents_service.repository_url}:${var.agents_service_image_tag}"
  sandbox_image_uri        = "${module.ecr_sandbox.repository_url}:${var.sandbox_image_tag}"

  redis_url = "redis://${module.elasticache.primary_endpoint_address}:${module.elasticache.port}"

  common_env_vars = merge({
    REDIS_URL                = local.redis_url
    SIGNOZ_API_URL           = var.signoz_api_url
    GITHUB_OWNER             = var.github_owner
    GITHUB_REPO              = var.github_repo
    GEMINI_MODEL             = var.gemini_model
    SANDBOX_EXECUTION_TARGET = "ec2-pool"
  }, var.extra_env_vars)

  api_env_vars = merge(local.common_env_vars, {
    OTEL_SERVICE_NAME = "agents-api"
  })

  worker_env_vars = merge(local.common_env_vars, {
    OTEL_SERVICE_NAME = "agents-worker"
    SANDBOX_IMAGE     = local.sandbox_image_uri
  })

  # Forward reference to a module defined later in this file — fine in
  # Terraform, ordering in the file doesn't matter, only the reference
  # graph does. Promoted to a local so both the agents_api_url output and
  # node-backend's AGENTS_API_URL env var (lib/reportIncident.js's
  # server-to-server call) use the exact same value.
  agents_api_url = "http://${module.ecs_service.alb_dns_name}"

  node_backend_env_vars = {
    REDIS_URL                      = local.redis_url
    BUCKET_ID                      = var.b2_bucket_id
    BUCKET_NAME                    = var.b2_bucket_name
    TRANSCODE_LAMBDA_FUNCTION_NAME = module.transcoder_lambda.function_name
    AGENTS_API_URL                 = local.agents_api_url
    SIGNOZ_API_URL                 = var.signoz_api_url
    # Explicit rather than relying on ECS's automatic injection, so the
    # AWS SDK's region resolution (LambdaClient in worker.js) is always
    # unambiguous.
    AWS_REGION = var.aws_region
  }
}

resource "aws_ecs_cluster" "this" {
  name = local.name_prefix

  setting {
    name  = "containerInsights"
    value = "enabled"
  }
}

module "network" {
  source = "../../modules/network"

  name_prefix = local.name_prefix
}

module "ecr_agents_service" {
  source = "../../modules/ecr"

  repository_name = "${local.name_prefix}-agents-service"
}

module "ecr_sandbox" {
  source = "../../modules/ecr"

  repository_name = "${local.name_prefix}-video-streaming-app-sandbox"
}

module "secrets" {
  source = "../../modules/secrets"

  name_prefix   = local.name_prefix
  secret_values = var.secret_values
}

module "ecs_service" {
  source = "../../modules/ecs-service"

  name_prefix        = local.name_prefix
  aws_region         = var.aws_region
  cluster_id         = aws_ecs_cluster.this.id
  image_uri          = local.agents_service_image_uri
  vpc_id             = module.network.vpc_id
  public_subnet_ids  = module.network.public_subnet_ids
  private_subnet_ids = module.network.private_subnet_ids
  secrets_arns       = module.secrets.secrets_arns
  env_vars           = local.api_env_vars
  desired_count      = var.api_desired_count
  cpu                = var.ecs_cpu
  memory             = var.ecs_memory

  # Explicit values reproducing this service's exact pre-refactor behavior
  # (module genericized to also host node-backend below) — same resource
  # names/ports/health-check as before, zero-diff for this service.
  service_name         = "agents-api"
  container_port       = 9000
  health_check_path    = "/docs"
  health_check_matcher = "200"
}

module "ecs_worker" {
  source = "../../modules/ecs-worker"

  name_prefix                   = local.name_prefix
  aws_region                    = var.aws_region
  cluster_id                    = aws_ecs_cluster.this.id
  image_uri                     = local.agents_service_image_uri
  vpc_id                        = module.network.vpc_id
  private_subnet_ids            = module.network.private_subnet_ids
  secrets_arns                  = module.secrets.secrets_arns
  sandbox_tls_client_secret_arn = module.secrets.tls_client_secret_arn
  sandbox_pool_asg_name         = local.sandbox_pool_asg_name
  env_vars                      = local.worker_env_vars
  desired_count                 = var.worker_desired_count
  cpu                           = var.ecs_cpu
  memory                        = var.ecs_memory
}

module "elasticache" {
  source = "../../modules/elasticache"

  name_prefix        = local.name_prefix
  vpc_id             = module.network.vpc_id
  private_subnet_ids = module.network.private_subnet_ids
  node_type          = var.redis_node_type

  allowed_security_group_ids = {
    ecs_service  = module.ecs_service.service_security_group_id,
    ecs_worker   = module.ecs_worker.service_security_group_id,
    node_backend = module.node_backend_service.service_security_group_id,
  }
}

module "sandbox_pool" {
  source = "../../modules/sandbox-pool"

  name_prefix                = local.name_prefix
  aws_region                 = var.aws_region
  vpc_id                     = module.network.vpc_id
  private_subnet_ids         = module.network.private_subnet_ids
  ecs_worker_sg_id           = module.ecs_worker.service_security_group_id
  sandbox_image_uri          = local.sandbox_image_uri
  sandbox_ecr_repository_arn = module.ecr_sandbox.repository_arn
  tls_server_secret_arn      = module.secrets.tls_server_secret_arn
  asg_name                   = local.sandbox_pool_asg_name
  instance_type              = var.sandbox_instance_type
  min_size                   = var.sandbox_min_size
  desired_capacity           = var.sandbox_desired_capacity
  max_size                   = var.sandbox_max_size
}

# --- Video transcoding (replaces .github/workflows/transcode.yml) -------

module "ecr_transcoder" {
  source = "../../modules/ecr"

  repository_name = "${local.name_prefix}-transcoder"
}

module "transcoder_secrets" {
  source = "../../modules/secrets"

  name_prefix   = "${local.name_prefix}-transcoder"
  secret_values = var.transcoder_secret_values
}

module "transcoder_lambda" {
  source = "../../modules/transcoder-lambda"

  name_prefix    = local.name_prefix
  image_uri      = "${module.ecr_transcoder.repository_url}:${var.transcoder_image_tag}"
  secrets_arns   = module.transcoder_secrets.secrets_arns
  b2_bucket_id   = var.b2_bucket_id
  b2_bucket_name = var.b2_bucket_name
  memory_size    = var.transcoder_memory_size
  timeout        = var.transcoder_timeout
}

# --- Public frontend + node-backend hosting ------------------------------
# node-backend reuses the already-pushed video-streaming-app-sandbox image
# (same Dockerfile docker-compose.yml already tags for both purposes
# locally) and the now-generic ecs-service module. See infra/README.md.

module "video_streaming_app_secrets" {
  source = "../../modules/secrets"

  name_prefix   = "${local.name_prefix}-video-streaming-app"
  secret_values = var.video_streaming_app_secret_values
}

module "node_backend_service" {
  source = "../../modules/ecs-service"

  name_prefix        = local.name_prefix
  aws_region         = var.aws_region
  cluster_id         = aws_ecs_cluster.this.id
  image_uri          = local.sandbox_image_uri
  vpc_id             = module.network.vpc_id
  public_subnet_ids  = module.network.public_subnet_ids
  private_subnet_ids = module.network.private_subnet_ids
  secrets_arns       = module.video_streaming_app_secrets.secrets_arns
  env_vars           = local.node_backend_env_vars
  desired_count      = var.node_backend_desired_count
  cpu                = var.ecs_cpu
  memory             = var.ecs_memory

  service_name         = "node-backend"
  container_port       = 8000
  health_check_path    = "/"
  health_check_matcher = "200-404"

  # worker.js invokes the transcoder Lambda via the standard
  # lambda:InvokeFunction API, not a Function URL — see
  # infra/modules/transcoder-lambda's comment for why (this account
  # rejects Function URL invocations from assumed-role sessions
  # regardless of AuthType).
  task_role_policy_json = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["lambda:InvokeFunction"]
      Resource = module.transcoder_lambda.function_arn
    }]
  })
}

module "frontend_hosting" {
  source = "../../modules/frontend-hosting"

  name_prefix               = local.name_prefix
  node_backend_alb_dns_name = module.node_backend_service.alb_dns_name
  agents_api_alb_dns_name   = module.ecs_service.alb_dns_name
  price_class               = var.frontend_price_class
}
