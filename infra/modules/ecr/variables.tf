variable "repository_name" {
  description = "Name of the ECR repository."
  type        = string
}

variable "image_tag_mutability" {
  description = "Whether image tags can be overwritten once pushed. MUTABLE by default: every image built by this project so far has been iteratively re-pushed under the same \":latest\" tag during dev/testing, and IMMUTABLE blocks that (forces a delete-then-push each time)."
  type        = string
  default     = "MUTABLE"
}
