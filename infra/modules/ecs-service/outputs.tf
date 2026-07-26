output "alb_dns_name" {
  description = "ALB DNS name — the agents_api_url contract output."
  value       = aws_lb.this.dns_name
}

output "service_security_group_id" {
  value = aws_security_group.service.id
}

output "service_name" {
  value = aws_ecs_service.this.name
}
