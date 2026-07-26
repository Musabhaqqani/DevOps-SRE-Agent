output "distribution_domain_name" {
  value = aws_cloudfront_distribution.this.domain_name
}

output "distribution_id" {
  description = "For `aws cloudfront create-invalidation` after each deploy."
  value       = aws_cloudfront_distribution.this.id
}

output "s3_bucket_name" {
  description = "For `aws s3 sync` after each frontend build."
  value       = aws_s3_bucket.frontend.bucket
}
