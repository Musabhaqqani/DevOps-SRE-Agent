output "function_name" {
  description = "worker.js's TRANSCODE_LAMBDA_FUNCTION_NAME — invoked via lambda:InvokeFunction, not a Function URL."
  value       = aws_lambda_function.this.function_name
}

output "function_arn" {
  description = "For scoping a caller's IAM policy (e.g. node-backend's task role) to lambda:InvokeFunction on this function."
  value       = aws_lambda_function.this.arn
}
