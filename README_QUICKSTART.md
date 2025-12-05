# TrustAI AI Platform - Quick Start Guide

## Overview

TrustAI is an enterprise-grade private AI platform with 5 core capabilities:
- **TEEs**: Trusted Execution Environments (AWS Nitro Enclaves, Intel SGX)
- **FHE**: Fully Homomorphic Encryption for encrypted inference
- **Federated Learning**: Distributed model training
- **Zero-Knowledge Proofs**: Audit verification
- **Compliance**: GDPR-ready privacy controls

## Prerequisites

### System Requirements
- **OS**: Linux, macOS, or Windows with WSL2
- **Docker**: Version 20.10+ and Docker Compose V2
- **Git**: Latest version
- **Make**: For running convenience scripts
- **Python**: 3.11+ (for local development)
- **Node.js**: 18+ (for ZK engine)
- **Go**: 1.21+ (for connector agent)

### Install Dependencies

**Ubuntu/Debian:**
```bash
# Install Docker
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh
sudo usermod -aG docker $USER

# Install Docker Compose V2
sudo curl -L "https://github.com/docker/compose/releases/latest/download/docker-compose-$(uname -s)-$(uname -m)" -o /usr/local/bin/docker-compose
sudo chmod +x /usr/local/bin/docker-compose

# Install other dependencies
sudo apt update
sudo apt install -y git make python3.11 nodejs npm golang-go
```

**macOS:**
```bash
# Using Homebrew
brew install docker docker-compose git make python@3.11 node go
# Download Docker Desktop for macOS from official website
```

**Windows (WSL2):**
```bash
# Install Docker Desktop for Windows and enable WSL2 integration
# Install dependencies in WSL2
sudo apt update
sudo apt install -y git make python3.11 nodejs npm golang-go
```

## Quick Start

### 1. Clone and Setup

```bash
# Clone the repository
git clone https://github.com/your-org/trustai-platform.git
cd trustai-platform

# Verify environment
make check-env

# Generate development certificates
make generate-certs-dev
```

### 2. Start Development Environment

```bash
# Start all services
docker-compose up -d

# Check service status
docker-compose ps

# View logs
docker-compose logs -f control-plane

# Verify services are ready
curl -f http://localhost:8000/health || echo "Services starting..."
```

**Expected Output:**
```
NAME                    IMAGE                           COMMAND                  SERVICE             STATUS              PORTS
trustai_redis_1     redis:7-alpine                 "docker-entrypoint.s…"   redis               running             0.0.0.0:6379->6379/tcp
trustai_postgres_1  postgres:15                    "docker-entrypoint.s…"   postgres            running             0.0.0.0:5432->5432/tcp
trustai_control_1   trustai-control-plane:dev  "python -m uvicorn a…"   control-plane       running             0.0.0.0:8000->8000/tcp
trustai_fhe_1       trustai-fhe-cluster:dev   "python worker.py"       fhe-cluster         running             0.0.0.0:8001->8001/tcp
trustai_fed_1       trustai-federated-orch:dev "python orchestrator.py" federated-orch      running             0.0.0.0:8002->8002/tcp
trustai_zk_1        trustai-zk-engine:dev     "node generate_proof.js" zk-engine           running             0.0.0.0:8003->8003/tcp
trustai_agent_1     trustai-connector-agent:dev "./connector-agent"    connector-agent     running             0.0.0.0:8080->8080/tcp
```

### 3. Verify Installation

```bash
# Health checks
curl -s http://localhost:8000/health | jq
curl -s http://localhost:8001/health | jq
curl -s http://localhost:8002/health | jq
curl -s http://localhost:8003/health | jq

# Should return: {"status": "healthy", "service": "control-plane"}
```

## Core API Testing

### 1. Authentication

```bash
# Get JWT token
export JWT_TOKEN=$(curl -s -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "username": "admin",
    "password": "admin123"
  }' | jq -r '.access_token')

echo "JWT Token: $JWT_TOKEN"
```

### 2. Tenant Management

```bash
# Create tenant
curl -X POST http://localhost:8000/tenants \
  -H "Authorization: Bearer $JWT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Acme Corp",
    "domain": "acme.com",
    "compliance_level": "gdpr"
  }'

# List tenants
curl -X GET http://localhost:8000/tenants \
  -H "Authorization: Bearer $JWT_TOKEN"
```

### 3. Model Registry

```bash
# Register AI model
curl -X POST http://localhost:8000/models/register \
  -H "Authorization: Bearer $JWT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "fraud-detection-v1",
    "type": "classification",
    "version": "1.0.0",
    "framework": "pytorch",
    "encrypted": true
  }'

# List models
curl -X GET http://localhost:8000/models \
  -H "Authorization: Bearer $JWT_TOKEN"
```

### 4. Encrypted Inference (FHE)

```bash
# Submit encrypted inference request
curl -X POST http://localhost:8000/fhe/inference \
  -H "Authorization: Bearer $JWT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "model_id": "fraud-detection-v1",
    "encrypted_data": "eyJ0eXBlIjoiYnl0ZV9hcnJheSJ9...",
    "batch_size": 1
  }'

# Get inference status
curl -X GET http://localhost:8000/fhe/status/request-123 \
  -H "Authorization: Bearer $JWT_TOKEN"
```

### 5. Federated Learning

```bash
# Start federated learning round
curl -X POST http://localhost:8000/federated/start-round \
  -H "Authorization: Bearer $JWT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "model_id": "fraud-detection-v1",
    "participants": ["tenant1", "tenant2", "tenant3"],
    "min_participants": 2
  }'

# Get round status
curl -X GET http://localhost:8000/federated/rounds/1 \
  -H "Authorization: Bearer $JWT_TOKEN"
```

### 6. Zero-Knowledge Proofs

```bash
# Generate compliance proof
curl -X POST http://localhost:8003/zk/generate-proof \
  -H "Content-Type: application/json" \
  -d '{
    "proof_type": "compliance_audit",
    "model_id": "fraud-detection-v1",
    "audit_data": "eyJ0eXBlIjoiY3VycmVudC1hdWRpdCJ9..."
  }'

# Verify proof
curl -X POST http://localhost:8003/zk/verify-proof \
  -H "Content-Type: application/json" \
  -d '{
    "proof_id": "proof-123",
    "verification_key": "verification-key-here"
  }'
```

## Advanced Testing

### Load Testing

```bash
# Install artillery for load testing
npm install -g artillery

# Run load tests
artillery run tests/load/inference-load.yml

# Custom load test
curl -X POST http://localhost:8000/fhe/inference \
  -H "Authorization: Bearer $JWT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"model_id": "test-model", "encrypted_data": "test-data", "iterations": 100}'
```

### Security Testing

```bash
# Test mTLS connection
openssl s_client -connect localhost:8000 \
  -cert security/certs/client.crt \
  -key security/certs/client.key \
  -CAfile security/certs/ca.crt

# Test rate limiting
for i in {1..20}; do
  curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8000/health
done
```

## Development Workflow

### Local Development

```bash
# Start specific service in development mode
docker-compose up -d redis postgres

# Run control-plane locally
cd services/control-plane
uv pip install -r requirements.txt
python -m uvicorn app.main:app --reload --port 8000

# In another terminal - run FHE cluster
cd services/fhe-cluster
python worker.py

# In another terminal - run federated orchestrator
cd services/federated-orch
python orchestrator.py
```

### Code Changes

```bash
# Make changes to code
# Services will auto-reload in development mode

# Run tests
make test-all

# Check code quality
make lint
make format
```

### Database Management

```bash
# Run migrations
make migrate-up

# Create migration
make migrate-create msg="Add new table"

# Reset database (development only)
make db-reset
```

## Production Deployment

### 1. Environment Preparation

```bash
# Create production environment file
cp config/production/config.example .env.prod

# Edit production configuration
vim .env.prod

# Generate production certificates
make generate-certs-prod
```

### 2. Infrastructure Setup

**AWS (Recommended):**
```bash
# Create ECS cluster
aws ecs create-cluster --cluster-name trustai-prod

# Create RDS PostgreSQL instance
aws rds create-db-instance \
  --db-instance-identifier trustai-postgres \
  --db-instance-class db.r5.large \
  --engine postgres \
  --master-username admin \
  --master-user-password YourSecurePassword123 \
  --allocated-storage 100

# Create ElastiCache Redis cluster
aws elasticache create-cache-cluster \
  --cache-cluster-id trustai-redis \
  --cache-node-type cache.r5.large \
  --engine redis \
  --num-cache-nodes 1
```

**Docker Swarm:**
```bash
# Initialize swarm
docker swarm init

# Deploy stack
docker stack deploy -c docker-compose.prod.yml trustai

# Scale services
docker service scale trustai_control_plane=3
docker service scale trustai_fhe_cluster=5
```

### 3. CI/CD Pipeline

```bash
# Push to main branch triggers deployment
git push origin main

# Manual deployment
make deploy-staging
make deploy-production
```

### 4. Monitoring Setup

```bash
# Access Grafana dashboard
open http://localhost:3000
# Username: admin, Password: admin

# View Prometheus metrics
open http://localhost:9090

# Check service health
make health-check
```

## Troubleshooting

### Common Issues

**Services won't start:**
```bash
# Check logs
docker-compose logs -f

# Check port conflicts
netstat -tulpn | grep :8000

# Restart services
docker-compose restart
```

**Database connection issues:**
```bash
# Check PostgreSQL
docker-compose exec postgres psql -U admin -d trustai

# Reset database
make db-reset
```

**Memory issues:**
```bash
# Check Docker resources
docker stats

# Increase Docker Desktop memory to 4GB+
```

**Certificate issues:**
```bash
# Regenerate certificates
make generate-certs-dev

# Check certificate validity
openssl x509 -in security/certs/ca.crt -text -noout
```

### Log Locations

- **Control Plane**: `docker-compose logs control-plane`
- **FHE Cluster**: `docker-compose logs fhe-cluster`
- **Federated Orchestrator**: `docker-compose logs federated-orch`
- **ZK Engine**: `docker-compose logs zk-engine`
- **Connector Agent**: `docker-compose logs connector-agent`

### Getting Help

- **Documentation**: [Link to full docs]
- **Issues**: [GitHub Issues]
- **Discussions**: [GitHub Discussions]
- **Support**: support@trustai.ai

## Next Steps

After completing this quick start:

1. **Review Testing Guide**: `TESTING.md` - Run comprehensive test suite
2. **Security Review**: `SECURITY.md` - Understand security configurations
3. **Monitoring Setup**: `MONITORING.md` - Configure production monitoring
4. **Compliance Guide**: `COMPLIANCE.md` - GDPR and regulatory compliance
5. **Architecture Deep Dive**: `ARCHITECTURE.md` - Platform architecture details

---

**Quick Commands Reference:**
```bash
make start        # Start all services
make stop         # Stop all services
make restart      # Restart all services
make logs         # View all logs
make test         # Run test suite
make clean        # Clean up containers and images
make health       # Check service health
make docs         # Generate documentation
```

Happy coding! 🚀
