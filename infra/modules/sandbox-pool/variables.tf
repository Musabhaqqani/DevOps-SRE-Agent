variable "name_prefix" {
  type = string
}

variable "aws_region" {
  type = string
}

variable "vpc_id" {
  type = string
}

variable "private_subnet_ids" {
  type = list(string)
}

variable "ecs_worker_sg_id" {
  description = "agents-worker's ECS service security group ID — the only allowed source for port 2376."
  type        = string
}

variable "sandbox_image_uri" {
  description = "Full ECR image URI (repository:tag) of the video-streaming-app-sandbox image."
  type        = string
}

variable "sandbox_ecr_repository_arn" {
  description = "ARN of the video-streaming-app-sandbox ECR repository, for scoped pull permissions."
  type        = string
}

variable "tls_server_secret_arn" {
  description = "ARN of the {cert, key, ca} JSON secret this instance's dockerd TLS config is built from."
  type        = string
}

variable "asg_name" {
  description = <<-EOT
    Explicit ASG name, computed once by the caller (environments/dev) and
    also passed to ecs-worker's IAM policy — kept as an explicit input
    rather than an internally-generated name to avoid a circular module
    dependency between ecs-worker and sandbox-pool.
  EOT
  type        = string
}

variable "instance_type" {
  type    = string
  default = "t3.medium"
}

# Capacity contract (contracts/aws-infra.md): at most 3 sandbox attempts
# can ever be in flight for a single incident (FR-013), and spec.md's
# Assumptions treat incident volume as low — so max_size matches that hard
# ceiling exactly rather than padding for multi-incident concurrency the
# assumptions rule out. min_size=1 keeps one warm instance so the first
# sandbox attempt isn't blocked on a ~1-2 minute instance boot.
variable "min_size" {
  type    = number
  default = 1
}

variable "desired_capacity" {
  type    = number
  default = 1
}

variable "max_size" {
  type    = number
  default = 3
}
