# Terraform backend blocks can't reference variables, so these values are
# literal — they must match infra/bootstrap's outputs (state_bucket_name /
# lock_table_name) for whatever name_prefix/environment you bootstrapped
# with. Defaults match this file's own variables.tf defaults
# (name_prefix=signoz-agents, environment=dev). If you bootstrapped with
# different values, override at init time instead of editing this file:
#
#   terraform init \
#     -backend-config="bucket=<your-bucket>" \
#     -backend-config="dynamodb_table=<your-table>"

terraform {
  backend "s3" {
    bucket         = "signoz-agents-tfstate-dev"
    key            = "agents-service/dev/terraform.tfstate"
    region         = "us-east-1"
    dynamodb_table = "signoz-agents-tflock-dev"
    encrypt        = true
  }
}
