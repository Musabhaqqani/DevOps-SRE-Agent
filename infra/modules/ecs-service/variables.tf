variable "name_prefix" {
  type = string
}

variable "aws_region" {
  type = string
}

variable "cluster_id" {
  type = string
}

variable "image_uri" {
  description = "Full ECR image URI (repository:tag) for this service's image."
  type        = string
}

variable "service_name" {
  description = "Short service name (e.g. \"agents-api\", \"node-backend\") — used to name every resource and as the container name."
  type        = string
}

variable "container_port" {
  type = number
}

variable "health_check_path" {
  type = string
}

variable "health_check_matcher" {
  description = "ALB target group health check status code matcher (e.g. \"200\" or \"200-404\")."
  type        = string
  default     = "200"
}

variable "vpc_id" {
  type = string
}

variable "public_subnet_ids" {
  type = list(string)
}

variable "private_subnet_ids" {
  type = list(string)
}

variable "secrets_arns" {
  description = "Map of logical secret name -> Secrets Manager ARN, injected as uppercased env vars."
  type        = map(string)
}

variable "env_vars" {
  description = "Plain (non-secret) environment variables for the container."
  type        = map(string)
  default     = {}
}

variable "desired_count" {
  type    = number
  default = 1
}

variable "cpu" {
  description = "Fargate task CPU units."
  type        = number
  default     = 256
}

variable "memory" {
  description = "Fargate task memory (MiB)."
  type        = number
  default     = 512
}

variable "task_role_policy_json" {
  description = "Optional inline IAM policy JSON for the task role (application-level AWS API calls, e.g. node-backend calling lambda:InvokeFunction). null (default) means no task role is created — most services need none."
  type        = string
  default     = null
}
