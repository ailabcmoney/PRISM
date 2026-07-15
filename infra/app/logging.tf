# CloudWatch Logs shipping for the container (docker awslogs driver).
# Lightsail instances have no IAM instance profile, so the docker daemon needs
# a dedicated key with logs-write perms (injected as a systemd drop-in on the box).
resource "aws_iam_user" "logs_writer" {
  name = "prism-logs-writer"
}
resource "aws_iam_user_policy" "logs_writer" {
  name = "cloudwatch-logs-write"
  user = aws_iam_user.logs_writer.name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"]
      Resource = "arn:aws:logs:us-east-1:${var.account_id}:log-group:/prism/*"
    }]
  })
}
resource "aws_iam_access_key" "logs_writer" {
  user = aws_iam_user.logs_writer.name
}
