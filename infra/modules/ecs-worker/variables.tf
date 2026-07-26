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
  type = string
}

variable "vpc_id" {
  type = string
}

variable "private_subnet_ids" {
  type = list(string)
}

variable "secrets_arns" {
  type = map(string)
}

variable "sandbox_tls_client_secret_arn" {
  description = "ARN of the client TLS cert bundle for talking to the sandbox pool's Docker daemon."
  type        = string
}

variable "sandbox_pool_asg_name" {
  description = "Name of the sandbox-pool ASG, for the scoped ec2:DescribeInstances policy."
  type        = string
}

variable "env_vars" {
  type    = map(string)
  default = {}
}

variable "desired_count" {
  type    = number
  default = 1
}

variable "cpu" {
  type    = number
  default = 256
}

variable "memory" {
  type    = number
  default = 512
}
