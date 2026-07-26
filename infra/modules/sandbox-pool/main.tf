# Capacity-bounded EC2 Auto Scaling Group running Sandbox Validation —
# the one component needing real Docker-in-Docker (ephemeral per-incident
# containers), which Fargate's managed, non-privileged runtime doesn't
# support (research.md §11). Sized against the Capacity contract's hard
# ceiling: at most 3 sandbox attempts can ever be in flight for a single
# incident (FR-013) — see variables.tf defaults.

data "aws_ami" "al2023" {
  most_recent = true
  owners      = ["amazon"]

  filter {
    name   = "name"
    values = ["al2023-ami-*-x86_64"]
  }

  filter {
    name   = "architecture"
    values = ["x86_64"]
  }
}

locals {
  ecr_registry_host = split("/", var.sandbox_image_uri)[0]
}

resource "aws_security_group" "this" {
  name        = "${var.name_prefix}-sandbox-pool-sg"
  description = "Docker daemon (2376/tcp+TLS) reachable only from agents-worker"
  vpc_id      = var.vpc_id

  ingress {
    from_port       = 2376
    to_port         = 2376
    protocol        = "tcp"
    security_groups = [var.ecs_worker_sg_id]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name = "${var.name_prefix}-sandbox-pool-sg"
  }
}

resource "aws_iam_role" "instance" {
  name = "${var.name_prefix}-sandbox-pool-instance"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ec2.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy_attachment" "ssm" {
  role       = aws_iam_role.instance.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_role_policy" "ecr_pull" {
  name = "${var.name_prefix}-sandbox-pool-ecr-pull"
  role = aws_iam_role.instance.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["ecr:GetAuthorizationToken"]
        Resource = "*"
      },
      {
        Effect = "Allow"
        Action = [
          "ecr:BatchGetImage",
          "ecr:GetDownloadUrlForLayer",
          "ecr:BatchCheckLayerAvailability",
        ]
        Resource = var.sandbox_ecr_repository_arn
      }
    ]
  })
}

resource "aws_iam_role_policy" "tls_secret_read" {
  name = "${var.name_prefix}-sandbox-pool-tls-secret-read"
  role = aws_iam_role.instance.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["secretsmanager:GetSecretValue"]
      Resource = var.tls_server_secret_arn
    }]
  })
}

resource "aws_iam_instance_profile" "this" {
  name = "${var.name_prefix}-sandbox-pool"
  role = aws_iam_role.instance.name
}

resource "aws_launch_template" "this" {
  name_prefix   = "${var.name_prefix}-sandbox-pool-"
  image_id      = data.aws_ami.al2023.id
  instance_type = var.instance_type

  iam_instance_profile {
    arn = aws_iam_instance_profile.this.arn
  }

  vpc_security_group_ids = [aws_security_group.this.id]

  user_data = base64encode(templatefile("${path.module}/user_data.sh.tpl", {
    aws_region            = var.aws_region
    tls_server_secret_arn = var.tls_server_secret_arn
    ecr_registry_host     = local.ecr_registry_host
    sandbox_image_uri     = var.sandbox_image_uri
  }))

  tag_specifications {
    resource_type = "instance"
    tags = {
      Name = "${var.name_prefix}-sandbox-pool"
    }
  }
}

resource "aws_autoscaling_group" "this" {
  name                = var.asg_name
  vpc_zone_identifier = var.private_subnet_ids
  min_size            = var.min_size
  desired_capacity    = var.desired_capacity
  max_size            = var.max_size

  launch_template {
    id      = aws_launch_template.this.id
    version = "$Latest"
  }

  tag {
    key                 = "Name"
    value               = "${var.name_prefix}-sandbox-pool"
    propagate_at_launch = true
  }
}

# Simplest available scale-out signal for this phase without a custom
# CloudWatch metric pipeline: average CPU across the pool. A future
# revision could target queue depth (sandbox requests waiting) once the
# ec2-pool provisioner emits that metric.
resource "aws_autoscaling_policy" "cpu_target_tracking" {
  name                   = "${var.name_prefix}-sandbox-pool-cpu"
  autoscaling_group_name = aws_autoscaling_group.this.name
  policy_type            = "TargetTrackingScaling"

  target_tracking_configuration {
    predefined_metric_specification {
      predefined_metric_type = "ASGAverageCPUUtilization"
    }
    target_value = 60
  }
}
