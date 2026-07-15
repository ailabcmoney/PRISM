# PRISM Sandbox Deployment (Lightsail + Terraform + GitHub Actions) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deploy the full PRISM app (FastAPI backend + in-process ffmpeg render worker + Vite frontend) end-to-end in the AWS Workshop Studio sandbox, provisioned by Terraform and shipped by GitHub Actions, with the frontend and API served same-origin behind one CloudFront domain.

**Architecture:** One Lightsail VM runs the backend via docker-compose (API + render worker in one process, SQLite + renders on the instance SSD). A single CloudFront distribution serves the Vite frontend from a private S3 bucket (default behavior) and proxies `/api/*` and `/assets/*` to a Lightsail Load Balancer (HTTP origin) → the instance. GitHub Actions authenticates to AWS via an IAM OIDC role (keyless), runs `terraform apply`, then rsyncs code to the instance and syncs the frontend build to S3.

**Tech Stack:** Terraform ≥1.10 (AWS provider ~>5.70, S3 backend with native lockfile), AWS Lightsail (instance + LB), S3 + CloudFront, IAM OIDC, Docker + docker-compose, GitHub Actions, Python 3.12 / FastAPI / faster-whisper / OpenAI SDK, ffmpeg.

## Global Constraints

- **Account / region:** `519286399668` / `us-east-1` only (`ap-east-2` not opted-in). Region is hardcoded everywhere.
- **Guardrails (verified via `iam simulate-principal-policy`):** ALLOWED = Lightsail (all), S3, CloudFront, Route53, IAM (OIDC/Role/Policy/User/AccessKey/PassRole), CloudWatch Alarm. DENIED = ECS/Fargate, ECR, ELB(ALB/NLB/classic), Lambda, EC2 `RunInstances`, CloudFormation, DynamoDB, SSM, Secrets Manager, SNS/SQS, EventBridge, StepFunctions, CloudWatch Logs, API Gateway, App Runner, Beanstalk, Amplify. **Do not use any denied service.**
- **No DynamoDB → Terraform S3 backend uses `use_lockfile = true` (native S3 locking).** No `dynamodb_table`.
- **No custom domain.** HTTPS is CloudFront's default `*.cloudfront.net` certificate. The Lightsail LB is HTTP-only (a stable DNS origin for CloudFront); it is NOT the TLS terminator (Lightsail managed certs require a custom domain the sandbox lacks).
- **Same-origin:** frontend and API share the CloudFront domain; the frontend calls the backend via relative `/api/...` paths. No CORS work (the app's existing CORS middleware only matters for local dev).
- **Repo:** `ailabcmoney/PRISM`. OIDC trust subject scoped to `repo:ailabcmoney/PRISM:*`.
- **Data bucket (read-only, delete-protected):** `hackathon-519286399668-us-east-1-an` — holds source videos `3654414_video.mp4` (+`3654414_log.csv`) and `6910008_*`. Never write to or delete from it.
- **Credentials:** the sandbox admin creds live as `AWS_*` exports in `~/.zshrc` and expire ~12h. Because the Claude Bash shell inherits stale env vars, prefix every local `aws`/`terraform` command with `source <scratchpad>/aws-creds.sh &&` (re-reads `~/.zshrc`), or run in a shell where you have `eval "$(grep -E '^export AWS_' ~/.zshrc)"`. Re-login + re-export when they lapse.
- **LLM config (required for the render/planning pipeline):** `OPENAI_BASE_URL=https://xlab-test.cmoney.tw/litellm/v1`, `OPENAI_API_KEY=<CMoney LiteLLM virtual key — operator supplies>`, `OPENAI_MODEL=gpt-5.4`. These are read by `backend/llm/client.py` from a repo-root `.env`. The API key is the only real secret; it is injected at deploy time, never committed.
- **TDD-for-infra:** each task's "test" is `terraform validate` + `plan` (or `docker build`/`curl`) then `apply` + a concrete verification command whose expected output is shown. Commit after each green task.

---

### Task 0: M0 Spike — prove the guardrail permits Lightsail + IAM at runtime

The simulator says "allowed", but SCPs are not fully evaluated by the simulator (App Runner was simulator-`implicitDeny` yet also SCP-blocked). **Gate for everything else.** No committed code; this is a manual go/no-go.

**Files:** none (throwaway CLI).

- [ ] **Step 1: Load creds and confirm identity**

Run:
```bash
source /private/tmp/claude-501/-Users-a04-0214-0370-dev-cmoney-Hackathon-PRISM-CLAUDE/5117e636-b8c7-4baa-8f73-3fbe52feeb88/scratchpad/aws-creds.sh
aws sts get-caller-identity --query Arn --output text
```
Expected: `arn:aws:sts::519286399668:assumed-role/WSParticipantRole/Participant`

- [ ] **Step 2: Create a throwaway nano Lightsail instance**

Run:
```bash
aws lightsail create-instances --region us-east-1 \
  --instance-names spike-check \
  --availability-zone us-east-1a \
  --blueprint-id ubuntu_22_04 \
  --bundle-id nano_3_0
```
Expected: JSON `operations[].status` = `Started` / `Succeeded` (NOT an `AccessDenied`/SCP error).
**If AccessDenied:** STOP — the SCP blocks Lightsail; do not proceed. Re-open the design (fallback: S3+CloudFront frontend only, or reconsider account).

- [ ] **Step 3: Confirm it reaches `running` and IAM user creation works**

Run:
```bash
aws lightsail get-instance-state --region us-east-1 --instance-name spike-check --query 'state.name' --output text
aws iam create-user --user-name spike-check-user --query 'User.UserName' --output text
aws iam create-access-key --user-name spike-check-user --query 'AccessKey.AccessKeyId' --output text
```
Expected: instance state becomes `running` within ~1–2 min; IAM user + access key created (real ARNs, no deny).

- [ ] **Step 4: Tear down the spike (leave nothing behind)**

Run:
```bash
aws iam list-access-keys --user-name spike-check-user --query 'AccessKeyMetadata[].AccessKeyId' --output text \
  | tr '\t' '\n' | xargs -I{} aws iam delete-access-key --user-name spike-check-user --access-key-id {}
aws iam delete-user --user-name spike-check-user
aws lightsail delete-instance --region us-east-1 --instance-name spike-check
```
Expected: all succeed. **Gate passed → proceed.**

---

### Task 1: Backend containerization (repo, locally testable)

**Files:**
- Create: `Dockerfile`
- Create: `docker-compose.yml`
- Create: `.dockerignore`
- Create: `.env.example`

**Interfaces:**
- Produces: a container that serves `uvicorn backend.api.app:app` on `0.0.0.0:8000`, persists app state under `/data` (`PRISM_DATA_DIR=/data`), caches the whisper model under `/root/.cache/huggingface`. Consumed by Task 3 (instance) and Task 6 (CI deploy).

- [ ] **Step 1: Write `.dockerignore`**

```
.git
.venv
node_modules
web/node_modules
web/dist
.local
__pycache__
*.pyc
.env
docs
```

- [ ] **Step 2: Write `Dockerfile`**

```dockerfile
FROM python:3.12-slim

# ffmpeg brings both ffmpeg and ffprobe (create_session probes duration with ffprobe)
RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml ./
COPY backend ./backend
COPY assets ./assets
RUN pip install --no-cache-dir .

ENV PRISM_DATA_DIR=/data
EXPOSE 8000
CMD ["uvicorn", "backend.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
```

- [ ] **Step 3: Write `docker-compose.yml`**

```yaml
services:
  api:
    build: .
    ports:
      - "8000:8000"
    env_file:
      - .env
    volumes:
      - prism-data:/data
      - hf-cache:/root/.cache/huggingface
    restart: unless-stopped

volumes:
  prism-data:
  hf-cache:
```

- [ ] **Step 4: Write `.env.example`**

```dotenv
# Copy to .env at deploy time. .env is gitignored — never commit real keys.
PRISM_DATA_DIR=/data
OPENAI_BASE_URL=https://xlab-test.cmoney.tw/litellm/v1
OPENAI_API_KEY=REPLACE_WITH_LITELLM_VIRTUAL_KEY
OPENAI_MODEL=gpt-5.4
```

- [ ] **Step 5: Build and smoke-test locally**

Run:
```bash
cp .env.example .env   # health check does not need a real key
docker compose up -d --build
sleep 5
curl -sS http://localhost:8000/api/health
```
Expected: `{"status":"ok"}`

- [ ] **Step 6: Tear down local test and commit**

Run:
```bash
docker compose down -v
git add Dockerfile docker-compose.yml .dockerignore .env.example
git commit -m "feat(deploy): containerize backend (ffmpeg + uvicorn, /data volume)"
```
(Confirm `.env` is gitignored; if not, add it in this commit.)

---

### Task 2: `infra/bootstrap` — TF state bucket + GitHub OIDC provider + deploy role

Run once locally with sandbox admin creds. Local state (cannot store state in the bucket it creates).

**Files:**
- Create: `infra/bootstrap/versions.tf`
- Create: `infra/bootstrap/main.tf`
- Create: `infra/bootstrap/outputs.tf`
- Create: `infra/.gitignore`

**Interfaces:**
- Produces: S3 bucket `prism-tfstate-519286399668` (Task 3 backend); OIDC provider ARN; `GitHubActionsDeployRole` ARN (Task 6 assumes it).

- [ ] **Step 1: Write `infra/.gitignore`**

```
**/.terraform/*
*.tfstate
*.tfstate.*
.terraform.lock.hcl
```

- [ ] **Step 2: Write `infra/bootstrap/versions.tf`**

```hcl
terraform {
  required_version = ">= 1.10"
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 5.70" }
  }
}
provider "aws" {
  region = "us-east-1"
}
```

- [ ] **Step 3: Write `infra/bootstrap/main.tf`**

```hcl
locals {
  account_id  = "519286399668"
  state_bucket = "prism-tfstate-519286399668"
  github_repo = "ailabcmoney/PRISM"
}

# --- Terraform state bucket for the app layer ---
resource "aws_s3_bucket" "state" {
  bucket = local.state_bucket
}
resource "aws_s3_bucket_versioning" "state" {
  bucket = aws_s3_bucket.state.id
  versioning_configuration { status = "Enabled" }
}
resource "aws_s3_bucket_public_access_block" "state" {
  bucket                  = aws_s3_bucket.state.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# --- GitHub Actions OIDC provider (keyless CI) ---
resource "aws_iam_openid_connect_provider" "github" {
  url             = "https://token.actions.githubusercontent.com"
  client_id_list  = ["sts.amazonaws.com"]
  # AWS no longer validates this for the GitHub issuer, but the field is required.
  thumbprint_list = ["6938fd4d98bab03faadb97b34396831e3780aea1"]
}

data "aws_iam_policy_document" "trust" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]
    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github.arn]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }
    condition {
      test     = "StringLike"
      variable = "token.actions.githubusercontent.com:sub"
      values   = ["repo:${local.github_repo}:*"]
    }
  }
}

resource "aws_iam_role" "deploy" {
  name               = "GitHubActionsDeployRole"
  assume_role_policy = data.aws_iam_policy_document.trust.json
}

# Scoped to the services this study is allowed to use.
data "aws_iam_policy_document" "deploy_perms" {
  statement {
    sid       = "Lightsail"
    actions   = ["lightsail:*"]
    resources = ["*"]
  }
  statement {
    sid       = "CloudFront"
    actions   = ["cloudfront:*"]
    resources = ["*"]
  }
  statement {
    sid       = "S3"
    actions   = ["s3:*"]
    resources = [
      "arn:aws:s3:::${local.state_bucket}", "arn:aws:s3:::${local.state_bucket}/*",
      "arn:aws:s3:::prism-site-${local.account_id}", "arn:aws:s3:::prism-site-${local.account_id}/*",
    ]
  }
  statement {
    sid       = "IamForReaderUser"
    actions   = [
      "iam:CreateUser", "iam:DeleteUser", "iam:GetUser", "iam:TagUser",
      "iam:CreateAccessKey", "iam:DeleteAccessKey", "iam:ListAccessKeys",
      "iam:PutUserPolicy", "iam:DeleteUserPolicy", "iam:GetUserPolicy",
      "iam:PassRole",
    ]
    resources = ["*"]
  }
}
resource "aws_iam_role_policy" "deploy" {
  name   = "deploy-perms"
  role   = aws_iam_role.deploy.id
  policy = data.aws_iam_policy_document.deploy_perms.json
}
```

- [ ] **Step 4: Write `infra/bootstrap/outputs.tf`**

```hcl
output "state_bucket"      { value = aws_s3_bucket.state.bucket }
output "deploy_role_arn"   { value = aws_iam_role.deploy.arn }
output "oidc_provider_arn" { value = aws_iam_openid_connect_provider.github.arn }
```

- [ ] **Step 5: Init, validate, plan**

Run (with creds sourced):
```bash
cd infra/bootstrap
terraform init
terraform validate && terraform plan -out tf.plan
```
Expected: validate `Success`; plan shows the S3 bucket, OIDC provider, role, role policy to be created.

- [ ] **Step 6: Apply and verify**

Run:
```bash
terraform apply tf.plan
terraform output deploy_role_arn
aws s3api head-bucket --bucket prism-tfstate-519286399668 && echo "STATE BUCKET OK"
aws iam list-open-id-connect-providers --query 'OpenIDConnectProviderList[].Arn' --output text
```
Expected: role ARN printed; `STATE BUCKET OK`; the OIDC provider ARN listed. **Record `deploy_role_arn` — needed in Task 6.**

- [ ] **Step 7: Commit (config only; state is gitignored)**

```bash
git add infra/.gitignore infra/bootstrap/
git commit -m "feat(deploy): bootstrap TF (state bucket, GitHub OIDC provider, deploy role)"
```

---

### Task 3: `infra/app` backend — Lightsail instance + LB + S3-reader user

**Files:**
- Create: `infra/app/versions.tf` (S3 backend, native lockfile)
- Create: `infra/app/variables.tf`
- Create: `infra/app/compute.tf` (instance, key pair, ports, LB)
- Create: `infra/app/iam.tf` (prism-s3-reader user)
- Create: `infra/app/user_data.sh`
- Create: `infra/app/outputs.tf`

**Interfaces:**
- Consumes: state bucket from Task 2.
- Produces: `aws_lightsail_lb.prism.dns_name` (Task 4 CloudFront origin), `aws_lightsail_static_ip.prism.ip_address` (Task 6 SSH target), `lightsail_private_key` + `s3_reader_access_key_id`/`_secret` outputs (sensitive; Task 5/6).

- [ ] **Step 1: Write `infra/app/versions.tf`**

```hcl
terraform {
  required_version = ">= 1.10"
  backend "s3" {
    bucket       = "prism-tfstate-519286399668"
    key          = "app/terraform.tfstate"
    region       = "us-east-1"
    encrypt      = true
    use_lockfile = true
  }
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 5.70" }
  }
}
provider "aws" {
  region = "us-east-1"
}
```

- [ ] **Step 2: Write `infra/app/variables.tf`**

```hcl
variable "account_id"  { default = "519286399668" }
variable "data_bucket" { default = "hackathon-519286399668-us-east-1-an" }
variable "az"          { default = "us-east-1a" }
```

- [ ] **Step 3: Write `infra/app/iam.tf` (read-only S3 reader for the VM's seed step)**

```hcl
resource "aws_iam_user" "s3_reader" {
  name = "prism-s3-reader"
}
resource "aws_iam_user_policy" "s3_reader" {
  name = "read-data-bucket"
  user = aws_iam_user.s3_reader.name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["s3:GetObject", "s3:ListBucket"]
      Resource = [
        "arn:aws:s3:::${var.data_bucket}",
        "arn:aws:s3:::${var.data_bucket}/*",
      ]
    }]
  })
}
resource "aws_iam_access_key" "s3_reader" {
  user = aws_iam_user.s3_reader.name
}
```

- [ ] **Step 4: Write `infra/app/user_data.sh` (first-boot host prep only; code arrives via CI in Task 6)**

```bash
#!/bin/bash
set -euxo pipefail
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y ca-certificates curl git ffmpeg unzip
# Docker + compose plugin
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo $VERSION_CODENAME) stable" > /etc/apt/sources.list.d/docker.list
apt-get update
apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
# AWS CLI v2 (for the seed step pulling from S3)
curl -fsSL "https://awscli.amazonaws.com/awscli-exe-linux-$(uname -m).zip" -o /tmp/awscliv2.zip
unzip -q /tmp/awscliv2.zip -d /tmp && /tmp/aws/install
usermod -aG docker ubuntu
mkdir -p /opt/prism-src
chown ubuntu:ubuntu /opt/prism-src
```

- [ ] **Step 5: Write `infra/app/compute.tf`**

```hcl
resource "aws_lightsail_key_pair" "prism" {
  name = "prism-key"
}

resource "aws_lightsail_instance" "prism" {
  name              = "prism-backend"
  availability_zone = var.az
  blueprint_id      = "ubuntu_22_04"
  bundle_id         = "large_3_0" # 8 GB RAM / 2 vCPU / 160 GB SSD
  key_pair_name     = aws_lightsail_key_pair.prism.name
  user_data         = file("${path.module}/user_data.sh")
}

resource "aws_lightsail_static_ip" "prism" {
  name = "prism-ip"
}
resource "aws_lightsail_static_ip_attachment" "prism" {
  static_ip_name = aws_lightsail_static_ip.prism.name
  instance_name  = aws_lightsail_instance.prism.name
}

resource "aws_lightsail_instance_public_ports" "prism" {
  instance_name = aws_lightsail_instance.prism.name
  port_info { protocol = "tcp", from_port = 22,   to_port = 22 }   # SSH deploy (GH runners = dynamic IPs)
  port_info { protocol = "tcp", from_port = 8000, to_port = 8000 } # LB -> instance
}

resource "aws_lightsail_lb" "prism" {
  name              = "prism-lb"
  health_check_path = "/api/health"
  instance_port     = 8000
}
resource "aws_lightsail_lb_attachment" "prism" {
  lb_name       = aws_lightsail_lb.prism.name
  instance_name = aws_lightsail_instance.prism.name
}
```

- [ ] **Step 6: Write `infra/app/outputs.tf`**

```hcl
output "lb_dns_name"            { value = aws_lightsail_lb.prism.dns_name }
output "instance_ip"            { value = aws_lightsail_static_ip.prism.ip_address }
output "lightsail_private_key"  { value = aws_lightsail_key_pair.prism.private_key, sensitive = true }
output "s3_reader_access_key_id"{ value = aws_iam_access_key.s3_reader.id }
output "s3_reader_secret"       { value = aws_iam_access_key.s3_reader.secret, sensitive = true }
```

- [ ] **Step 7: Init, validate, apply (locally, admin creds)**

Run:
```bash
cd infra/app
terraform init
terraform validate && terraform apply -auto-approve
```
Expected: validate `Success`; apply creates the instance, static IP, ports, LB, key pair, s3-reader user.

- [ ] **Step 8: Verify the LB sees a healthy instance**

Run (after ~2–3 min for first boot + docker install; the app is not deployed yet, so health is expected `unhealthy` until Task 6 — confirm the LB/instance exist and the instance is running):
```bash
terraform output lb_dns_name
aws lightsail get-instance-state --region us-east-1 --instance-name prism-backend --query 'state.name' --output text
```
Expected: LB DNS name printed; instance state `running`. (LB health becomes `healthy` after Task 6 deploys the app.)

- [ ] **Step 9: Commit**

```bash
git add infra/app/versions.tf infra/app/variables.tf infra/app/compute.tf infra/app/iam.tf infra/app/user_data.sh infra/app/outputs.tf
git commit -m "feat(deploy): infra/app backend (Lightsail instance + LB + s3-reader)"
```

---

### Task 4: `infra/app` frontend — private S3 site bucket + single CloudFront

**Files:**
- Create: `infra/app/frontend.tf`
- Modify: `infra/app/outputs.tf` (add `cloudfront_domain`, `site_bucket`)

**Interfaces:**
- Consumes: `aws_lightsail_lb.prism.dns_name` (Task 3).
- Produces: `cloudfront_domain` (the single app URL) and `site_bucket` (Task 6 frontend sync).

- [ ] **Step 1: Write `infra/app/frontend.tf`**

```hcl
resource "aws_s3_bucket" "site" {
  bucket = "prism-site-${var.account_id}"
}
resource "aws_s3_bucket_public_access_block" "site" {
  bucket                  = aws_s3_bucket.site.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_cloudfront_origin_access_control" "site" {
  name                              = "prism-site-oac"
  origin_access_control_origin_type = "s3"
  signing_behavior                  = "always"
  signing_protocol                  = "sigv4"
}

locals {
  s3_origin_id = "s3-site"
  lb_origin_id = "lightsail-lb"
  # AWS-managed cache/origin-request policy IDs
  cache_disabled       = "4135ea2d-6df8-44a3-9df3-4b5a84be39ad" # CachingDisabled
  cache_optimized      = "658327ea-f89d-4fab-a63d-7e88639e58f6" # CachingOptimized
  origin_req_allviewer = "216adef6-5c7f-47e4-b989-5492eb8d9882" # AllViewer
}

resource "aws_cloudfront_distribution" "app" {
  enabled             = true
  default_root_object = "index.html"

  origin {
    origin_id                = local.s3_origin_id
    domain_name              = aws_s3_bucket.site.bucket_regional_domain_name
    origin_access_control_id = aws_cloudfront_origin_access_control.site.id
  }
  origin {
    origin_id   = local.lb_origin_id
    domain_name = aws_lightsail_lb.prism.dns_name
    custom_origin_config {
      http_port              = 80
      https_port             = 443
      origin_protocol_policy = "http-only"
      origin_ssl_protocols   = ["TLSv1.2"]
    }
  }

  default_cache_behavior {
    target_origin_id       = local.s3_origin_id
    viewer_protocol_policy = "redirect-to-https"
    allowed_methods        = ["GET", "HEAD", "OPTIONS"]
    cached_methods         = ["GET", "HEAD"]
    cache_policy_id        = local.cache_optimized
  }

  ordered_cache_behavior {
    path_pattern             = "/api/*"
    target_origin_id         = local.lb_origin_id
    viewer_protocol_policy   = "redirect-to-https"
    allowed_methods          = ["GET", "HEAD", "OPTIONS", "PUT", "POST", "PATCH", "DELETE"]
    cached_methods           = ["GET", "HEAD"]
    cache_policy_id          = local.cache_disabled
    origin_request_policy_id = local.origin_req_allviewer
  }

  ordered_cache_behavior {
    path_pattern           = "/assets/*"
    target_origin_id       = local.lb_origin_id
    viewer_protocol_policy  = "redirect-to-https"
    allowed_methods        = ["GET", "HEAD", "OPTIONS"]
    cached_methods         = ["GET", "HEAD"]
    cache_policy_id        = local.cache_optimized
  }

  restrictions {
    geo_restriction { restriction_type = "none" }
  }
  viewer_certificate {
    cloudfront_default_certificate = true
  }
}

# Allow only this distribution to read the private site bucket (OAC).
resource "aws_s3_bucket_policy" "site" {
  bucket = aws_s3_bucket.site.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "cloudfront.amazonaws.com" }
      Action    = "s3:GetObject"
      Resource  = "${aws_s3_bucket.site.arn}/*"
      Condition = { StringEquals = { "AWS:SourceArn" = aws_cloudfront_distribution.app.arn } }
    }]
  })
}
```

- [ ] **Step 2: Add outputs**

Append to `infra/app/outputs.tf`:
```hcl
output "cloudfront_domain" { value = aws_cloudfront_distribution.app.domain_name }
output "site_bucket"       { value = aws_s3_bucket.site.bucket }
```

- [ ] **Step 3: Apply and verify the same-origin path resolves**

Run:
```bash
cd infra/app
terraform apply -auto-approve
CF=$(terraform output -raw cloudfront_domain)
echo "https://$CF"
# Put a placeholder index so the default behavior returns something
echo '<h1>PRISM</h1>' > /tmp/index.html
aws s3 cp /tmp/index.html "s3://$(terraform output -raw site_bucket)/index.html"
sleep 60   # CloudFront propagation
curl -sS -o /dev/null -w '%{http_code}\n' "https://$CF/"
curl -sS -o /dev/null -w '%{http_code}\n' "https://$CF/api/health"
```
Expected: `/` → `200` (serves index.html). `/api/health` → `502`/`504` for now (backend app not deployed until Task 6) but **NOT** `403 from S3` — proving `/api/*` routes to the LB origin, not S3. (After Task 6 it returns `200`.)

- [ ] **Step 4: Commit**

```bash
git add infra/app/frontend.tf infra/app/outputs.tf
git commit -m "feat(deploy): single CloudFront (S3 frontend + /api,/assets -> Lightsail LB)"
```

---

### Task 5: Seed + full-render end-to-end proof

Proves full PRISM (upload → process → render) works on the instance. Run on the instance (has awscli + the app). Uses a **short clip** (per project convention: never multipart-test the 4 GB original).

**Files:**
- Create: `scripts/deploy/seed_and_render.sh`

**Interfaces:**
- Consumes: `s3_reader_access_key_id`/`_secret` (Task 3) present on the instance; a running app (Task 6, or a manual `docker compose up` for a local dry run).

- [ ] **Step 1: Write `scripts/deploy/seed_and_render.sh`**

```bash
#!/bin/bash
# Full-PRISM e2e proof. Env: AWS_ACCESS_KEY_ID/SECRET = prism-s3-reader; API on localhost:8000.
set -euo pipefail
BUCKET=hackathon-519286399668-us-east-1-an
ID=${1:-3654414}
API=http://localhost:8000

aws s3 cp "s3://$BUCKET/${ID}_video.mp4" /tmp/src.mp4
aws s3 cp "s3://$BUCKET/${ID}_log.csv"   /tmp/src.csv
ffmpeg -y -v error -i /tmp/src.mp4 -t 480 -c copy /tmp/sample.mp4   # first 8 min

SID=$(curl -sS -X POST "$API/api/sessions" \
  -F "video=@/tmp/sample.mp4" -F "log=@/tmp/src.csv" \
  -F "streamerId=$ID" -F "streamerName=streamer-$ID" -F "title=e2e-$ID" \
  | python3 -c 'import sys,json;print(json.load(sys.stdin)["sessionId"])')
echo "sessionId=$SID"

JID=$(curl -sS -X POST "$API/api/sessions/$SID/process" | python3 -c 'import sys,json;print(json.load(sys.stdin)["jobId"])')
until [ "$(curl -sS "$API/api/jobs/$JID" | python3 -c 'import sys,json;print(json.load(sys.stdin)["status"])')" = "done" ]; do
  echo "process: waiting…"; sleep 5
done

CLIP=$(curl -sS "$API/api/sessions/$SID/clips" | python3 -c 'import sys,json;d=json.load(sys.stdin);print(d[0]["id"])')
echo "clipId=$CLIP"

RJID=$(curl -sS -X POST "$API/api/clips/$CLIP/render" | python3 -c 'import sys,json;print(json.load(sys.stdin)["jobId"])')
until [ "$(curl -sS "$API/api/jobs/$RJID" | python3 -c 'import sys,json;print(json.load(sys.stdin)["status"])')" = "done" ]; do
  echo "render: waiting…"; sleep 5
done

curl -sS -o /tmp/out.mp4 "$API/api/clips/$CLIP/video"
echo "rendered bytes: $(stat -c%s /tmp/out.mp4)"
```

> **Note on job status field:** the poller reads `status` from `GET /api/jobs/{id}`. Step 2 confirms the exact field/values against `backend/store/repo.py` / `backend/api/routes/jobs.py` and adjusts if they differ (e.g. `state`, or a terminal value other than `done`).

- [ ] **Step 2: Confirm the job status contract**

Run:
```bash
grep -rnE 'status|state|done|failed|succeeded' backend/api/routes/jobs.py backend/store/repo.py | head
```
Expected: identify the JSON field and terminal value; fix `seed_and_render.sh` if they differ from `status`/`done`.

- [ ] **Step 3: Commit the script (execution happens in Task 6 against the live instance)**

```bash
git add scripts/deploy/seed_and_render.sh
git commit -m "feat(deploy): full-PRISM e2e seed+render proof script"
```

---

### Task 6: GitHub Actions deploy pipeline (OIDC → apply → ship)

**Files:**
- Create: `.github/workflows/deploy.yml`

**Interfaces:**
- Consumes: `GitHubActionsDeployRole` ARN (Task 2), TF in `infra/app` (Tasks 3–4), the container (Task 1), the seed script (Task 5).
- Repo settings required first: **Secrets** `OPENAI_API_KEY` (LiteLLM virtual key); **Variables** `DEPLOY_ROLE_ARN` = Task 2's `deploy_role_arn`.

- [ ] **Step 1: Set repo secret/variable**

Run:
```bash
gh secret set OPENAI_API_KEY --repo ailabcmoney/PRISM      # paste the LiteLLM virtual key
gh variable set DEPLOY_ROLE_ARN --repo ailabcmoney/PRISM --body 'arn:aws:iam::519286399668:role/GitHubActionsDeployRole'
```
Expected: both set (verify with `gh secret list` / `gh variable list`).

- [ ] **Step 2: Write `.github/workflows/deploy.yml`**

```yaml
name: deploy
on:
  workflow_dispatch:

permissions:
  id-token: write   # OIDC
  contents: read

jobs:
  deploy:
    runs-on: ubuntu-latest
    defaults: { run: { shell: bash } }
    steps:
      - uses: actions/checkout@v4

      - name: Configure AWS credentials (OIDC, keyless)
        uses: aws-actions/configure-aws-credentials@v4
        with:
          role-to-assume: ${{ vars.DEPLOY_ROLE_ARN }}
          aws-region: us-east-1

      - uses: hashicorp/setup-terraform@v3
        with: { terraform_version: "1.10.5" }

      - name: Terraform apply (infra/app)
        working-directory: infra/app
        run: |
          terraform init
          terraform apply -auto-approve

      - name: Capture outputs
        id: tf
        working-directory: infra/app
        run: |
          echo "ip=$(terraform output -raw instance_ip)"            >> "$GITHUB_OUTPUT"
          echo "site=$(terraform output -raw site_bucket)"          >> "$GITHUB_OUTPUT"
          echo "cf=$(terraform output -raw cloudfront_domain)"      >> "$GITHUB_OUTPUT"
          echo "cfid=$(terraform output -json | python3 -c 'import sys,json;print("")')" >> "$GITHUB_OUTPUT"
          terraform output -raw lightsail_private_key > /tmp/ssh_key
          echo "AKID=$(terraform output -raw s3_reader_access_key_id)" >> "$GITHUB_ENV"
          terraform output -raw s3_reader_secret > /tmp/s3secret
          chmod 600 /tmp/ssh_key

      - name: Ship backend code to the instance
        env:
          IP: ${{ steps.tf.outputs.ip }}
        run: |
          SSH="ssh -o StrictHostKeyChecking=no -i /tmp/ssh_key ubuntu@$IP"
          # wait for first-boot host prep (docker/awscli install)
          for i in $(seq 1 30); do $SSH 'command -v docker && command -v aws' && break || sleep 10; done
          # write .env (LLM + S3 reader + data dir)
          cat > /tmp/prism.env <<EOF
          PRISM_DATA_DIR=/data
          OPENAI_BASE_URL=https://xlab-test.cmoney.tw/litellm/v1
          OPENAI_API_KEY=${{ secrets.OPENAI_API_KEY }}
          OPENAI_MODEL=gpt-5.4
          AWS_ACCESS_KEY_ID=${AKID}
          AWS_SECRET_ACCESS_KEY=$(cat /tmp/s3secret)
          AWS_DEFAULT_REGION=us-east-1
          EOF
          rsync -az --delete -e "ssh -o StrictHostKeyChecking=no -i /tmp/ssh_key" \
            --exclude '.git' --exclude 'node_modules' --exclude '.venv' --exclude 'web/node_modules' \
            ./ ubuntu@$IP:/opt/prism-src/
          scp -o StrictHostKeyChecking=no -i /tmp/ssh_key /tmp/prism.env ubuntu@$IP:/opt/prism-src/.env
          $SSH 'cd /opt/prism-src && docker compose up -d --build'
          # health check via the LB origin path through CloudFront
          for i in $(seq 1 30); do
            code=$(curl -sS -o /dev/null -w '%{http_code}' "https://${{ steps.tf.outputs.cf }}/api/health") || true
            [ "$code" = "200" ] && { echo "API healthy"; break; } || sleep 10
          done

      - name: Build & deploy frontend
        working-directory: web
        run: |
          npm ci
          npm run build
          aws s3 sync dist "s3://${{ steps.tf.outputs.site }}/" --delete
          DIST_ID=$(aws cloudfront list-distributions \
            --query "DistributionList.Items[?DomainName=='${{ steps.tf.outputs.cf }}'].Id | [0]" --output text)
          aws cloudfront create-invalidation --distribution-id "$DIST_ID" --paths '/*'

      - name: Print URL
        run: echo "App: https://${{ steps.tf.outputs.cf }}"
```

- [ ] **Step 3: Commit and run the pipeline**

```bash
git add .github/workflows/deploy.yml
git commit -m "feat(deploy): GitHub Actions OIDC pipeline (apply + ship backend + frontend)"
git push
gh workflow run deploy.yml --repo ailabcmoney/PRISM
gh run watch --repo ailabcmoney/PRISM
```
Expected: run goes green; final step prints the CloudFront URL.

- [ ] **Step 4: Verify end-to-end (acceptance)**

Run:
```bash
CF=<cloudfront domain from the run>
curl -sS "https://$CF/api/health"                 # {"status":"ok"}
curl -sS -o /dev/null -w '%{http_code}\n' "https://$CF/"   # 200 (Vite app)
# Full render proof on the instance:
ssh -o StrictHostKeyChecking=no -i /tmp/ssh_key ubuntu@<instance_ip> \
  'cd /opt/prism-src && bash scripts/deploy/seed_and_render.sh 3654414'
```
Expected: health `{"status":"ok"}`; `/` returns the frontend; the seed script prints a non-zero `rendered bytes` → **full PRISM incl render confirmed on Lightsail**.

- [ ] **Step 5: Confirm redeploy-on-push works**

Make a trivial backend change, commit, push, re-run the workflow; confirm the instance picks up the change (rsync + `docker compose up -d --build`) and the site/API still return 200.

---

## Self-Review

**Spec coverage:**
- Goal (full PRISM e2e, sandbox, TF+GHA) → Tasks 0–6. ✅
- Same-origin frontend↔backend, HTTPS, no custom domain → Task 4 (one CloudFront, `/api`+`/assets`→LB, default cert). ✅
- Lightsail VM + docker-compose (API + in-process render worker) → Tasks 1, 3. ✅
- OIDC keyless CI ("service account") → Tasks 2, 6. ✅
- Terraform + S3 state + S3-native lockfile (no DynamoDB) → Tasks 2, 3. ✅
- VM reads S3 via read-only `prism-s3-reader` → Task 3 (iam.tf), used in Task 5/6. ✅
- M0 spike de-risking SCP/IAM runtime → Task 0. ✅
- Verification (health, frontend, full render, redeploy) → Task 6 Steps 4–5. ✅
- **Deviation from spec (noted):** spec mentioned an attached Lightsail disk for scratch; the plan uses the `large_3_0` instance's 160 GB SSD instead (YAGNI — ample for 4 GB videos + whisper model + renders; sandbox is ephemeral). Config lives on the `/data` docker volume on that SSD.

**Placeholder scan:** LLM key is the only value the operator supplies (Global Constraints + Task 6 secret) — not a placeholder but an explicit required input. Task 5 job-status field is confirmed against source in Step 2 rather than assumed. No TBD/TODO left.

**Type/name consistency:** API paths (`/api/sessions`, `/api/sessions/{id}/process`, `/api/jobs/{id}`, `/api/sessions/{id}/clips`, `/api/clips/{id}/render`, `/api/clips/{id}/video`, `/api/health`) and multipart fields (`video`,`streamerId`,`streamerName`,`title`,`log`) match `backend/api/routes/*.py`. Terraform outputs consumed in Task 6 (`instance_ip`, `site_bucket`, `cloudfront_domain`, `lightsail_private_key`, `s3_reader_access_key_id`, `s3_reader_secret`) all exist in Tasks 3–4.
