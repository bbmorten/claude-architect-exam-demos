# Placeholder Terraform — content not important for the demo.

terraform {
  backend "s3" {
    bucket         = "acme-tfstate-prod"
    key            = "prod/terraform.tfstate"
    region         = "us-east-1"
    dynamodb_table = "acme-tfstate-lock"
  }
}

resource "aws_db_instance" "orders" {
  identifier = "acme-prod-rds-orders"
  tags = {
    Owner       = "platform"
    Environment = "prod"
    CostCenter  = "rd-100"
  }
}
