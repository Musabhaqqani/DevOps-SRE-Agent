output "secrets_arns" {
  description = "Map of logical app-secret name -> Secrets Manager ARN, for ECS task definitions' `secrets` block."
  value       = { for k, v in aws_secretsmanager_secret.app : k => v.arn }
}

output "tls_ca_secret_arn" {
  value = aws_secretsmanager_secret.tls_ca.arn
}

output "tls_server_secret_arn" {
  description = "ARN of the JSON secret ({cert, key, ca}) the sandbox-pool launch template fetches for its Docker daemon TLS config."
  value       = aws_secretsmanager_secret.tls_server.arn
}

output "tls_client_secret_arn" {
  description = "ARN of the JSON secret ({cert, key, ca}) a future ec2-pool provisioner implementation would fetch to talk to the sandbox pool."
  value       = aws_secretsmanager_secret.tls_client.arn
}
