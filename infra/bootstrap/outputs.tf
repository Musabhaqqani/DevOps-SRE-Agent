output "state_bucket_name" {
  description = "S3 bucket name to reference from environments/<env>/backend.tf."
  value       = aws_s3_bucket.tfstate.bucket
}

output "lock_table_name" {
  description = "DynamoDB table name to reference from environments/<env>/backend.tf."
  value       = aws_dynamodb_table.tflock.name
}
