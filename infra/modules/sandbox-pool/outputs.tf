output "asg_name" {
  description = "The sandbox_pool_asg_name contract output."
  value       = aws_autoscaling_group.this.name
}

output "security_group_id" {
  value = aws_security_group.this.id
}
