#!/bin/bash
# Bootstraps a sandbox-pool instance: installs Docker, exposes its daemon
# over TCP+TLS to the agents-worker security group only (contracts/aws-infra.md:
# "DOCKER_HOST ... uses the instance's own Docker daemon"), and pre-pulls
# the sandbox image so the first sandbox provisioned on this instance
# doesn't pay a cold-pull cost.
set -euxo pipefail

dnf install -y docker unzip jq

systemctl enable docker
systemctl start docker

mkdir -p /etc/docker/certs

# Fetch the generated server TLS bundle (cert, key, ca — all three in one
# JSON secret, see infra/modules/secrets) using the instance's own IAM role.
aws secretsmanager get-secret-value \
  --region "${aws_region}" \
  --secret-id "${tls_server_secret_arn}" \
  --query SecretString --output text > /tmp/tls-bundle.json

jq -r '.cert' /tmp/tls-bundle.json > /etc/docker/certs/server-cert.pem
jq -r '.key' /tmp/tls-bundle.json > /etc/docker/certs/server-key.pem
jq -r '.ca' /tmp/tls-bundle.json > /etc/docker/certs/ca.pem
chmod 600 /etc/docker/certs/server-key.pem
rm -f /tmp/tls-bundle.json

mkdir -p /etc/systemd/system/docker.service.d
cat > /etc/systemd/system/docker.service.d/override.conf <<'EOF'
[Service]
ExecStart=
ExecStart=/usr/bin/dockerd \
  -H unix:///var/run/docker.sock \
  -H tcp://0.0.0.0:2376 \
  --tlsverify \
  --tlscacert=/etc/docker/certs/ca.pem \
  --tlscert=/etc/docker/certs/server-cert.pem \
  --tlskey=/etc/docker/certs/server-key.pem
EOF

systemctl daemon-reload
systemctl restart docker

# Pre-pull the sandbox image so the first fix-validation attempt on this
# instance doesn't stall on an image pull.
aws ecr get-login-password --region "${aws_region}" \
  | docker login --username AWS --password-stdin "${ecr_registry_host}"
docker pull "${sandbox_image_uri}" || true
