# The agents-worker Fargate service: same image as agents-api, entrypoint
# overridden to `python -m app.worker` (the LangGraph orchestration loop —
# RCA/Fixer/Reviewer). No public exposure — it only makes outbound calls
# (Redis, Neon, SigNoz, GitHub, Gemini, and the sandbox pool's Docker
# daemon over TLS).
#
# This is also the service whose task role gets ec2:DescribeInstances,
# scoped to the sandbox-pool ASG's tag — a future application-side
# SANDBOX_EXECUTION_TARGET=ec2-pool implementation would use this to
# resolve a live sandbox-pool instance's private IP and set
# DOCKER_HOST=tcp://<ip>:2376 (see infra/modules/sandbox-pool and
# infra/README.md's known-gap note).

resource "aws_cloudwatch_log_group" "this" {
  name              = "/ecs/${var.name_prefix}-agents-worker"
  retention_in_days = 14
}

resource "aws_iam_role" "execution" {
  name = "${var.name_prefix}-agents-worker-execution"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ecs-tasks.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy_attachment" "execution_managed" {
  role       = aws_iam_role.execution.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

resource "aws_iam_role_policy" "execution_secrets" {
  name = "${var.name_prefix}-agents-worker-secrets-read"
  role = aws_iam_role.execution.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["secretsmanager:GetSecretValue"]
      Resource = concat(values(var.secrets_arns), [var.sandbox_tls_client_secret_arn])
    }]
  })
}

resource "aws_iam_role" "task" {
  name = "${var.name_prefix}-agents-worker-task"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ecs-tasks.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

# Scoped so the worker can discover a live sandbox-pool instance's private
# IP for SANDBOX_EXECUTION_TARGET=ec2-pool. DescribeInstances doesn't
# support resource-level ARN scoping, so the practical limit is the
# request-level tag Condition below — documented as a known least-privilege
# limitation in infra/README.md, not IAM-enforced beyond this Condition.
resource "aws_iam_role_policy" "task_describe_sandbox_pool" {
  name = "${var.name_prefix}-agents-worker-describe-sandbox-pool"
  role = aws_iam_role.task.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["ec2:DescribeInstances"]
      Resource = "*"
      Condition = {
        StringEquals = {
          "ec2:ResourceTag/aws:autoscaling:groupName" = var.sandbox_pool_asg_name
        }
      }
    }]
  })
}

resource "aws_security_group" "service" {
  name        = "${var.name_prefix}-agents-worker-sg"
  description = "agents-worker Fargate task security group (outbound only)"
  vpc_id      = var.vpc_id

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name = "${var.name_prefix}-agents-worker-sg"
  }
}

resource "aws_ecs_task_definition" "this" {
  family                   = "${var.name_prefix}-agents-worker"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = var.cpu
  memory                   = var.memory
  execution_role_arn       = aws_iam_role.execution.arn
  task_role_arn            = aws_iam_role.task.arn

  container_definitions = jsonencode([
    {
      name        = "agents-worker"
      image       = var.image_uri
      essential   = true
      command     = ["python", "-m", "app.worker"]
      environment = [for k, v in var.env_vars : { name = k, value = v }]
      secrets = concat(
        [for k, arn in var.secrets_arns : { name = upper(k), valueFrom = arn }],
        [{ name = "SANDBOX_TLS_CLIENT_BUNDLE", valueFrom = var.sandbox_tls_client_secret_arn }]
      )
      logConfiguration = {
        logDriver = "awslogs"
        options = {
          "awslogs-group"         = aws_cloudwatch_log_group.this.name
          "awslogs-region"        = var.aws_region
          "awslogs-stream-prefix" = "agents-worker"
        }
      }
    }
  ])
}

resource "aws_ecs_service" "this" {
  name            = "${var.name_prefix}-agents-worker"
  cluster         = var.cluster_id
  task_definition = aws_ecs_task_definition.this.arn
  desired_count   = var.desired_count
  launch_type     = "FARGATE"

  network_configuration {
    subnets          = var.private_subnet_ids
    security_groups  = [aws_security_group.service.id]
    assign_public_ip = false
  }
}
