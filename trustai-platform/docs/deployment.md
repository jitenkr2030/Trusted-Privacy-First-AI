# TrustAI Platform Deployment Guide

This guide covers deploying the TrustAI privacy-first AI platform to production environments.

## Table of Contents

1. [Prerequisites](#prerequisites)
2. [Quick Start](#quick-start)
3. [Infrastructure Deployment](#infrastructure-deployment)
4. [Application Deployment](#application-deployment)
5. [Configuration](#configuration)
6. [Security Setup](#security-setup)
7. [Monitoring and Observability](#monitoring-and-observability)
8. [Troubleshooting](#troubleshooting)
9. [Scaling](#scaling)

## Prerequisites

### Required Tools

- **Terraform** (>= 1.0) - Infrastructure as Code
- **Kubernetes** (>= 1.25) - Container orchestration
- **Helm** (>= 3.0) - Kubernetes package manager
- **Docker** (>= 20.0) - Containerization
- **kubectl** - Kubernetes CLI
- **AWS CLI** (>= 2.0) - AWS command line interface
- **Git** - Version control

### Cloud Requirements

- **AWS Account** with appropriate permissions
- **Route 53** domain management (optional)
- **Certificate Manager** SSL certificates (optional)
- **VPC** with private and public subnets
- **IAM** roles and policies

### Local Setup

```bash
# Clone the repository
git clone https://github.com/trustai/platform.git
cd platform

# Make deployment script executable
chmod +x scripts/deploy.sh

# Install AWS CLI
curl "https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip" -o "awscliv2.zip"
unzip awscliv2.zip
sudo ./aws/install

# Configure AWS credentials
aws configure
```

## Quick Start

For a basic development deployment:

```bash
# Deploy to development environment
./scripts/deploy.sh dev us-east-1

# Check deployment status
kubectl get pods -n trustai-platform
kubectl get services -n trustai-platform

# Test the API
curl http://$(kubectl get ingress -n trustai-platform -o jsonpath='{.items[0].status.loadBalancer.ingress[0].hostname}')/health
```

## Infrastructure Deployment

### 1. Terraform Configuration

Update `infra/terraform/terraform.tfvars`:

```hcl
# Basic configuration
project_name = "trustai"
environment   = "production"
aws_region    = "us-east-1"

# Domain configuration
domain_name = "your-domain.com"
certificate_arn = "arn:aws:acm:us-east-1:123456789012:certificate/xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"

# Database configuration
db_instance_class = "db.r5.large"
db_allocated_storage = 500
db_max_allocated_storage = 2000

# EKS configuration
eks_version = "1.28"
eks_node_desired_capacity = 5
eks_node_max_capacity = 20
eks_instance_type = "m5.xlarge"

# Security configuration
enable_db_encryption = true
enable_s3_encryption = true
enable_vpc_flow_logs = true
```

### 2. Deploy Infrastructure

```bash
cd infra/terraform

# Initialize Terraform
terraform init

# Plan deployment
terraform plan -var-file="terraform.tfvars"

# Apply infrastructure
terraform apply -var-file="terraform.tfvars"
```

### 3. Configure kubectl

```bash
# Update kubeconfig with new cluster
aws eks update-kubeconfig --region us-east-1 --name trustai-production

# Verify cluster access
kubectl cluster-info
kubectl get nodes
```

## Application Deployment

### 1. Build and Push Images

```bash
# Build all service images
docker build -t trustai/control-plane:latest services/control-plane/
docker build -t trustai/connector-agent:latest services/connector-agent/
docker build -t trustai/fhe-cluster:latest services/fhe-cluster/
docker build -t trustai/federated-orch:latest services/federated-orch/
docker build -t trustai/zk-engine:latest services/zk-engine/
docker build -t trustai/compliance-suite:latest services/compliance-suite/

# Tag for ECR
aws ecr get-login-password --region us-east-1 | docker login --username AWS --password-stdin 123456789012.dkr.ecr.us-east-1.amazonaws.com

# Push images
docker tag trustai/control-plane:latest 123456789012.dkr.ecr.us-east-1.amazonaws.com/trustai/control-plane:latest
docker push 123456789012.dkr.ecr.us-east-1.amazonaws.com/trustai/control-plane:latest
# Repeat for other services...
```

### 2. Deploy with Helm

```bash
cd infra/helm

# Create namespace
kubectl create namespace trustai-platform

# Install cert-manager (if using custom domain)
kubectl apply -f https://github.com/cert-manager/cert-manager/releases/download/v1.13.0/cert-manager.yaml

# Deploy application
helm upgrade --install trustai ./trustai-chart \
  --namespace trustai-platform \
  --values ./values-production.yaml \
  --wait \
  --timeout=15m
```

## Configuration

### Environment Variables

Set the following environment variables in your deployment:

```bash
# Control Plane
DATABASE_URL=postgresql://username:password@postgres:5432/trustai
JWT_SECRET=your-jwt-secret-key
S3_BUCKET=trustai-production-artifacts
AWS_REGION=us-east-1

# FHE Cluster
FHE_ENGINE=tenseal
REDIS_URL=redis://:password@redis:6379/0

# Federated Orchestrator
FLOWER_FRAMEWORK=enabled
PRIVACY_BUDGET=10.0

# ZK Engine
CIRCOM_CIRCUITS_DIR=/app/circuits
PROOF_OUTPUT_DIR=/app/proofs
```

### Kubernetes Secrets

Create Kubernetes secrets for sensitive data:

```yaml
# database-secret.yaml
apiVersion: v1
kind: Secret
metadata:
  name: trustai-database
  namespace: trustai-platform
type: Opaque
stringData:
  url: "postgresql://username:password@postgres:5432/trustai"
  password: "secure-database-password"

---
# application-secrets.yaml
apiVersion: v1
kind: Secret
metadata:
  name: trustai-app-secrets
  namespace: trustai-platform
type: Opaque
stringData:
  jwt-secret: "your-jwt-secret-key"
  encryption-key: "your-encryption-key"
  redis-password: "secure-redis-password"
```

Apply secrets:
```bash
kubectl apply -f database-secret.yaml
kubectl apply -f application-secrets.yaml
```

## Security Setup

### 1. Network Policies

Enable network isolation:

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: trustai-network-policy
  namespace: trustai-platform
spec:
  podSelector:
    matchLabels:
      app: trustai
  policyTypes:
  - Ingress
  - Egress
  ingress:
  - from:
    - namespaceSelector:
        matchLabels:
          name: ingress-nginx
    ports:
    - protocol: TCP
      port: 80
    - protocol: TCP
      port: 443
```

### 2. RBAC Configuration

Set up role-based access control:

```yaml
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: trustai-admin
  namespace: trustai-platform
rules:
- apiGroups: [""]
  resources: ["*"]
  verbs: ["*"]
- apiGroups: ["apps"]
  resources: ["*"]
  verbs: ["*"]
```

### 3. Pod Security Policies

Configure pod security:

```yaml
apiVersion: policy/v1beta1
kind: PodSecurityPolicy
metadata:
  name: trustai-psp
spec:
  privileged: false
  allowPrivilegeEscalation: false
  requiredDropCapabilities:
    - ALL
  volumes:
    - 'configMap'
    - 'emptyDir'
    - 'projected'
    - 'secret'
    - 'persistentVolumeClaim'
  runAsUser:
    rule: 'MustRunAsNonRoot'
  seLinux:
    rule: 'RunAsAny'
  fsGroup:
    rule: 'RunAsAny'
```

## Monitoring and Observability

### 1. Prometheus Setup

```bash
# Install Prometheus
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm install prometheus prometheus-community/kube-prometheus-stack \
  --namespace monitoring \
  --create-namespace \
  --set prometheus.prometheusSpec.serviceMonitorSelectorNilUsesHelmValues=false \
  --set prometheus.prometheusSpec.podMonitorSelectorNilUsesHelmValues=false
```

### 2. Grafana Dashboards

Import custom dashboards for:
- Platform health metrics
- API response times
- Resource utilization
- Security events
- Business metrics

### 3. Logging Setup

Configure ELK stack:

```bash
# Install Elasticsearch
helm repo add elastic https://helm.elastic.co
helm install elasticsearch elastic/elasticsearch \
  --namespace logging \
  --create-namespace

# Install Kibana
helm install kibana elastic/kibana \
  --namespace logging

# Install Fluentd
helm install fluentd fluent/fluentd \
  --namespace logging
```

### 4. Alerting Rules

Configure alerts for:
- High error rates
- Resource exhaustion
- Security incidents
- Performance degradation
- Infrastructure failures

## Troubleshooting

### Common Issues

#### 1. Pods Not Starting

```bash
# Check pod status
kubectl get pods -n trustai-platform

# Check pod logs
kubectl logs -f deployment/trustai-control-plane -n trustai-platform

# Check events
kubectl get events -n trustai-platform --sort-by='.lastTimestamp'

# Check resource limits
kubectl describe pod <pod-name> -n trustai-platform
```

#### 2. Database Connection Issues

```bash
# Check database service
kubectl get svc postgresql -n trustai-platform

# Test database connectivity
kubectl exec -it <pod-name> -n trustai-platform -- psql -h postgresql -U trustai -d trustai

# Check database logs
kubectl logs -f statefulset/postgresql -n trustai-platform
```

#### 3. Ingress Issues

```bash
# Check ingress status
kubectl get ingress -n trustai-platform

# Check ingress controller logs
kubectl logs -f deployment/ingress-nginx-controller -n ingress-nginx

# Check DNS resolution
nslookup api.your-domain.com
```

#### 4. Image Pull Issues

```bash
# Check image pull secrets
kubectl get secrets -n trustai-platform

# Check ECR permissions
aws ecr get-login-password --region us-east-1 | docker login --username AWS --password-stdin <account-id>.dkr.ecr.us-east-1.amazonaws.com

# Check image availability
aws ecr describe-images --repository-name trustai/control-plane --registry-id <account-id>
```

### Debugging Commands

```bash
# Get detailed pod information
kubectl describe pod <pod-name> -n trustai-platform

# Execute commands in pod
kubectl exec -it <pod-name> -n trustai-platform -- /bin/bash

# Port forward for debugging
kubectl port-forward svc/trustai-control-plane 8000:80 -n trustai-platform

# Check resource usage
kubectl top pods -n trustai-platform
kubectl top nodes

# Check cluster events
kubectl get events --all-namespaces --sort-by='.lastTimestamp'
```

## Scaling

### Horizontal Pod Autoscaling

```yaml
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: trustai-control-plane-hpa
  namespace: trustai-platform
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: trustai-control-plane
  minReplicas: 3
  maxReplicas: 20
  metrics:
  - type: Resource
    resource:
      name: cpu
      target:
        type: Utilization
        averageUtilization: 70
  - type: Resource
    resource:
      name: memory
      target:
        type: Utilization
        averageUtilization: 80
```

### Vertical Pod Autoscaling

```yaml
apiVersion: autoscaling.k8s.io/v1
kind: VerticalPodAutoscaler
metadata:
  name: trustai-control-plane-vpa
  namespace: trustai-platform
spec:
  targetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: trustai-control-plane
  updatePolicy:
    updateMode: "Auto"
```

### Cluster Autoscaling

Enable cluster autoscaling:

```bash
# Install cluster autoscaler
kubectl apply -f https://raw.githubusercontent.com/kubernetes/autoscaler/master/cluster-autoscaler/cloudprovider/aws/examples/cluster-autoscaler-autodiscover.yaml

# Configure autoscaler parameters
kubectl set env deployment/cluster-autoscaler -n kube-system SCALE_DOWN_DELAY_AFTER_ADD=10m
kubectl set env deployment/cluster-autoscaler -n kube-system SCALE_DOWN_UNNEEDED_TIME=10m
kubectl set env deployment/cluster-autoscaler -n kube-system SCALE_DOWNUTILIZATIONTHRESHOLD=0.5
```

## Backup and Recovery

### Database Backup

```bash
# Create database backup
kubectl exec -it deployment/postgresql -n trustai-platform -- pg_dump -U trustai trustai > backup-$(date +%Y%m%d-%H%M%S).sql

# Automated backup script
#!/bin/bash
BACKUP_FILE="trustai-backup-$(date +%Y%m%d-%H%M%S).sql"
kubectl exec -it deployment/postgresql -n trustai-platform -- pg_dump -U trustai trustai > $BACKUP_FILE
aws s3 cp $BACKUP_FILE s3://trustai-backups/
rm $BACKUP_FILE
```

### Configuration Backup

```bash
# Backup Helm values
helm get values trustai -n trustai-platform > trustai-values-$(date +%Y%m%d).yaml

# Backup Kubernetes resources
kubectl get all,configmaps,secrets -n trustai-platform -o yaml > trustai-resources-$(date +%Y%m%d).yaml
```

## Support

For deployment support:

- **Documentation**: https://docs.trustai.ai
- **GitHub Issues**: https://github.com/trustai/platform/issues
- **Support Email**: support@trustai.ai
- **Emergency Contact**: emergency@trustai.ai

## Security Considerations

- Always use strong, unique passwords and keys
- Enable encryption at rest and in transit
- Implement network policies for micro-segmentation
- Regular security scans and vulnerability assessments
- Keep all components updated with security patches
- Implement proper logging and monitoring
- Use infrastructure as code for reproducible deployments
- Regular backup testing and disaster recovery drills
