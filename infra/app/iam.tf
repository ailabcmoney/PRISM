resource "aws_iam_user" "s3_reader" {
  name = "prism-s3-reader"
}
resource "aws_iam_user_policy" "s3_reader" {
  name = "read-data-bucket"
  user = aws_iam_user.s3_reader.name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = ["s3:GetObject", "s3:ListBucket"]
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
