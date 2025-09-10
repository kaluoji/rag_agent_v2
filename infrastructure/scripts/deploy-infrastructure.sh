#!/bin/bash
# Complete Infrastructure Deployment Script for RAG Agent v2
# This script deploys the entire infrastructure stack in the correct order

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

# Configuration
ENVIRONMENT=${1:-staging}
AWS_REGION=${AWS_REGION:-us-west-2}
TERRAFORM_DIR="infrastructure/terraform/aws"
K8S_DIR="infrastructure/k8s"
NGINX_DIR="infrastructure/nginx"

# Print functions
print_status() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

print_header() {
    echo -e "${BLUE}========================================${NC}"
    echo -e "${BLUE}$1${NC}"
    echo -e "${BLUE}========================================${NC}"
}

# Validation functions
check_prerequisites() {
    print_header "Checking Prerequisites"
    
    local missing_tools=()
    
    # Check required tools
    command -v aws >/dev/null 2>&1 || missing_tools+=("aws-cli")
    command -v terraform >/dev/null 2>&1 || missing_tools+=("terraform")
    command -v kubectl >/dev/null 2>&1 || missing_tools+=("kubectl")
    command -v helm >/dev/null 2>&1 || missing_tools+=("helm")
    command -v docker >/dev/null 2>&1 || missing_tools+=("docker")
    
    if [ ${#missing_tools[@]} -ne 0 ]; then
        print_error "Missing required tools: ${missing_tools[*]}"
        exit 1
    fi
    
    # Check AWS credentials
    if ! aws sts get-caller-identity >/dev/null 2>&1; then
        print_error "AWS credentials not configured"
        exit 1
    fi
    
    # Check Terraform variables
    if [ ! -f "$TERRAFORM_DIR/environments/$ENVIRONMENT.tfvars" ]; then
        print_error "Terraform variables file not found: $TERRAFORM_DIR/environments/$ENVIRONMENT.tfvars"
        exit 1
    fi
    
    print_status "All prerequisites met"
}

# Terraform deployment
deploy_terraform() {
    print_header "Deploying Terraform Infrastructure"
    
    cd "$TERRAFORM_DIR"
    
    # Initialize Terraform
    print_status "Initializing Terraform..."
    terraform init \
        -backend-config="bucket=${TERRAFORM_STATE_BUCKET}" \
        -backend-config="key=${ENVIRONMENT}/terraform.tfstate" \
        -backend-config="region=${AWS_REGION}"
    
    # Plan deployment
    print_status "Planning Terraform deployment..."
    terraform plan \
        -var-file="environments/${ENVIRONMENT}.tfvars" \
        -out=tfplan
    
    # Apply deployment
    print_status "Applying Terraform deployment..."
    terraform apply tfplan
    
    # Save outputs
    print_status "Saving Terraform outputs..."
    terraform output -json > ../../../terraform-outputs.json
    
    cd - >/dev/null
    print_status "Terraform deployment completed"
}

# Extract Terraform outputs
extract_terraform_outputs() {
    print_status "Extracting Terraform outputs..."
    
    if [ ! -f "terraform-outputs.json" ]; then
        print_error "Terraform outputs file not found"
        exit 1
    fi
    
    # Extract key values
    export EKS_CLUSTER_NAME=$(jq -r '.eks_cluster_name.value' terraform-outputs.json)
    export VPC_ID=$(jq -r '.vpc_id.value' terraform-outputs.json)
    export ECR_REGISTRY=$(jq -r '.ecr_repositories.value["rag-agent-backend"]' terraform-outputs.json | cut -d'/' -f1)
    export ALB_DNS_NAME=$(jq -r '.alb_dns_name.value' terraform-outputs.json)
    export DB_ENDPOINT=$(jq -r '.db_endpoint.value' terraform-outputs.json)
    export REDIS_ENDPOINT=$(jq -r '.redis_endpoint.value' terraform-outputs.json)
    
    print_status "EKS Cluster: $EKS_CLUSTER_NAME"
    print_status "ECR Registry: $ECR_REGISTRY"
    print_status "ALB DNS: $ALB_DNS_NAME"
}

# Configure kubectl
configure_kubectl() {
    print_header "Configuring kubectl"
    
    aws eks update-kubeconfig \
        --region "$AWS_REGION" \
        --name "$EKS_CLUSTER_NAME"
    
    # Test connection
    if kubectl cluster-info >/dev/null 2>&1; then
        print_status "kubectl configured successfully"
    else
        print_error "Failed to configure kubectl"
        exit 1
    fi
}

# Deploy Nginx Ingress Controller
deploy_nginx_ingress() {
    print_header "Deploying Nginx Ingress Controller"
    
    # Make script executable
    chmod +x "$NGINX_DIR/install-nginx-ingress.sh"
    
    # Run installation script
    "$NGINX_DIR/install-nginx-ingress.sh"
    
    print_status "Nginx Ingress Controller deployed"
}

# Build and push container images
build_and_push_images() {
    print_header "Building and Pushing Container Images"
    
    # Login to ECR
    aws ecr get-login-password --region "$AWS_REGION" | \
        docker login --username AWS --password-stdin "$ECR_REGISTRY"
    
    # Build and push backend
    print_status "Building backend image..."
    docker build -t "$ECR_REGISTRY/rag-agent-backend:latest" backend/
    docker push "$ECR_REGISTRY/rag-agent-backend:latest"
    
    # Tag with commit SHA if available
    if [ -n "$GITHUB_SHA" ]; then
        docker tag "$ECR_REGISTRY/rag-agent-backend:latest" "$ECR_REGISTRY/rag-agent-backend:$GITHUB_SHA"
        docker push "$ECR_REGISTRY/rag-agent-backend:$GITHUB_SHA"
        export BACKEND_IMAGE_TAG="$GITHUB_SHA"
    else
        export BACKEND_IMAGE_TAG="latest"
    fi
    
    # Build and push frontend
    print_status "Building frontend image..."
    docker build -t "$ECR_REGISTRY/rag-agent-frontend:latest" frontend/
    docker push "$ECR_REGISTRY/rag-agent-frontend:latest"
    
    if [ -n "$GITHUB_SHA" ]; then
        docker tag "$ECR_REGISTRY/rag-agent-frontend:latest" "$ECR_REGISTRY/rag-agent-frontend:$GITHUB_SHA"
        docker push "$ECR_REGISTRY/rag-agent-frontend:$GITHUB_SHA"
        export FRONTEND_IMAGE_TAG="$GITHUB_SHA"
    else
        export FRONTEND_IMAGE_TAG="latest"
    fi
    
    print_status "Container images built and pushed"
}

# Update Kubernetes manifests with actual values
update_manifests() {
    print_header "Updating Kubernetes Manifests"
    
    # Create temporary directory for processed manifests
    mkdir -p "temp-manifests"
    
    # Copy all manifests to temp directory
    cp -r "$K8S_DIR/"* "temp-manifests/"
    
    # Update image references
    find temp-manifests/ -name "*.yaml" -type f -exec sed -i \
        "s|your-registry/rag-agent-backend:latest|$ECR_REGISTRY/rag-agent-backend:$BACKEND_IMAGE_TAG|g" {} \;
    
    find temp-manifests/ -name "*.yaml" -type f -exec sed -i \
        "s|your-registry/rag-agent-frontend:latest|$ECR_REGISTRY/rag-agent-frontend:$FRONTEND_IMAGE_TAG|g" {} \;
    
    # Update environment-specific values
    if [ "$ENVIRONMENT" = "prod" ]; then
        # Production-specific updates
        sed -i 's|yourdomain.com|your-production-domain.com|g' temp-manifests/ingress.yaml
        sed -i 's|api.yourdomain.com|api.your-production-domain.com|g' temp-manifests/ingress.yaml
    else
        # Staging-specific updates
        sed -i 's|yourdomain.com|staging.your-domain.com|g' temp-manifests/ingress.yaml
        sed -i 's|api.yourdomain.com|api-staging.your-domain.com|g' temp-manifests/ingress.yaml
    fi
    
    print_status "Manifests updated with environment-specific values"
}

# Create secrets from environment variables
create_secrets() {
    print_header "Creating Kubernetes Secrets"
    
    # Create namespace
    kubectl create namespace rag-agent-v2 --dry-run=client -o yaml | kubectl apply -f -
    
    # Database secrets
    kubectl create secret generic rag-agent-database \
        --from-literal=DATABASE_URL="postgresql://user:password@$DB_ENDPOINT:5432/rag_agent_db" \
        --from-literal=POSTGRES_USER="user" \
        --from-literal=POSTGRES_PASSWORD="password" \
        --from-literal=POSTGRES_DB="rag_agent_db" \
        -n rag-agent-v2 \
        --dry-run=client -o yaml | kubectl apply -f -
    
    # Redis secrets
    kubectl create secret generic rag-agent-redis \
        --from-literal=REDIS_URL="redis://$REDIS_ENDPOINT:6379" \
        --from-literal=REDIS_PASSWORD="" \
        -n rag-agent-v2 \
        --dry-run=client -o yaml | kubectl apply -f -
    
    # API secrets (use environment variables or prompt)
    kubectl create secret generic rag-agent-api \
        --from-literal=SECRET_KEY="${SECRET_KEY:-$(openssl rand -hex 32)}" \
        --from-literal=OPENAI_API_KEY="${OPENAI_API_KEY:-your-openai-key}" \
        --from-literal=JWT_SECRET_KEY="${JWT_SECRET_KEY:-$(openssl rand -hex 32)}" \
        -n rag-agent-v2 \
        --dry-run=client -o yaml | kubectl apply -f -
    
    # Supabase secrets
    kubectl create secret generic rag-agent-supabase \
        --from-literal=SUPABASE_URL="${SUPABASE_URL:-https://your-project.supabase.co}" \
        --from-literal=SUPABASE_ANON_KEY="${SUPABASE_ANON_KEY:-your-anon-key}" \
        --from-literal=SUPABASE_SERVICE_ROLE_KEY="${SUPABASE_SERVICE_ROLE_KEY:-your-service-key}" \
        -n rag-agent-v2 \
        --dry-run=client -o yaml | kubectl apply -f -
    
    print_status "Secrets created"
}

# Deploy Kubernetes manifests
deploy_kubernetes() {
    print_header "Deploying Kubernetes Manifests"
    
    # Deploy in correct order
    local manifests=(
        "namespace.yaml"
        "rbac.yaml"
        "configmap.yaml"
        "persistent-volumes.yaml"
        "backend-deployment.yaml"
        "frontend-deployment.yaml"
        "nginx-deployment.yaml"
        "services.yaml"
        "ingress.yaml"
        "autoscaling.yaml"
        "network-policies.yaml"
        "monitoring.yaml"
    )
    
    for manifest in "${manifests[@]}"; do
        if [ -f "temp-manifests/$manifest" ]; then
            print_status "Applying $manifest..."
            kubectl apply -f "temp-manifests/$manifest"
        else
            print_warning "Manifest not found: $manifest"
        fi
    done
    
    print_status "Kubernetes manifests deployed"
}

# Wait for deployments
wait_for_deployments() {
    print_header "Waiting for Deployments"
    
    print_status "Waiting for backend deployment..."
    kubectl wait --for=condition=available --timeout=600s deployment/rag-agent-backend -n rag-agent-v2
    
    print_status "Waiting for frontend deployment..."
    kubectl wait --for=condition=available --timeout=300s deployment/rag-agent-frontend -n rag-agent-v2
    
    print_status "Waiting for nginx deployment..."
    kubectl wait --for=condition=available --timeout=300s deployment/rag-agent-nginx -n rag-agent-v2
    
    print_status "All deployments ready"
}

# Run database migrations
run_migrations() {
    print_header "Running Database Migrations"
    
    # Create migration job
    kubectl create job migrate-db-$(date +%s) \
        --from=deployment/rag-agent-backend \
        -n rag-agent-v2 \
        --dry-run=client -o yaml > migrate-job.yaml
    
    # Update job to run migrations
    sed -i 's|args:.*|args: ["python", "scripts/db_migrate.py", "upgrade"]|' migrate-job.yaml
    
    # Apply and wait for completion
    kubectl apply -f migrate-job.yaml
    kubectl wait --for=condition=complete job -l job-name=migrate-db -n rag-agent-v2 --timeout=300s
    
    print_status "Database migrations completed"
}

# Verify deployment
verify_deployment() {
    print_header "Verifying Deployment"
    
    # Check pod status
    print_status "Pod status:"
    kubectl get pods -n rag-agent-v2
    
    # Check service status
    print_status "Service status:"
    kubectl get services -n rag-agent-v2
    
    # Check ingress status
    print_status "Ingress status:"
    kubectl get ingress -n rag-agent-v2
    
    # Test health endpoint
    print_status "Testing health endpoint..."
    kubectl port-forward service/rag-agent-backend 8080:8000 -n rag-agent-v2 &
    PORT_FORWARD_PID=$!
    sleep 10
    
    if curl -f http://localhost:8080/api/health >/dev/null 2>&1; then
        print_status "Health check passed"
    else
        print_warning "Health check failed"
    fi
    
    kill $PORT_FORWARD_PID 2>/dev/null || true
}

# Cleanup function
cleanup() {
    print_status "Cleaning up temporary files..."
    rm -rf temp-manifests/
    rm -f migrate-job.yaml
    rm -f terraform-outputs.json
}

# Install monitoring (optional)
install_monitoring() {
    print_header "Installing Monitoring Stack"
    
    # Add Helm repos
    helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
    helm repo update
    
    # Install Prometheus and Grafana
    helm upgrade --install prometheus prometheus-community/kube-prometheus-stack \
        --namespace monitoring --create-namespace \
        --set grafana.adminPassword="${GRAFANA_ADMIN_PASSWORD:-admin123}" \
        --set prometheus.prometheusSpec.retention=30d \
        --set prometheus.prometheusSpec.storageSpec.volumeClaimTemplate.spec.resources.requests.storage=50Gi \
        --wait
    
    print_status "Monitoring stack installed"
}

# Main deployment function
main() {
    print_header "Starting RAG Agent v2 Infrastructure Deployment"
    print_status "Environment: $ENVIRONMENT"
    print_status "AWS Region: $AWS_REGION"
    
    # Trap cleanup on exit
    trap cleanup EXIT
    
    # Deployment steps
    check_prerequisites
    deploy_terraform
    extract_terraform_outputs
    configure_kubectl
    deploy_nginx_ingress
    build_and_push_images
    update_manifests
    create_secrets
    deploy_kubernetes
    wait_for_deployments
    run_migrations
    verify_deployment
    
    # Optional monitoring installation
    if [ "${INSTALL_MONITORING:-true}" = "true" ]; then
        install_monitoring
    fi
    
    print_header "Deployment Complete!"
    print_status "Application URL: https://${ALB_DNS_NAME}"
    print_status "EKS Cluster: $EKS_CLUSTER_NAME"
    
    if [ "${INSTALL_MONITORING:-true}" = "true" ]; then
        print_status "Grafana: kubectl port-forward service/prometheus-grafana 3000:80 -n monitoring"
    fi
    
    print_warning "Don't forget to:"
    print_warning "1. Update DNS records to point to the ALB"
    print_warning "2. Configure SSL certificates"
    print_warning "3. Update secrets with actual values"
    print_warning "4. Configure monitoring alerts"
}

# Script execution
if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
    main "$@"
fi