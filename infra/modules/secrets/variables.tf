variable "name_prefix" {
  description = "Prefix applied to secret names (e.g. \"signoz-agents-dev\")."
  type        = string
}

variable "secret_values" {
  description = <<-EOT
    Map of logical secret name -> value for the application's credentials.
    Expected keys: database_url, signoz_webhook_secret,
    signoz_webhook_basic_auth_user, signoz_webhook_basic_auth_password,
    signoz_api_token, github_app_id, github_app_private_key,
    github_app_installation_id, gemini_api_key.
    Supply via a gitignored *.tfvars file or TF_VAR_secret_values — never
    a default here.
  EOT
  type        = map(string)
  sensitive   = true
}

variable "tls_validity_hours" {
  description = "Validity period, in hours, for the generated sandbox-pool TLS cert chain."
  type        = number
  default     = 8760 # 1 year
}
