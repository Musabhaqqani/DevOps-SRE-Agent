output "service_security_group_id" {
  description = "Consumed by sandbox-pool's security group (2376 ingress) and elasticache's allow-list."
  value       = aws_security_group.service.id
}

output "service_name" {
  value = aws_ecs_service.this.name
}
