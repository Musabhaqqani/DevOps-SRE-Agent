variable "name_prefix" {
  type = string
}

variable "vpc_id" {
  type = string
}

variable "private_subnet_ids" {
  type = list(string)
}

variable "allowed_security_group_ids" {
  description = "Map of logical name -> security group ID (ECS services) allowed to reach Redis on 6379. A map with static keys, not a set, so for_each doesn't need the not-yet-created SG IDs known at plan time."
  type        = map(string)
}

variable "node_type" {
  description = "ElastiCache node instance type."
  type        = string
  default     = "cache.t4g.micro"
}

variable "engine_version" {
  type    = string
  default = "7.1"
}
