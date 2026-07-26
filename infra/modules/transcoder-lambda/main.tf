# The video-transcoding Lambda (replaces .github/workflows/transcode.yml —
# see Video-Streaming-App/transcoder-lambda/ for the handler). No VPC: B2,
# Neon, and Secrets Manager are all public endpoints, so this stays outside
# any VPC entirely for a faster cold start and no dependency on
# infra/modules/network.

resource "aws_cloudwatch_log_group" "this" {
  name              = "/aws/lambda/${var.name_prefix}-transcoder"
  retention_in_days = 14
}

resource "aws_iam_role" "this" {
  name = "${var.name_prefix}-transcoder-lambda"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy_attachment" "basic_execution" {
  role       = aws_iam_role.this.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_iam_role_policy" "secrets_read" {
  name = "${var.name_prefix}-transcoder-secrets-read"
  role = aws_iam_role.this.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["secretsmanager:GetSecretValue"]
      Resource = values(var.secrets_arns)
    }]
  })
}

resource "aws_lambda_function" "this" {
  function_name = "${var.name_prefix}-transcoder"
  role          = aws_iam_role.this.arn
  package_type  = "Image"
  image_uri     = var.image_uri

  memory_size = var.memory_size
  timeout     = var.timeout

  ephemeral_storage {
    size = var.ephemeral_storage_mb
  }

  environment {
    # Explicit, not derived via string concatenation from var.secrets_arns'
    # keys — "transcode_trigger_secret" upper-cased + "_SECRET_ARN" would
    # collide into TRANSCODE_TRIGGER_SECRET_SECRET_ARN, which
    # lib/secrets.js does not read. Keeping this explicit also makes the
    # contract with the handler's env var names self-evident here.
    variables = {
      B2_BUCKET_ID   = var.b2_bucket_id
      B2_BUCKET_NAME = var.b2_bucket_name

      DATABASE_URL_SECRET_ARN          = var.secrets_arns["database_url"]
      B2_APPLICATION_KEY_ID_SECRET_ARN = var.secrets_arns["b2_application_key_id"]
      B2_APPLICATION_KEY_SECRET_ARN    = var.secrets_arns["b2_application_key"]
      TRANSCODE_TRIGGER_SECRET_ARN     = var.secrets_arns["transcode_trigger_secret"]
    }
  }

  depends_on = [aws_cloudwatch_log_group.this]
}

# No Function URL: worker.js invokes this function via the standard
# lambda:InvokeFunction API (node-backend's task role granted
# lambda:InvokeFunction on this function, see infra/modules/ecs-service's
# task_role_policy_json), not a Function URL. This account has an
# undocumented restriction rejecting Function URL invocations from
# assumed-role sessions regardless of AuthType (NONE and AWS_IAM both
# 403'd — confirmed by reproducing the failure with the calling task
# role's own real assumed-role credentials, tested directly against AWS
# from outside ECS entirely) — see infra/README.md's troubleshooting note
# for the full investigation. lambda:InvokeFunction is unaffected.
