#!/bin/bash
# TrustAI Platform Deployment Script
# Production deployment automation

set -e

# Configuration
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
ENVIRONMENT="${1:-dev}"
REGION="${2:-us-east-1}"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Logging functions
log_info() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

log_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

log_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Check prerequisites
check_prerequisites() {
    log_info "Checking prerequisites..."
    
    # Check required tools
    local tools=("terraform" "kubectl" "helm" "docker" "git")
    for tool in "${tools[@]}"; do
        if ! command -v "$tool" &> /dev/null; then
            log_error "$tool is not installed or not in PATH"
            exit 1
        fi
        log_success "$tool is available"
    done
    
    # Check AWS CLI and configuration
    if ! aws sts get-caller-identity &> /dev/null; then
        log_error "AWS CLI is not configured or credentials are invalid"
        exit 1
    fi
    
    # Check kubectl context
    if ! kubectl cluster-info &> /dev/null; then
        log_error "No kubectl cluster context available"
        exit 1
    fi
    
    log_success "All prerequisites satisfied"
}

# Setup environment
setup_environment() {
    log_info "Setting up environment for $ENVIRONMENT..."
    
    # Create terraform variables file if it doesn't exist
    local tfvars_file="$PROJECT_ROOT/infra/terraform/terraform.tfvars"
    if [[ ! -f "$tfvars_file" ]]; then
        log_info "Creating terraform.tfvars file..."
        cat > "$tfvars_file" << EOF
project_name = "trustai"
environment   = "$ENVIRONMENT"
aws_region    = "$REGION"

# Domain configuration
domain_name = "trustai.ai"
EOF
        log_warning "Please update terraform.tfvars with your specific configuration"
    fi
    
    # Set kubectl context
    kubectl config use-context "$(kubectl config current-context)" || true
}

# Deploy infrastructure with Terraform
deploy_infrastructure() {
    log_info "Deploying infrastructure with Terraform..."
    
    cd "$PROJECT_ROOT/infra/terraform"
    
    # Initialize Terraform
    terraform init
    
    # Validate configuration
    terraform validate
    
    # Plan deployment
    terraform plan -out=tfplan
    
    # Apply changes
    terraform apply tfplan
    
    log_success "Infrastructure deployed successfully"
}

# Build and push Docker images
build_and_push_images() {
    log_info "Building and pushing Docker images..."
    
    local services=("control-plane" "connector-agent" "fhe-cluster" "federated-orch" "zk-engine" "compliance-suite")
    
    # Get AWS account ID and ECR repository URLs
    local account_id=$(aws sts get-caller-identity --query Account --output text)
    local region=$REGION
    local ecr_base="${account_id}.dkr.ecr.${region}.amazonaws.com"
    
    # Create ECR repositories if they don't exist
    for service in "${services[@]}"; do
        local repo_name="trustai/${service}"
        if ! aws ecr describe-repositories --repository-names "$repo_name" &> /dev/null; then
            log_info "Creating ECR repository: $repo_name"
            aws ecr create-repository --repository-name "$repo_name"
        fi
    done
    
    # Login to ECR
    aws ecr get-login-password --region "$region" | docker login --username AWS --password-stdin "${account_id}.dkr.ecr.${region}.amazonaws.com"
    
    # Build and push images
    for service in "${services[@]}"; do
        log_info "Building image for $service..."
        
        # Create Dockerfile if it doesn't exist
        local dockerfile="$PROJECT_ROOT/services/${service}/Dockerfile"
        if [[ ! -f "$dockerfile" ]]; then
            create_dockerfile "$service" "$dockerfile"
        fi
        
        # Build image
        local image_tag="${ecr_base}/trustai/${service}:latest"
        docker build -t "$image_tag" -f "$dockerfile" "$PROJECT_ROOT/services/${service}"
        
        # Push image
        docker push "$image_tag"
        
        log_success "Image pushed: $image_tag"
    done
}

# Create Dockerfiles for services
create_dockerfile() {
    local service=$1
    local dockerfile=$2
    
    case $service in
        "control-plane")
            cat > "$dockerfile" << 'EOF'
FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
EOF
            ;;
        "federated-orch")
            cat > "$dockerfile" << 'EOF'
FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8082

CMD ["python", "orchestrator.py"]
EOF
            ;;
        "fhe-cluster")
            cat > "$dockerfile" << 'EOF'
FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8081

CMD ["python", "worker.py"]
EOF
            ;;
        *)
            cat > "$dockerfile" << EOF
FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8080

CMD ["python", "${service}.py"]
EOF
            ;;
    esac
    
    log_info "Created Dockerfile for $service"
}

# Deploy to Kubernetes with Helm
deploy_to_kubernetes() {
    log_info "Deploying to Kubernetes with Helm..."
    
    cd "$PROJECT_ROOT/infra/helm"
    
    # Add required Helm repositories
    helm repo add bitnami https://charts.bitnami.com/bitnami || true
    helm repo add jetstack https://charts.jetstack.io || true
    helm repo update
    
    # Install cert-manager if not already installed
    if ! kubectl get namespace cert-manager &> /dev/null; then
        log_info "Installing cert-manager..."
        kubectl apply -f https://github.com/cert-manager/cert-manager/releases/download/v1.13.0/cert-manager.yaml
    fi
    
    # Install or upgrade the TrustAI platform
    local release_name="trustai"
    local namespace="trustai-platform"
    
    # Create namespace if it doesn't exist
    kubectl create namespace "$namespace" --dry-run=client -o yaml | kubectl apply -f -
    
    # Deploy with Helm
    helm upgrade --install "$release_name" ./trustai-chart \
        --namespace "$namespace" \
        --values ./values-"$ENVIRONMENT".yaml \
        --wait \
        --timeout=10m
    
    log_success "Application deployed successfully to Kubernetes"
}

# Run post-deployment checks
post_deployment_checks() {
    log_info "Running post-deployment checks..."
    
    local namespace="trustai-platform"
    
    # Check if all pods are running
    log_info "Checking pod status..."
    kubectl get pods -n "$namespace"
    
    # Check services
    log_info "Checking service status..."
    kubectl get services -n "$namespace"
    
    # Check ingress
    log_info "Checking ingress status..."
    kubectl get ingress -n "$namespace"
    
    # Test API endpoints
    log_info "Testing API endpoints..."
    
    # Get load balancer URL
    local ingress_url=$(kubectl get ingress -n "$namespace" -o jsonpath='{.items[0].status.loadBalancer.ingress[0].hostname}')
    
    if [[ -n "$ingress_url" ]]; then
        log_info "Testing health endpoint..."
        curl -f "http://${ingress_url}/health" || log_warning "Health endpoint test failed"
    fi
    
    log_success "Post-deployment checks completed"
}

# Show deployment summary
show_deployment_summary() {
    log_success "TrustAI Platform deployment completed!"
    
    echo ""
    echo "=== Deployment Summary ==="
    echo "Environment: $ENVIRONMENT"
    echo "Region: $REGION"
    echo "Namespace: trustai-platform"
    echo ""
    
    # Show kubectl get all
    kubectl get all -n trustai-platform
    
    echo ""
    echo "=== Next Steps ==="
    echo "1. Configure DNS for your domain to point to the load balancer"
    echo "2. Set up SSL certificates if using custom domain"
    echo "3. Configure monitoring and alerting"
    echo "4. Run integration tests"
    echo "5. Set up backup and disaster recovery"
    
    echo ""
    echo "=== Useful Commands ==="
    echo "View logs: kubectl logs -f deployment/trustai-control-plane -n trustai-platform"
    echo "Port forward: kubectl port-forward svc/trustai-control-plane 8000:80 -n trustai-platform"
    echo "SSH to pod: kubectl exec -it deployment/trustai-control-plane -n trustai-platform -- /bin/bash"
    echo "Scale deployment: kubectl scale deployment trustai-control-plane --replicas=5 -n trustai-platform"
}

# Cleanup function
cleanup() {
    log_warning "Deployment interrupted or failed"
    # Add cleanup logic if needed
    exit 1
}

# Main deployment function
main() {
    log_info "Starting TrustAI Platform deployment"
    log_info "Environment: $ENVIRONMENT"
    log_info "Region: $REGION"
    
    # Set up cleanup trap
    trap cleanup INT TERM
    
    # Run deployment steps
    check_prerequisites
    setup_environment
    deploy_infrastructure
    build_and_push_images
    deploy_to_kubernetes
    post_deployment_checks
    show_deployment_summary
    
    log_success "Deployment completed successfully!"
}

# Parse command line arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        -h|--help)
            echo "Usage: $0 [ENVIRONMENT] [REGION]"
            echo ""
            echo "Arguments:"
            echo "  ENVIRONMENT  Deployment environment (dev, staging, production) [default: dev]"
            echo "  REGION       AWS region [default: us-east-1]"
            echo ""
            echo "Examples:"
            echo "  $0 dev us-east-1"
            echo "  $0 production eu-west-1"
            exit 0
            ;;
        *)
            break
            ;;
    esac
    shift
done

# Run main function
main "$@"
