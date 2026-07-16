locals {
  account_id   = "519286399668"
  state_bucket = "prism-tfstate-519286399668"
  github_repo  = "ailabcmoney/PRISM"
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
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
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
    sid     = "S3"
    actions = ["s3:*"]
    resources = [
      "arn:aws:s3:::${local.state_bucket}", "arn:aws:s3:::${local.state_bucket}/*",
      "arn:aws:s3:::prism-site-${local.account_id}", "arn:aws:s3:::prism-site-${local.account_id}/*",
      # durable app-data bucket (source video/log, transcripts, rendered clips)
      "arn:aws:s3:::prism-data-${local.account_id}", "arn:aws:s3:::prism-data-${local.account_id}/*",
    ]
  }
  statement {
    # 儀表板與告警（infra/app/observability.tf）。Put/Delete 鎖 prism- 前綴；
    # Describe/List 類 CloudWatch 不支援資源級限制，只能開 *。
    sid = "CloudWatchObservability"
    actions = [
      "cloudwatch:PutMetricAlarm", "cloudwatch:DeleteAlarms",
      "cloudwatch:PutDashboard", "cloudwatch:DeleteDashboards",
    ]
    resources = [
      "arn:aws:cloudwatch:us-east-1:${local.account_id}:alarm:prism-*",
      "arn:aws:cloudwatch::${local.account_id}:dashboard/prism-*",
    ]
  }
  statement {
    sid       = "CloudWatchRead"
    actions   = ["cloudwatch:DescribeAlarms", "cloudwatch:GetDashboard", "cloudwatch:ListDashboards", "cloudwatch:ListTagsForResource"]
    resources = ["*"]
  }
  statement {
    sid = "IamForReaderUser"
    actions = [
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
