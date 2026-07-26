variable "name_prefix" {
  type = string
}

variable "node_backend_alb_dns_name" {
  type = string
}

variable "agents_api_alb_dns_name" {
  type = string
}

variable "price_class" {
  description = "CloudFront price class. PriceClass_100 (US/Europe only) is the cheapest, dev-appropriate default."
  type        = string
  default     = "PriceClass_100"
}
