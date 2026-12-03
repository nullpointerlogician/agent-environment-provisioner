terraform {
  required_version = ">= 1.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

# AWS provider adapter: provisions a real EC2 instance running Hermes Agent.
#
# Resources:
#   - VPC with public subnet and internet gateway
#   - Security group: SSH (22), Hermes API (${var.ingress_port}), metrics (9119)
#   - EC2 instance (t3.micro by default, configurable via var.instance_type)
#   - User-data: installs Docker + Docker Compose, deploys Hermes Agent compose
#
# Output contract (matches local adapter):
#   target_endpoint  = http://<public_ip>:${var.ingress_port}
#   data_dir         = ${var.data_dir}
#   hermes_image     = ${var.hermes_image}
#

variable "aws_region" {
  description = "AWS region for deployment"
  type        = string
  default     = "us-east-1"
}

resource "aws_vpc" "hermes" {
  cidr_block = "10.0.0.0/16"

  tags = {
    Name = "hermes-agent-vpc"
  }
}

resource "aws_subnet" "hermes" {
  vpc_id     = aws_vpc.hermes.id
  cidr_block = "10.0.1.0/24"

  tags = {
    Name = "hermes-agent-subnet"
  }
}

resource "aws_internet_gateway" "hermes" {
  vpc_id = aws_vpc.hermes.id

  tags = {
    Name = "hermes-agent-igw"
  }
}

resource "aws_route_table" "hermes" {
  vpc_id = aws_vpc.hermes.id

  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.hermes.id
  }

  tags = {
    Name = "hermes-agent-rt"
  }
}

resource "aws_route_table_association" "hermes" {
  subnet_id      = aws_subnet.hermes.id
  route_table_id = aws_route_table.hermes.id
}

resource "aws_security_group" "hermes" {
  name        = "hermes-agent-sg"
  description = "Hermes Agent security group"
  vpc_id      = aws_vpc.hermes.id

  ingress {
    description = "SSH"
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    description = "Hermes Agent API"
    from_port   = var.ingress_port
    to_port     = var.ingress_port
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    description = "Hermes Agent metrics"
    from_port   = 9119
    to_port     = 9119
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name = "hermes-agent-sg"
  }
}

resource "aws_instance" "hermes" {
  ami           = data.aws_ami.ubuntu.id
  instance_type = var.instance_type
  subnet_id     = aws_subnet.hermes.id
  vpc_security_group_ids = [aws_security_group.hermes.id]

  user_data = <<-EOF
              #cloud-config
              package_update: true
              packages:
                - docker.io
                - docker-compose-v2
                - curl
                - python3
                - python3-pip
                - ansible
              runcmd:
                - systemctl enable docker
                - systemctl start docker
                - usermod -aG docker ${data_dir_user:-ubuntu}
                - mkdir -p ${var.data_dir}
                - cd ${var.data_dir} && docker compose up -d
              EOF

  tags = {
    Name = "hermes-agent-instance"
  }
}

data "aws_ami" "ubuntu" {
  most_recent = true
  owners      = ["099720109477"] # Canonical

  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd/ubuntu-jammy-22.04-amd64-server-*"]
  }

  filter {
    name   = "virtualization-type"
    values = ["hvm"]
  }
}

output "target_endpoint" {
  value       = "http://${aws_instance.hermes.public_ip}:${var.ingress_port}"
  description = "Hermes Agent API endpoint"
}

output "data_dir" {
  value       = var.data_dir
  description = "Persistent workspace directory"
}

output "hermes_image" {
  value       = var.hermes_image
  description = "Hermes Agent Docker image"
}

output "instance_id" {
  value       = aws_instance.hermes.id
  description = "EC2 instance ID"
}

output "public_ip" {
  value       = aws_instance.hermes.public_ip
  description = "EC2 instance public IP"
}