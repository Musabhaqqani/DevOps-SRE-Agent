terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
    tls = {
      source  = "hashicorp/tls"
      version = "~> 4.0"
    }
  }
}

# Two kinds of secrets:
#
# 1. Application credentials (`var.secret_values`) — one
#    aws_secretsmanager_secret per logical name, populated from a sensitive
#    input map so no value is ever hardcoded here. Values are supplied at
#    `terraform apply` time via a gitignored *.tfvars / TF_VAR_* env, never
#    committed (Constitution Principle I).
#
# 2. A generated mutual-TLS cert chain (CA + server + client) for the
#    sandbox pool's Docker daemon (contracts/aws-infra.md: "DOCKER_HOST ...
#    uses the instance's own Docker daemon" on AWS). Generating this here,
#    with the `tls` provider, means Terraform fully owns provisioning it —
#    no manual cert-minting step. The server cert is consumed by
#    sandbox-pool's launch-template user-data; the client cert is for a
#    future agents-worker code change (SANDBOX_EXECUTION_TARGET=ec2-pool
#    is not implemented in application code yet — see infra/README.md).

locals {
  # for_each can't iterate a sensitive map directly (Terraform blocks it —
  # resource instance keys surface in plan output, which could leak
  # values). Only the *keys* need to drive for_each; nonsensitive() here is
  # safe because secret names aren't the sensitive part, only their values
  # (referenced below via the still-sensitive var.secret_values map).
  secret_names = nonsensitive(toset(keys(var.secret_values)))
}

resource "aws_secretsmanager_secret" "app" {
  for_each = local.secret_names

  name = "${var.name_prefix}/${each.key}"
}

resource "aws_secretsmanager_secret_version" "app" {
  for_each = local.secret_names

  secret_id     = aws_secretsmanager_secret.app[each.key].id
  secret_string = var.secret_values[each.key]

  # Allow out-of-band rotation (e.g. a GitHub App key re-issued in the AWS
  # console) without a subsequent `terraform apply` clobbering it back to
  # the value in .tfvars.
  lifecycle {
    ignore_changes = [secret_string]
  }
}

# --- Sandbox-pool mutual TLS cert chain -------------------------------

resource "tls_private_key" "ca" {
  algorithm = "RSA"
  rsa_bits  = 2048
}

resource "tls_self_signed_cert" "ca" {
  private_key_pem = tls_private_key.ca.private_key_pem

  subject {
    common_name  = "${var.name_prefix}-sandbox-ca"
    organization = var.name_prefix
  }

  validity_period_hours = var.tls_validity_hours
  is_ca_certificate     = true

  allowed_uses = [
    "cert_signing",
    "crl_signing",
    "digital_signature",
    "key_encipherment",
  ]
}

resource "tls_private_key" "server" {
  algorithm = "RSA"
  rsa_bits  = 2048
}

resource "tls_cert_request" "server" {
  private_key_pem = tls_private_key.server.private_key_pem

  subject {
    common_name  = "sandbox-pool.${var.name_prefix}.internal"
    organization = var.name_prefix
  }
}

resource "tls_locally_signed_cert" "server" {
  cert_request_pem   = tls_cert_request.server.cert_request_pem
  ca_private_key_pem = tls_private_key.ca.private_key_pem
  ca_cert_pem        = tls_self_signed_cert.ca.cert_pem

  validity_period_hours = var.tls_validity_hours

  allowed_uses = [
    "digital_signature",
    "key_encipherment",
    "server_auth",
  ]
}

resource "tls_private_key" "client" {
  algorithm = "RSA"
  rsa_bits  = 2048
}

resource "tls_cert_request" "client" {
  private_key_pem = tls_private_key.client.private_key_pem

  subject {
    common_name  = "agents-worker.${var.name_prefix}.internal"
    organization = var.name_prefix
  }
}

resource "tls_locally_signed_cert" "client" {
  cert_request_pem   = tls_cert_request.client.cert_request_pem
  ca_private_key_pem = tls_private_key.ca.private_key_pem
  ca_cert_pem        = tls_self_signed_cert.ca.cert_pem

  validity_period_hours = var.tls_validity_hours

  allowed_uses = [
    "digital_signature",
    "key_encipherment",
    "client_auth",
  ]
}

resource "aws_secretsmanager_secret" "tls_ca" {
  name = "${var.name_prefix}/sandbox-tls-ca"
}

resource "aws_secretsmanager_secret_version" "tls_ca" {
  secret_id     = aws_secretsmanager_secret.tls_ca.id
  secret_string = tls_self_signed_cert.ca.cert_pem
}

resource "aws_secretsmanager_secret" "tls_server" {
  name = "${var.name_prefix}/sandbox-tls-server"
}

resource "aws_secretsmanager_secret_version" "tls_server" {
  secret_id = aws_secretsmanager_secret.tls_server.id
  secret_string = jsonencode({
    cert = tls_locally_signed_cert.server.cert_pem
    key  = tls_private_key.server.private_key_pem
    ca   = tls_self_signed_cert.ca.cert_pem
  })
}

resource "aws_secretsmanager_secret" "tls_client" {
  name = "${var.name_prefix}/sandbox-tls-client"
}

resource "aws_secretsmanager_secret_version" "tls_client" {
  secret_id = aws_secretsmanager_secret.tls_client.id
  secret_string = jsonencode({
    cert = tls_locally_signed_cert.client.cert_pem
    key  = tls_private_key.client.private_key_pem
    ca   = tls_self_signed_cert.ca.cert_pem
  })
}
