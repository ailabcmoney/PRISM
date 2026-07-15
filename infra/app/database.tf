# Lightsail Managed PostgreSQL. Private (publicly_accessible = false): reachable from the
# prism-backend instance over the same-region Lightsail VPC, and from developer laptops via
# an SSH tunnel through that instance. Its lifecycle is independent of the compute instance,
# so replacing the instance never touches this data.
resource "random_password" "db" {
  length  = 24
  special = false # keep the DSN URL-safe (no characters needing percent-encoding)
}

resource "aws_lightsail_database" "prism" {
  relational_database_name = "prism-db"
  availability_zone        = var.az
  blueprint_id             = "postgres_16"
  bundle_id                = "micro_2_0"
  master_database_name     = "prism"
  master_username          = "prism"
  master_password          = random_password.db.result
  publicly_accessible      = false
  skip_final_snapshot      = true
}
