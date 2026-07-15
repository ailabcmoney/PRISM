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
    aws    = { source = "hashicorp/aws", version = "~> 5.70" }
    random = { source = "hashicorp/random", version = "~> 3.6" }
  }
}
provider "aws" {
  region = "us-east-1"
}
