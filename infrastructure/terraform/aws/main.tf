# AWS Infrastructure for RAG Agent v2
# Production-ready deployment with auto-scaling, monitoring, and security

terraform {
  required_version = ">= 1.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
  
  backend "s3" {
    # Configure this with your actual bucket details
    # bucket = "your-terraform-state-bucket"
    # key    = "rag-agent-v2/terraform.tfstate"
    # region = "us-west-2"
  }
}

provider "aws" {
  region = var.aws_region
}

# Data sources
data "aws_availability_zones" "available" {
  state = "available"
}

data "aws_caller_identity" "current" {}

# VPC Module
module "vpc" {
  source = "../modules/vpc"
  
  project_name        = var.project_name
  environment         = var.environment
  vpc_cidr           = var.vpc_cidr
  availability_zones = data.aws_availability_zones.available.names
  
  tags = local.common_tags
}

# Security Module
module "security" {
  source = "../modules/security"
  
  project_name = var.project_name
  environment  = var.environment
  vpc_id       = module.vpc.vpc_id
  vpc_cidr     = var.vpc_cidr
  
  tags = local.common_tags
}

# Database Module (RDS PostgreSQL + ElastiCache Redis)
module "database" {
  source = "../modules/database"
  
  project_name         = var.project_name
  environment          = var.environment
  vpc_id              = module.vpc.vpc_id
  private_subnet_ids  = module.vpc.private_subnet_ids
  security_group_ids  = [module.security.database_security_group_id]
  
  # Database configuration
  db_instance_class     = var.db_instance_class
  db_allocated_storage  = var.db_allocated_storage
  db_max_allocated_storage = var.db_max_allocated_storage
  db_backup_retention   = var.db_backup_retention
  db_backup_window      = var.db_backup_window
  db_maintenance_window = var.db_maintenance_window
  
  # Redis configuration
  redis_node_type       = var.redis_node_type
  redis_num_cache_nodes = var.redis_num_cache_nodes
  redis_parameter_group = var.redis_parameter_group
  
  tags = local.common_tags
}

# EKS Cluster Module
module "eks" {
  source = "../modules/eks"
  
  project_name       = var.project_name
  environment        = var.environment
  vpc_id            = module.vpc.vpc_id
  private_subnet_ids = module.vpc.private_subnet_ids
  public_subnet_ids  = module.vpc.public_subnet_ids
  
  # EKS Configuration
  cluster_version    = var.eks_cluster_version
  node_group_config  = var.eks_node_group_config
  
  tags = local.common_tags
}

# Application Load Balancer
module "load_balancer" {
  source = "../modules/load_balancer"
  
  project_name       = var.project_name
  environment        = var.environment
  vpc_id            = module.vpc.vpc_id
  public_subnet_ids  = module.vpc.public_subnet_ids
  security_group_ids = [module.security.alb_security_group_id]
  certificate_arn    = var.ssl_certificate_arn
  
  tags = local.common_tags
}

# Container Registry (ECR)
module "ecr" {
  source = "../modules/ecr"
  
  project_name = var.project_name
  environment  = var.environment
  repositories = ["rag-agent-backend", "rag-agent-frontend"]
  
  tags = local.common_tags
}

# Monitoring and Logging
module "monitoring" {
  source = "../modules/monitoring"
  
  project_name    = var.project_name
  environment     = var.environment
  eks_cluster_name = module.eks.cluster_name
  
  tags = local.common_tags
}

# Secrets Management
module "secrets" {
  source = "../modules/secrets"
  
  project_name = var.project_name
  environment  = var.environment
  
  # Database secrets
  db_endpoint = module.database.db_endpoint
  db_port     = module.database.db_port
  redis_endpoint = module.database.redis_endpoint
  
  tags = local.common_tags
}

# Local variables
locals {
  common_tags = {
    Project     = var.project_name
    Environment = var.environment
    ManagedBy   = "terraform"
    Owner       = "platform-team"
  }
}