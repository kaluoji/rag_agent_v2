# RAG Agent v2 - Production Infrastructure Guide

This document provides comprehensive guidance for deploying and managing the production infrastructure for RAG Agent v2.

## Architecture Overview

The production infrastructure consists of:

- **AWS Cloud Infrastructure** (Terraform)
- **Kubernetes Cluster** (Amazon EKS)
- **Container Registry** (Amazon ECR)
- **Database** (Amazon RDS PostgreSQL)
- **Cache** (Amazon ElastiCache Redis)
- **Load Balancer** (AWS Application Load Balancer)
- **Ingress Controller** (Nginx Ingress)
- **Monitoring** (Prometheus + Grafana)
- **Logging** (Fluent Bit)

## Prerequisites

### Required Tools

```bash
# AWS CLI
curl "https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip" -o "awscliv2.zip"
unzip awscliv2.zip && sudo ./aws/install

# Terraform
wget https://releases.hashicorp.com/terraform/1.6.0/terraform_1.6.0_linux_amd64.zip
unzip terraform_1.6.0_linux_amd64.zip && sudo mv terraform /usr/local/bin/

# kubectl
curl -LO "https://dl.k8s.io/release/v1.28.0/bin/linux/amd64/kubectl"
chmod +x kubectl && sudo mv kubectl /usr/local/bin/

# Helm
curl https://get.helm.sh/helm-v3.13.0-linux-amd64.tar.gz -o helm.tar.gz
tar -zxvf helm.tar.gz && sudo mv linux-amd64/helm /usr/local/bin/

# Docker
curl -fsSL https://get.docker.com -o get-docker.sh && sh get-docker.sh
```

### AWS Configuration

1. **Create AWS Account** and configure credentials
2. **Create S3 bucket** for Terraform state
3. **Create IAM roles** for GitHub Actions
4. **Configure Route53 hosted zone** (optional)

```bash
# Configure AWS CLI
aws configure

# Create Terraform state bucket
aws s3 mb s3://your-terraform-state-bucket-name

# Enable versioning
aws s3api put-bucket-versioning \
  --bucket your-terraform-state-bucket-name \
  --versioning-configuration Status=Enabled
```

## Quick Deployment

### 1. Configure Environment Variables

```bash
export TERRAFORM_STATE_BUCKET="your-terraform-state-bucket"
export AWS_REGION="us-west-2"
export ENVIRONMENT="staging"  # or "prod"
export OPENAI_API_KEY="your-openai-api-key"
export SUPABASE_URL="https://your-project.supabase.co"
export SUPABASE_ANON_KEY="your-supabase-anon-key"
export SUPABASE_SERVICE_ROLE_KEY="your-supabase-service-key"
```

### 2. Create Terraform Variables File

```bash
# Copy example file
cp infrastructure/terraform/aws/terraform.tfvars.example infrastructure/terraform/aws/environments/staging.tfvars

# Edit with your values
vi infrastructure/terraform/aws/environments/staging.tfvars
```

### 3. Run Complete Deployment

```bash
# Make script executable
chmod +x infrastructure/scripts/deploy-infrastructure.sh

# Deploy everything
./infrastructure/scripts/deploy-infrastructure.sh staging
```

## Manual Step-by-Step Deployment

### 1. Deploy AWS Infrastructure

```bash
cd infrastructure/terraform/aws

# Initialize Terraform
terraform init \
  -backend-config="bucket=$TERRAFORM_STATE_BUCKET" \
  -backend-config="key=$ENVIRONMENT/terraform.tfstate" \
  -backend-config="region=$AWS_REGION"

# Plan deployment
terraform plan -var-file="environments/$ENVIRONMENT.tfvars" -out=tfplan

# Apply infrastructure
terraform apply tfplan

# Save outputs
terraform output -json > ../../../terraform-outputs.json
```

### 2. Configure kubectl

```bash
# Update kubeconfig
aws eks update-kubeconfig --region $AWS_REGION --name $(terraform output -raw eks_cluster_name)

# Verify connection
kubectl cluster-info
```

### 3. Install Nginx Ingress Controller

```bash
./infrastructure/nginx/install-nginx-ingress.sh
```

### 4. Build and Push Container Images

```bash
# Login to ECR
aws ecr get-login-password --region $AWS_REGION | \
  docker login --username AWS --password-stdin $(terraform output -raw ecr_repositories | jq -r '.["rag-agent-backend"]' | cut -d'/' -f1)

# Build backend
docker build -t $(terraform output -raw ecr_repositories | jq -r '.["rag-agent-backend"]'):latest backend/
docker push $(terraform output -raw ecr_repositories | jq -r '.["rag-agent-backend"]'):latest

# Build frontend
docker build -t $(terraform output -raw ecr_repositories | jq -r '.["rag-agent-frontend"]'):latest frontend/
docker push $(terraform output -raw ecr_repositories | jq -r '.["rag-agent-frontend"]'):latest
```

### 5. Deploy Kubernetes Manifests

```bash
# Create namespace and secrets
kubectl apply -f infrastructure/k8s/namespace.yaml
kubectl apply -f infrastructure/k8s/secrets.yaml  # Update with actual secrets first

# Deploy application
kubectl apply -f infrastructure/k8s/configmap.yaml
kubectl apply -f infrastructure/k8s/rbac.yaml
kubectl apply -f infrastructure/k8s/persistent-volumes.yaml
kubectl apply -f infrastructure/k8s/backend-deployment.yaml
kubectl apply -f infrastructure/k8s/frontend-deployment.yaml
kubectl apply -f infrastructure/k8s/nginx-deployment.yaml
kubectl apply -f infrastructure/k8s/services.yaml
kubectl apply -f infrastructure/k8s/ingress.yaml
kubectl apply -f infrastructure/k8s/autoscaling.yaml
kubectl apply -f infrastructure/k8s/network-policies.yaml
kubectl apply -f infrastructure/k8s/monitoring.yaml

# Wait for deployments
kubectl wait --for=condition=available --timeout=600s deployment/rag-agent-backend -n rag-agent-v2
```

### 6. Run Database Migrations

```bash
# Install migration dependencies
pip install -r backend/requirements-migrations.txt

# Run migrations
cd backend
python scripts/db_migrate.py upgrade
```

## Configuration Management

### Secrets Management

Update `infrastructure/k8s/secrets.yaml` with your actual secrets:

```yaml
apiVersion: v1
kind: Secret
metadata:
  name: rag-agent-database
  namespace: rag-agent-v2
type: Opaque
data:
  DATABASE_URL: <base64-encoded-database-url>
  # ... other secrets
```

Create secrets using kubectl:

```bash
kubectl create secret generic rag-agent-api \
  --from-literal=SECRET_KEY="your-secret-key" \
  --from-literal=OPENAI_API_KEY="your-openai-key" \
  -n rag-agent-v2
```

### Environment-Specific Configuration

Create separate Terraform variable files for each environment:

- `infrastructure/terraform/aws/environments/staging.tfvars`
- `infrastructure/terraform/aws/environments/prod.tfvars`

Example configuration differences:

**Staging:**
```hcl
eks_node_group_config = {
  instance_types = ["t3.medium"]
  scaling_config = {
    desired_size = 2
    max_size     = 5
    min_size     = 1
  }
}
```

**Production:**
```hcl
eks_node_group_config = {
  instance_types = ["t3.large"]
  scaling_config = {
    desired_size = 3
    max_size     = 20
    min_size     = 3
  }
}
```

## Monitoring and Observability

### Prometheus and Grafana

```bash
# Install monitoring stack
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm upgrade --install prometheus prometheus-community/kube-prometheus-stack \
  --namespace monitoring --create-namespace \
  --set grafana.adminPassword="your-password"

# Access Grafana
kubectl port-forward service/prometheus-grafana 3000:80 -n monitoring
```

### Custom Metrics

The application exposes metrics at `/metrics` endpoint:

- `http_requests_total` - Total HTTP requests
- `http_request_duration_seconds` - Request duration
- `rag_queries_total` - Total RAG queries
- `document_processing_queue_size` - Processing queue size

### Alerting Rules

Configured alerts include:

- **BackendDown** - Service unavailable
- **HighResponseTime** - 95th percentile > 2s
- **HighErrorRate** - Error rate > 10%
- **HighMemoryUsage** - Memory > 90%
- **DocumentProcessingBacklog** - Queue > 100 items

## Database Management

### Migrations

```bash
# Create new migration
python scripts/db_migrate.py create "description of changes"

# Upgrade to latest
python scripts/db_migrate.py upgrade

# Downgrade to specific revision
python scripts/db_migrate.py downgrade revision_id

# Check current status
python scripts/db_migrate.py status
```

### Backup and Restore

```bash
# Manual backup
kubectl create job --from=cronjob/volume-backup-cronjob manual-backup-$(date +%s) -n rag-agent-v2

# List available snapshots
kubectl get volumesnapshots -n rag-agent-v2

# Restore from snapshot
kubectl apply -f - <<EOF
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: restored-data
  namespace: rag-agent-v2
spec:
  storageClassName: gp3
  dataSource:
    name: snapshot-name
    kind: VolumeSnapshot
    apiGroup: snapshot.storage.k8s.io
  accessModes:
    - ReadWriteOnce
  resources:
    requests:
      storage: 50Gi
EOF
```

## Scaling and Performance

### Horizontal Pod Autoscaling

Configured HPA rules:

- **Backend**: 2-20 pods based on CPU (70%) and memory (80%)
- **Frontend**: 2-10 pods based on CPU (60%) and memory (70%)
- **Nginx**: 2-8 pods based on CPU (50%) and memory (60%)

### Vertical Pod Autoscaling

VPA automatically adjusts resource requests/limits:

```bash
# Check VPA recommendations
kubectl get vpa -n rag-agent-v2
kubectl describe vpa rag-agent-backend-vpa -n rag-agent-v2
```

### Cluster Autoscaling

EKS cluster automatically scales nodes based on pod requirements:

- **Min nodes**: 1 per AZ
- **Max nodes**: Configurable per environment
- **Node types**: Configurable (t3.medium for staging, t3.large+ for prod)

## Security

### Network Policies

Implemented microsegmentation:

- **Default deny all** ingress traffic
- **Backend** accepts traffic only from Nginx and Ingress Controller
- **Frontend** accepts traffic only from Nginx and Ingress Controller
- **Nginx** accepts traffic from Ingress Controller and internet
- **Monitoring** scrapes metrics from application pods

### RBAC

Configured service accounts with minimal required permissions:

- **Backend**: Read ConfigMaps, Secrets; Create Events
- **Frontend**: No cluster permissions
- **Nginx**: No cluster permissions
- **Backup**: Create/Delete VolumeSnapshots

### Pod Security

- **Security Context**: Non-root users, read-only root filesystem
- **Security Policies**: Drop all capabilities, no privilege escalation
- **Resource Limits**: Memory and CPU limits enforced

## Troubleshooting

### Common Issues

1. **Pod CrashLoopBackOff**
   ```bash
   kubectl logs deployment/rag-agent-backend -n rag-agent-v2 --previous
   kubectl describe pod <pod-name> -n rag-agent-v2
   ```

2. **Database Connection Issues**
   ```bash
   kubectl exec -it deployment/rag-agent-backend -n rag-agent-v2 -- \
     python -c "import asyncpg; print('Connection test')"
   ```

3. **Ingress Not Working**
   ```bash
   kubectl get ingress -n rag-agent-v2
   kubectl describe ingress rag-agent-ingress -n rag-agent-v2
   kubectl logs -n ingress-nginx deployment/ingress-nginx-controller
   ```

4. **Storage Issues**
   ```bash
   kubectl get pvc -n rag-agent-v2
   kubectl describe pvc rag-agent-uploads -n rag-agent-v2
   ```

### Debug Commands

```bash
# Check all resources
kubectl get all -n rag-agent-v2

# Check events
kubectl get events -n rag-agent-v2 --sort-by='.lastTimestamp'

# Check logs
kubectl logs -f deployment/rag-agent-backend -n rag-agent-v2

# Port forward for testing
kubectl port-forward service/rag-agent-backend 8080:8000 -n rag-agent-v2

# Execute into pod
kubectl exec -it deployment/rag-agent-backend -n rag-agent-v2 -- /bin/bash
```

## Disaster Recovery

### Backup Strategy

1. **Database**: Automated RDS backups with point-in-time recovery
2. **Persistent Volumes**: Daily snapshots using VolumeSnapshot
3. **Configuration**: Git-based infrastructure as code
4. **Secrets**: Stored in AWS Secrets Manager (optional enhancement)

### Recovery Procedures

1. **Complete Infrastructure Loss**
   ```bash
   # Redeploy infrastructure
   ./infrastructure/scripts/deploy-infrastructure.sh prod
   
   # Restore database from RDS backup
   aws rds restore-db-instance-from-db-snapshot \
     --db-instance-identifier rag-agent-restored \
     --db-snapshot-identifier <snapshot-id>
   ```

2. **Partial Service Failure**
   ```bash
   # Restart deployments
   kubectl rollout restart deployment/rag-agent-backend -n rag-agent-v2
   
   # Scale up if needed
   kubectl scale deployment/rag-agent-backend --replicas=5 -n rag-agent-v2
   ```

## Maintenance

### Regular Tasks

1. **Update Dependencies** (Monthly)
   ```bash
   # Update base images in Dockerfiles
   # Update Helm charts
   helm repo update
   helm upgrade prometheus prometheus-community/kube-prometheus-stack -n monitoring
   ```

2. **Security Updates** (As needed)
   ```bash
   # Update Kubernetes version
   aws eks update-cluster-version --name <cluster-name> --version 1.29
   
   # Update node groups
   aws eks update-nodegroup-version --cluster-name <cluster-name> --nodegroup-name <nodegroup-name>
   ```

3. **Certificate Renewal** (Automatic with cert-manager)
   ```bash
   # Check certificate status
   kubectl get certificates -n rag-agent-v2
   
   # Force renewal if needed
   kubectl delete certificate rag-agent-tls -n rag-agent-v2
   ```

### Cost Optimization

1. **Use Spot Instances** for non-critical workloads
2. **Schedule Scaling** for predictable traffic patterns
3. **Monitor Resource Usage** and adjust requests/limits
4. **Use Reserved Instances** for stable workloads

## CI/CD Integration

The infrastructure supports automated deployments via GitHub Actions:

```yaml
# Trigger deployment
curl -X POST \
  -H "Authorization: token $GITHUB_TOKEN" \
  -H "Accept: application/vnd.github.v3+json" \
  https://api.github.com/repos/owner/repo/actions/workflows/infrastructure-deploy.yml/dispatches \
  -d '{"ref":"main","inputs":{"environment":"staging","terraform_action":"apply","deploy_k8s":true}}'
```

## Support and Documentation

- **Architecture Diagrams**: Available in `/docs/architecture/`
- **API Documentation**: Available at `/docs` endpoint
- **Monitoring Dashboards**: Grafana dashboards included
- **Runbooks**: Detailed procedures for common operations

For additional support, refer to:
- [Kubernetes Documentation](https://kubernetes.io/docs/)
- [AWS EKS User Guide](https://docs.aws.amazon.com/eks/)
- [Terraform AWS Provider](https://registry.terraform.io/providers/hashicorp/aws/)
- [Nginx Ingress Controller](https://kubernetes.github.io/ingress-nginx/)