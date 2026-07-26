variable "aws_region" {
  description = "AWS region to create the state bucket/lock table in."
  type        = string
  default     = "us-east-1"
}

variable "name_prefix" {
  description = "Prefix used to name the state bucket and lock table."
  type        = string
  default     = "signoz-agents"
}

variable "environment" {
  description = "Environment this state backend serves (matches infra/environments/<environment>)."
  type        = string
  default     = "dev"
}
