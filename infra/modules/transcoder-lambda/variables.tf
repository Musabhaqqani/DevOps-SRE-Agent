variable "name_prefix" {
  type = string
}

variable "image_uri" {
  description = "Full ECR image URI (repository:tag) for the transcoder-lambda image."
  type        = string
}

variable "secrets_arns" {
  description = "Map with exactly these keys: database_url, b2_application_key_id, b2_application_key, transcode_trigger_secret."
  type        = map(string)
}

variable "b2_bucket_id" {
  description = "B2 bucket ID (not secret) — same bucket authorizeRoute.js's BUCKET_ID already uploads raw files to."
  type        = string
}

variable "b2_bucket_name" {
  description = "B2 bucket name (not secret) — same bucket authorizeRoute.js's BUCKET_NAME already builds stream URLs from."
  type        = string
}

variable "memory_size" {
  description = "Lambda memory (MB) — also scales CPU share, relevant for ffmpeg encode speed."
  type        = number
  default     = 3008
}

variable "timeout" {
  description = "Lambda timeout (seconds). 900 is the AWS maximum."
  type        = number
  default     = 900
}

variable "ephemeral_storage_mb" {
  description = "Lambda /tmp size (MB). Default Lambda /tmp is only 512MB — a 100MB source at 3 HLS renditions needs more headroom."
  type        = number
  default     = 3072
}
