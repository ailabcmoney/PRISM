output "lb_dns_name" {
  value = aws_lightsail_lb.prism.dns_name
}
output "instance_ip" {
  value = aws_lightsail_static_ip.prism.ip_address
}
output "lightsail_private_key" {
  value     = aws_lightsail_key_pair.prism.private_key
  sensitive = true
}
output "s3_reader_access_key_id" {
  value = aws_iam_access_key.s3_reader.id
}
output "s3_reader_secret" {
  value     = aws_iam_access_key.s3_reader.secret
  sensitive = true
}
output "cloudfront_domain" {
  value = aws_cloudfront_distribution.app.domain_name
}
output "site_bucket" {
  value = aws_s3_bucket.site.bucket
}
output "logs_writer_access_key_id" {
  value = aws_iam_access_key.logs_writer.id
}
output "logs_writer_secret" {
  value     = aws_iam_access_key.logs_writer.secret
  sensitive = true
}
output "db_endpoint" {
  value = aws_lightsail_database.prism.master_endpoint_address
}
output "db_master_username" {
  value = aws_lightsail_database.prism.master_username
}
output "db_password" {
  value     = random_password.db.result
  sensitive = true
}
output "app_data_bucket" {
  value = aws_s3_bucket.data.bucket
}
