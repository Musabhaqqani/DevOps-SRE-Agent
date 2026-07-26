# One-time bootstrap for the `environments/dev` remote state backend.
#
# This config intentionally has its own *local* state (no S3 backend block)
# — it creates the S3 bucket + DynamoDB lock table that `environments/dev`
# then points its own backend.tf at. Run this exactly once per AWS account,
# before running `terraform init` anywhere under `infra/environments/`.
#
#   cd infra/bootstrap
#   terraform init
#   terraform apply
#
# The resulting bucket/table names are deterministic (derived from
# `name_prefix`), so `environments/dev/backend.tf` can reference them by
# name directly without needing a `terraform_remote_state` data source.

terraform {
  required_version = ">= 1.7.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = var.aws_region
}

resource "aws_s3_bucket" "tfstate" {
  bucket = "${var.name_prefix}-tfstate-${var.environment}"

  # State history is the only backup for this bucket's contents — losing it
  # loses the ability to safely diff/destroy the environment it describes.
  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_s3_bucket_versioning" "tfstate" {
  bucket = aws_s3_bucket.tfstate.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "tfstate" {
  bucket = aws_s3_bucket.tfstate.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_public_access_block" "tfstate" {
  bucket = aws_s3_bucket.tfstate.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_dynamodb_table" "tflock" {
  name         = "${var.name_prefix}-tflock-${var.environment}"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "LockID"

  attribute {
    name = "LockID"
    type = "S"
  }
}
