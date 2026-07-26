# The 5 outputs required by contracts/aws-infra.md, plus one documented
# extension (sandbox_ecr_repository_url) needed because two images, not
# one, are built for this feature — see infra/README.md.

output "agents_api_url" {
  description = "ALB DNS name fronting the agents-service API. Note: the public frontend (frontend_url below) reaches this through CloudFront's /incidents*, /pull-requests* behaviors, not this URL directly."
  value       = local.agents_api_url
}

output "ecr_repository_url" {
  description = "Where CI pushes the agents-service image."
  value       = module.ecr_agents_service.repository_url
}

output "sandbox_ecr_repository_url" {
  description = "Extension beyond aws-infra.md's original contract: where CI pushes the video-streaming-app sandbox image consumed by the sandbox pool."
  value       = module.ecr_sandbox.repository_url
}

output "redis_endpoint" {
  value = module.elasticache.primary_endpoint_address
}

output "sandbox_pool_asg_name" {
  description = "For the deploy pipeline to trigger an instance refresh when the sandbox image changes."
  value       = module.sandbox_pool.asg_name
}

output "secrets_arns" {
  description = "Map of logical secret name -> Secrets Manager ARN, for ECS task definitions' secrets block."
  value       = module.secrets.secrets_arns
}

# --- Video transcoding (not part of the original aws-infra.md contract —
# this is a separate, later feature: the transcoding compute moving off
# GitHub Actions) ---------------------------------------------------------

output "transcoder_lambda_function_name" {
  description = "worker.js's TRANSCODE_LAMBDA_FUNCTION_NAME — invoked via lambda:InvokeFunction, not a Function URL."
  value       = module.transcoder_lambda.function_name
}

output "transcoder_ecr_repository_url" {
  value = module.ecr_transcoder.repository_url
}

# --- Public frontend + node-backend hosting ------------------------------

output "frontend_url" {
  description = "The public URL for Video-Streaming-App — serves the frontend and proxies /api*, /incidents*, /pull-requests* same-origin."
  value       = "https://${module.frontend_hosting.distribution_domain_name}"
}

output "frontend_s3_bucket" {
  description = "Sync the frontend's `npm run build` output here (aws s3 sync ...) after each deploy."
  value       = module.frontend_hosting.s3_bucket_name
}

output "frontend_cloudfront_distribution_id" {
  description = "For `aws cloudfront create-invalidation --paths '/*'` after each deploy."
  value       = module.frontend_hosting.distribution_id
}
