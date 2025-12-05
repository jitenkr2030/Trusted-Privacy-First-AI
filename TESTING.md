# TrustAI AI Platform - Testing Guide

## Overview

This guide covers comprehensive testing strategies for the TrustAI AI platform, including unit tests, integration tests, security tests, performance tests, and compliance tests.

## Testing Architecture

### Test Structure
```
tests/
├── unit/                    # Unit tests for individual components
│   ├── control-plane/
│   ├── fhe-cluster/
│   ├── federated-orch/
│   ├── zk-engine/
│   └── connector-agent/
├── integration/             # Integration tests between services
├── api/                     # API endpoint tests
├── security/                # Security and penetration tests
├── performance/             # Load and performance tests
├── compliance/              # GDPR and regulatory compliance tests
├── fixtures/                # Test data and fixtures
└── conftest.py             # pytest configuration
```

### Test Dependencies

Install testing dependencies:
```bash
# Python testing
uv pip install pytest pytest-asyncio pytest-cov pytest-mock pytest-xdist

# Security testing
uv pip install bandit safety semgrep

# Performance testing
uv pip install locust pytest-benchmark

# API testing
uv pip install httpx requests factory-boy faker

# Database testing
uv pip install pytest-postgresql pytest-redis
```

## Running Tests

### Quick Test Commands

```bash
# Run all tests
make test-all

# Run specific test categories
make test-unit          # Unit tests only
make test-integration   # Integration tests only
make test-api          # API tests only
make test-security     # Security tests only
make test-performance  # Performance tests only
make test-compliance   # Compliance tests only

# Run tests with coverage
make test-coverage

# Run tests in parallel
make test-parallel

# Run specific test file
pytest tests/unit/control-plane/test_auth.py -v

# Run specific test
pytest tests/unit/control-plane/test_auth.py::test_jwt_token_validation -v
```

### Service-Specific Tests

```bash
# Control Plane (Python/FastAPI)
cd services/control-plane
pytest tests/ -v --cov=app --cov-report=html

# FHE Cluster (Python)
cd services/fhe-cluster
pytest tests/ -v

# Federated Orchestrator (Python)
cd services/federated-orch
pytest tests/ -v

# ZK Engine (Node.js)
cd services/zk-engine
npm test

# Connector Agent (Go)
cd services/connector-agent
go test -v ./...
```

## Detailed Test Categories

### 1. Unit Tests

#### Control Plane Unit Tests

**Authentication Tests:**
```python
# tests/unit/control-plane/test_auth.py
import pytest
from unittest.mock import Mock, patch
from app.auth import JWTHandler, TenantManager

class TestJWTHandler:
    def test_jwt_token_generation(self):
        """Test JWT token creation and validation"""
        handler = JWTHandler()
        token = handler.create_token({"user_id": "123", "tenant_id": "acme"})
        
        assert token is not None
        assert isinstance(token, str)
        
        # Validate token
        payload = handler.validate_token(token)
        assert payload["user_id"] == "123"
        assert payload["tenant_id"] == "acme"

    def test_token_expiration(self):
        """Test token expiration handling"""
        handler = JWTHandler()
        token = handler.create_token({"user_id": "123"}, expires_in=1)
        
        # Token should be valid initially
        payload = handler.validate_token(token)
        assert payload["user_id"] == "123"
        
        # Simulate token expiration (mock time)
        with patch('time.time', return_value=time.time() + 3600):
            with pytest.raises(Exception):
                handler.validate_token(token)

    def test_invalid_token_handling(self):
        """Test handling of malformed or invalid tokens"""
        handler = JWTHandler()
        
        # Test with invalid token
        with pytest.raises(Exception):
            handler.validate_token("invalid.token.here")
        
        # Test with tampered token
        tampered_token = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.invalid.signature"
        with pytest.raises(Exception):
            handler.validate_token(tampered_token)
```

**Tenant Management Tests:**
```python
# tests/unit/control-plane/test_tenant.py
class TestTenantManager:
    def test_tenant_creation(self):
        """Test tenant creation with GDPR compliance"""
        manager = TenantManager()
        
        tenant_data = {
            "name": "Acme Corp",
            "domain": "acme.com",
            "compliance_level": "gdpr"
        }
        
        tenant = manager.create_tenant(tenant_data)
        
        assert tenant.id is not None
        assert tenant.name == "Acme Corp"
        assert tenant.compliance_level == "gdpr"
        assert tenant.data_encryption_enabled is True

    def test_tenant_isolation(self):
        """Test tenant data isolation"""
        manager = TenantManager()
        
        tenant1 = manager.create_tenant({
            "name": "Company A",
            "domain": "companya.com"
        })
        
        tenant2 = manager.create_tenant({
            "name": "Company B", 
            "domain": "companyb.com"
        })
        
        # Test data isolation
        assert tenant1.id != tenant2.id
        assert "Company A" not in manager.get_tenant_data(tenant2.id)
        assert "Company B" not in manager.get_tenant_data(tenant1.id)

    def test_compliance_validation(self):
        """Test GDPR compliance validation"""
        manager = TenantManager()
        
        # Valid GDPR compliance
        valid_tenant = {
            "name": "GDPR Corp",
            "data_retention_days": 365,
            "consent_required": True,
            "anonymization_enabled": True
        }
        
        assert manager.validate_compliance(valid_tenant) is True
        
        # Invalid compliance
        invalid_tenant = {
            "name": "Non-compliant Corp",
            "data_retention_days": 3650,  # Too long
            "consent_required": False
        }
        
        assert manager.validate_compliance(invalid_tenant) is False
```

**Model Registry Tests:**
```python
# tests/unit/control-plane/test_models.py
class TestModelRegistry:
    def test_model_registration(self):
        """Test AI model registration with encryption flags"""
        registry = ModelRegistry()
        
        model_data = {
            "name": "fraud-detection-v1",
            "type": "classification",
            "framework": "pytorch",
            "encrypted": True,
            "fhe_capable": True
        }
        
        model = registry.register_model(model_data)
        
        assert model.id is not None
        assert model.encrypted is True
        assert model.fhe_capable is True
        assert model.status == "registered"

    def test_model_versioning(self):
        """Test model version management"""
        registry = ModelRegistry()
        
        # Register initial version
        model_v1 = registry.register_model({
            "name": "sentiment-model",
            "version": "1.0.0"
        })
        
        # Register new version
        model_v2 = registry.register_model({
            "name": "sentiment-model",
            "version": "1.1.0"
        })
        
        assert model_v1.id != model_v2.id
        assert model_v1.version == "1.0.0"
        assert model_v2.version == "1.1.0"
        
        # Get latest version
        latest = registry.get_latest_version("sentiment-model")
        assert latest.version == "1.1.0"
```

#### FHE Cluster Tests

**Homomorphic Operations Tests:**
```python
# tests/unit/fhe-cluster/test_operations.py
import tenseal as ts
from worker import FHEOperations

class TestFHEOperations:
    def test_encrypted_vector_creation(self):
        """Test encrypted vector creation"""
        ops = FHEOperations()
        
        plaintext_vector = [1.0, 2.0, 3.0, 4.0]
        encrypted_vector = ops.encrypt_vector(plaintext_vector)
        
        assert isinstance(encrypted_vector, ts.CKKSVector)
        
        # Test decryption
        decrypted = ops.decrypt_vector(encrypted_vector)
        assert len(decrypted) == len(plaintext_vector)
        
        # Verify values (with tolerance for floating point)
        for i, val in enumerate(decrypted):
            assert abs(val - plaintext_vector[i]) < 1e-5

    def test_encrypted_addition(self):
        """Test homomorphic addition"""
        ops = FHEOperations()
        
        vec1 = [1.0, 2.0, 3.0]
        vec2 = [4.0, 5.0, 6.0]
        
        enc1 = ops.encrypt_vector(vec1)
        enc2 = ops.encrypt_vector(vec2)
        
        result = ops.add_encrypted_vectors(enc1, enc2)
        decrypted = ops.decrypt_vector(result)
        
        expected = [5.0, 7.0, 9.0]
        for i, val in enumerate(decrypted):
            assert abs(val - expected[i]) < 1e-5

    def test_encrypted_multiplication(self):
        """Test homomorphic multiplication"""
        ops = FHEOperations()
        
        vec1 = [2.0, 3.0, 4.0]
        scalar = 3.0
        
        encrypted_vector = ops.encrypt_vector(vec1)
        result = ops.multiply_encrypted_vector(encrypted_vector, scalar)
        decrypted = ops.decrypt_vector(result)
        
        expected = [6.0, 9.0, 12.0]
        for i, val in enumerate(decrypted):
            assert abs(val - expected[i]) < 1e-5

    def test_neural_network_inference(self):
        """Test encrypted neural network inference"""
        ops = FHEOperations()
        
        # Simple neural network: [2, 3, 1] with ReLU activation
        weights = [
            [0.5, -0.3, 0.8],  # Layer 1 weights
            [0.2, 0.9, -0.4]   # Layer 2 weights
        ]
        biases = [[0.1], [0.2]]
        
        # Input data
        input_data = [1.0, 0.5]
        encrypted_input = ops.encrypt_vector(input_data)
        
        # Perform inference
        result = ops.neural_network_inference(
            encrypted_input, weights, biases
        )
        decrypted = ops.decrypt_vector(result)
        
        assert len(decrypted) == 1
        assert isinstance(decrypted[0], float)
```

#### Federated Learning Tests

**Orchestrator Tests:**
```python
# tests/unit/federated-orch/test_orchestrator.py
import pytest
from unittest.mock import Mock, AsyncMock
from orchestrator import FederatedOrchestrator

class TestFederatedOrchestrator:
    def test_round_initialization(self):
        """Test federated learning round setup"""
        orchestrator = FederatedOrchestrator()
        
        round_config = {
            "model_id": "federated-model",
            "participants": ["tenant1", "tenant2", "tenant3"],
            "min_participants": 2,
            "privacy_budget": 1.0
        }
        
        round_id = orchestrator.initialize_round(round_config)
        
        assert round_id is not None
        assert orchestrator.get_round_status(round_id)["status"] == "initialized"
        assert len(orchestrator.get_round_status(round_id)["participants"]) == 3

    def test_model_aggregation(self):
        """Test federated model aggregation"""
        orchestrator = FederatedOrchestrator()
        
        # Mock model updates from participants
        participant_updates = [
            {"weights": [0.1, 0.2, 0.3], "data_size": 100},
            {"weights": [0.15, 0.25, 0.35], "data_size": 150},
            {"weights": [0.12, 0.22, 0.32], "data_size": 75}
        ]
        
        aggregated = orchestrator.aggregate_updates(participant_updates)
        
        # Weighted average based on data size
        expected = [
            (0.1*100 + 0.15*150 + 0.12*75) / (100+150+75),
            (0.2*100 + 0.25*150 + 0.22*75) / (100+150+75),
            (0.3*100 + 0.35*150 + 0.32*75) / (100+150+75)
        ]
        
        assert len(aggregated["weights"]) == 3
        for i, weight in enumerate(aggregated["weights"]):
            assert abs(weight - expected[i]) < 1e-6

    def test_differential_privacy(self):
        """Test differential privacy noise injection"""
        orchestrator = FederatedOrchestrator()
        
        original_weights = [0.5, 0.3, 0.2]
        privacy_budget = 1.0
        
        private_weights = orchestrator.add_differential_privacy(
            original_weights, privacy_budget
        )
        
        # Noise should be added but maintain approximate values
        assert len(private_weights) == len(original_weights)
        
        # Test with different privacy budgets
        strict_private = orchestrator.add_differential_privacy(
            original_weights, 0.5
        )
        
        # Strict privacy should have more noise
        noise_strict = sum(abs(s - o) for s, o in zip(strict_private, original_weights))
        noise_loose = sum(abs(p - o) for p, o in zip(private_weights, original_weights))
        
        assert noise_strict >= noise_loose
```

#### ZK Engine Tests

**Proof Generation Tests:**
```python
// tests/unit/zk-engine/test_proofs.js
const { ZKEngine } = require('./zk-engine');
const crypto = require('crypto');

describe('ZK Proof Generation', () => {
  let zkEngine;

  beforeEach(() => {
    zkEngine = new ZKEngine();
  });

  test('should generate compliance audit proof', async () => {
    const auditData = {
      modelId: 'fraud-detection-v1',
      timestamp: Date.now(),
      complianceChecks: [
        { check: 'data_anonymization', passed: true },
        { check: 'consent_verification', passed: true },
        { check: 'retention_compliance', passed: true }
      ],
      signature: crypto.randomBytes(32).toString('hex')
    };

    const proof = await zkEngine.generateProof({
      type: 'compliance_audit',
      data: auditData
    });

    expect(proof.id).toBeDefined();
    expect(proof.type).toBe('compliance_audit');
    expect(proof.verificationKey).toBeDefined();
    expect(proof.proofData).toBeDefined();
  });

  test('should verify proof successfully', async () => {
    // First generate a proof
    const auditData = {
      modelId: 'test-model',
      checks: ['gdpr_compliance', 'security_audit']
    };

    const proof = await zkEngine.generateProof({
      type: 'compliance_audit',
      data: auditData
    });

    // Then verify it
    const isValid = await zkEngine.verifyProof({
      proofId: proof.id,
      verificationKey: proof.verificationKey,
      proofData: proof.proofData
    });

    expect(isValid).toBe(true);
  });

  test('should detect tampered proofs', async () => {
    const auditData = {
      modelId: 'test-model',
      check: 'gdpr_compliance'
    };

    const proof = await zkEngine.generateProof({
      type: 'compliance_audit',
      data: auditData
    });

    // Tamper with proof data
    const tamperedProof = {
      ...proof,
      proofData: crypto.randomBytes(64).toString('hex')
    };

    const isValid = await zkEngine.verifyProof({
      proofId: proof.id,
      verificationKey: proof.verificationKey,
      proofData: tamperedProof.proofData
    });

    expect(isValid).toBe(false);
  });
});
```

### 2. Integration Tests

**Cross-Service Tests:**
```python
# tests/integration/test_service_integration.py
import pytest
import asyncio
from httpx import AsyncClient

class TestServiceIntegration:
    @pytest.mark.asyncio
    async def test_control_plane_to_fhe_integration(self):
        """Test integration between control plane and FHE cluster"""
        async with AsyncClient() as client:
            # 1. Register model in control plane
            auth_response = await client.post(
                "http://localhost:8000/auth/login",
                json={"username": "test", "password": "test"}
            )
            token = auth_response.json()["access_token"]
            
            # 2. Submit inference request
            inference_response = await client.post(
                "http://localhost:8000/fhe/inference",
                headers={"Authorization": f"Bearer {token}"},
                json={
                    "model_id": "test-model",
                    "encrypted_data": "test_data",
                    "batch_size": 1
                }
            )
            
            assert inference_response.status_code == 202
            request_id = inference_response.json()["request_id"]
            
            # 3. Check FHE cluster directly
            fhe_response = await client.get(f"http://localhost:8001/status/{request_id}")
            assert fhe_response.status_code == 200

    @pytest.mark.asyncio
    async def test_federated_round_integration(self):
        """Test federated learning round across multiple services"""
        async with AsyncClient() as client:
            # Start federated round
            start_response = await client.post(
                "http://localhost:8002/federated/start-round",
                json={
                    "model_id": "test-model",
                    "participants": ["tenant1", "tenant2"],
                    "min_participants": 2
                }
            )
            
            round_id = start_response.json()["round_id"]
            
            # Simulate participant updates
            for tenant in ["tenant1", "tenant2"]:
                update_response = await client.post(
                    f"http://localhost:8002/federated/update/{round_id}",
                    json={
                        "tenant_id": tenant,
                        "model_update": {"weights": [0.1, 0.2, 0.3]},
                        "data_size": 100
                    }
                )
                assert update_response.status_code == 200
            
            # Check round completion
            await asyncio.sleep(2)  # Wait for processing
            
            status_response = await client.get(
                f"http://localhost:8002/federated/status/{round_id}"
            )
            assert status_response.json()["status"] in ["completed", "aggregating"]
```

### 3. API Tests

**Control Plane API Tests:**
```python
# tests/api/test_control_plane_api.py
import pytest
from httpx import AsyncClient

class TestControlPlaneAPI:
    @pytest.mark.asyncio
    async def test_health_endpoint(self):
        async with AsyncClient(base_url="http://localhost:8000") as client:
            response = await client.get("/health")
            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "healthy"
            assert "service" in data

    @pytest.mark.asyncio
    async def test_authentication_flow(self):
        async with AsyncClient(base_url="http://localhost:8000") as client:
            # Invalid login
            response = await client.post("/auth/login", json={
                "username": "invalid",
                "password": "wrong"
            })
            assert response.status_code == 401
            
            # Valid login
            response = await client.post("/auth/login", json={
                "username": "admin",
                "password": "admin123"
            })
            assert response.status_code == 200
            data = response.json()
            assert "access_token" in data
            assert "token_type" in data

    @pytest.mark.asyncio
    async def test_tenant_crud_operations(self):
        async with AsyncClient(base_url="http://localhost:8000") as client:
            # Login first
            auth_response = await client.post("/auth/login", json={
                "username": "admin",
                "password": "admin123"
            })
            token = auth_response.json()["access_token"]
            
            headers = {"Authorization": f"Bearer {token}"}
            
            # Create tenant
            tenant_data = {
                "name": "Test Corp",
                "domain": "test.com",
                "compliance_level": "gdpr"
            }
            response = await client.post("/tenants", json=tenant_data, headers=headers)
            assert response.status_code == 201
            tenant_id = response.json()["id"]
            
            # Get tenant
            response = await client.get(f"/tenants/{tenant_id}", headers=headers)
            assert response.status_code == 200
            assert response.json()["name"] == "Test Corp"
            
            # Update tenant
            update_data = {"name": "Updated Test Corp"}
            response = await client.put(f"/tenants/{tenant_id}", json=update_data, headers=headers)
            assert response.status_code == 200
            assert response.json()["name"] == "Updated Test Corp"
            
            # Delete tenant
            response = await client.delete(f"/tenants/{tenant_id}", headers=headers)
            assert response.status_code == 204

    @pytest.mark.asyncio
    async def test_model_registration_api(self):
        async with AsyncClient(base_url="http://localhost:8000") as client:
            # Login
            auth_response = await client.post("/auth/login", json={
                "username": "admin",
                "password": "admin123"
            })
            token = auth_response.json()["access_token"]
            headers = {"Authorization": f"Bearer {token}"}
            
            # Register model
            model_data = {
                "name": "test-classifier",
                "type": "classification",
                "framework": "pytorch",
                "version": "1.0.0",
                "encrypted": True
            }
            response = await client.post("/models/register", json=model_data, headers=headers)
            assert response.status_code == 201
            model_id = response.json()["id"]
            
            # List models
            response = await client.get("/models", headers=headers)
            assert response.status_code == 200
            models = response.json()
            assert any(m["id"] == model_id for m in models)

    @pytest.mark.asyncio
    async test_fhe_inference_api(self):
        async with AsyncClient(base_url="http://localhost:8000") as client:
            # Login
            auth_response = await client.post("/auth/login", json={
                "username": "admin",
                "password": "admin123"
            })
            token = auth_response.json()["access_token"]
            headers = {"Authorization": f"Bearer {token}"}
            
            # Submit inference request
            inference_data = {
                "model_id": "test-model",
                "encrypted_data": base64.b64encode(b"test_data").decode(),
                "batch_size": 1
            }
            response = await client.post("/fhe/inference", json=inference_data, headers=headers)
            assert response.status_code == 202
            request_id = response.json()["request_id"]
            
            # Check status
            response = await client.get(f"/fhe/status/{request_id}", headers=headers)
            assert response.status_code == 200
            status_data = response.json()
            assert "status" in status_data
            assert "request_id" in status_data
```

### 4. Security Tests

**Security Scanning:**
```bash
# Run security scans
make security-scan

# Python security (Bandit)
bandit -r services/control-plane/ -f json -o security/bandit-report.json

# Dependency scanning (Safety)
safety check --json --output security/safety-report.json

# Container scanning
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock \
  -v $(pwd):/root/.cache/ anchore/grype:latest marketpulse-control-plane:dev

# Secret scanning
trufflehog --json . > security/secrets-report.json
```

**Penetration Tests:**
```python
# tests/security/test_authentication.py
class TestAuthenticationSecurity:
    def test_sql_injection_protection(self):
        """Test SQL injection protection"""
        client = TestClient(app)
        
        # Attempt SQL injection in login
        malicious_payloads = [
            {"username": "admin' OR '1'='1", "password": "anything"},
            {"username": "admin; DROP TABLE users;", "password": "test"},
            {"username": "admin' UNION SELECT * FROM users", "password": "test"}
        ]
        
        for payload in malicious_payloads:
            response = client.post("/auth/login", json=payload)
            # Should return 401, not execute SQL
            assert response.status_code == 401

    def test_xss_protection(self):
        """Test XSS protection in inputs"""
        client = TestClient(app)
        
        xss_payloads = [
            "<script>alert('xss')</script>",
            "javascript:alert('xss')",
            "<img src=x onerror=alert('xss')>"
        ]
        
        for payload in xss_payloads:
            # Test in tenant name field
            response = client.post("/tenants", json={
                "name": payload,
                "domain": "test.com"
            })
            # Should sanitize or reject
            if response.status_code == 201:
                assert payload not in response.json()["name"]

    def test_rate_limiting(self):
        """Test rate limiting on authentication endpoint"""
        client = TestClient(app)
        
        # Make many requests to trigger rate limiting
        for i in range(100):
            response = client.post("/auth/login", json={
                "username": "invalid",
                "password": "invalid"
            })
            if response.status_code == 429:  # Too Many Requests
                break
        else:
            pytest.fail("Rate limiting not working")

    def test_jwt_security(self):
        """Test JWT token security"""
        # Test token tampering
        tampered_tokens = [
            "invalid.token.format",
            "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.tampered.signature",
            "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.signature"
        ]
        
        for token in tampered_tokens:
            response = client.get("/tenants", headers={
                "Authorization": f"Bearer {token}"
            })
            assert response.status_code == 401

    def test_mtls_verification(self):
        """Test mutual TLS certificate verification"""
        # Test with invalid client certificate
        with pytest.raises(Exception):
            requests.get(
                "https://localhost:8000/health",
                cert=("invalid.crt", "invalid.key"),
                verify="security/certs/ca.crt"
            )
        
        # Test with valid client certificate
        response = requests.get(
            "https://localhost:8000/health",
            cert=("security/certs/client.crt", "security/certs/client.key"),
            verify="security/certs/ca.crt"
        )
        assert response.status_code == 200
```

### 5. Performance Tests

**Load Testing:**
```python
# tests/performance/test_load.py
import pytest
import asyncio
import time
from locust import HttpUser, task, between

class ControlPlaneLoadTest(HttpUser):
    wait_time = between(1, 3)
    
    def on_start(self):
        # Login and get token
        response = self.client.post("/auth/login", json={
            "username": "admin",
            "password": "admin123"
        })
        self.token = response.json()["access_token"]
    
    @task(3)
    def health_check(self):
        self.client.get("/health")
    
    @task(2)
    def list_tenants(self):
        self.client.get("/tenants", headers={
            "Authorization": f"Bearer {self.token}"
        })
    
    @task(1)
    def inference_request(self):
        self.client.post("/fhe/inference", json={
            "model_id": "test-model",
            "encrypted_data": "test_data",
            "batch_size": 1
        }, headers={
            "Authorization": f"Bearer {self.token}"
        })

# Run with: locust -f tests/performance/test_load.py --host=http://localhost:8000
```

**Benchmark Tests:**
```python
# tests/performance/test_benchmark.py
import pytest
import time
import statistics
from app.main import app
from fastapi.testclient import TestClient

class TestPerformanceBenchmarks:
    def test_control_plane_response_time(self):
        """Test control plane response times meet SLA"""
        client = TestClient(app)
        
        # Get auth token
        auth_response = client.post("/auth/login", json={
            "username": "admin",
            "password": "admin123"
        })
        token = auth_response.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        
        # Measure response times
        response_times = []
        for _ in range(100):
            start_time = time.time()
            response = client.get("/tenants", headers=headers)
            end_time = time.time()
            
            assert response.status_code == 200
            response_times.append(end_time - start_time)
        
        # Performance assertions
        avg_response_time = statistics.mean(response_times)
        p95_response_time = statistics.quantiles(response_times, n=20)[18]  # 95th percentile
        
        assert avg_response_time < 0.1  # 100ms average
        assert p95_response_time < 0.5  # 500ms 95th percentile

    def test_fhe_computation_performance(self):
        """Test FHE computation performance"""
        from services.fhe-cluster.worker import FHEOperations
        
        ops = FHEOperations()
        
        # Test vector sizes and compute times
        test_cases = [
            (100, "small"),
            (1000, "medium"),
            (10000, "large")
        ]
        
        for vector_size, label in test_cases:
            test_vector = [1.0] * vector_size
            
            start_time = time.time()
            encrypted = ops.encrypt_vector(test_vector)
            encrypt_time = time.time() - start_time
            
            start_time = time.time()
            decrypted = ops.decrypt_vector(encrypted)
            decrypt_time = time.time() - start_time
            
            print(f"{label} vector ({vector_size} elements):")
            print(f"  Encryption: {encrypt_time:.3f}s")
            print(f"  Decryption: {decrypt_time:.3f}s")
            
            # Performance assertions
            assert encrypt_time < 10.0  # Should complete within 10 seconds
            assert decrypt_time < 1.0   # Decryption should be faster
```

### 6. Compliance Tests

**GDPR Compliance Tests:**
```python
# tests/compliance/test_gdpr.py
class TestGDPRCompliance:
    def test_data_minimization(self):
        """Test data minimization principle"""
        manager = TenantManager()
        
        # Create tenant with minimal data
        minimal_tenant = {
            "name": "Minimal Corp",
            "email": "contact@minimal.com",
            # Only essential data, no unnecessary fields
        }
        
        tenant = manager.create_tenant(minimal_tenant)
        
        # Verify only essential data stored
        stored_data = manager.get_tenant_data(tenant.id)
        assert set(stored_data.keys()) <= {"id", "name", "email", "created_at", "compliance_level"}

    def test_right_to_erasure(self):
        """Test right to erasure (right to be forgotten)"""
        manager = TenantManager()
        
        # Create tenant
        tenant = manager.create_tenant({
            "name": "Erasable Corp",
            "email": "delete@erasable.com"
        })
        
        # Verify data exists
        assert manager.get_tenant_data(tenant.id) is not None
        
        # Execute erasure request
        erasure_result = manager.delete_tenant(tenant.id)
        assert erasure_result["success"] is True
        
        # Verify data is deleted
        assert manager.get_tenant_data(tenant.id) is None
        
        # Verify related data is also deleted
        models = manager.get_tenant_models(tenant.id)
        assert len(models) == 0

    def test_data_portability(self):
        """Test data portability right"""
        manager = TenantManager()
        
        # Create tenant with test data
        tenant = manager.create_tenant({
            "name": "Portable Corp",
            "email": "port@portable.com"
        })
        
        # Add some model data
        manager.register_model({
            "tenant_id": tenant.id,
            "name": "test-model",
            "type": "classification"
        })
        
        # Export all tenant data
        export_data = manager.export_tenant_data(tenant.id)
        
        # Verify export contains all data
        assert "tenant_info" in export_data
        assert "models" in export_data
        assert "audit_logs" in export_data
        assert export_data["tenant_info"]["name"] == "Portable Corp"
        assert len(export_data["models"]) == 1

    def test_consent_management(self):
        """Test consent management and tracking"""
        consent_manager = ConsentManager()
        
        # Record consent
        consent_record = consent_manager.record_consent({
            "user_id": "user123",
            "purpose": "data_processing",
            "consent_given": True,
            "timestamp": datetime.now()
        })
        
        assert consent_record["id"] is not None
        assert consent_record["consent_given"] is True
        
        # Verify consent can be checked
        has_consent = consent_manager.check_consent("user123", "data_processing")
        assert has_consent is True
        
        # Withdraw consent
        withdrawal = consent_manager.withdraw_consent("user123", "data_processing")
        assert withdrawal["success"] is True
        
        # Verify consent is withdrawn
        has_consent = consent_manager.check_consent("user123", "data_processing")
        assert has_consent is False

    def test_audit_logging(self):
        """Test comprehensive audit logging for compliance"""
        audit_logger = AuditLogger()
        
        # Log data access
        audit_logger.log_data_access({
            "user_id": "admin123",
            "tenant_id": "tenant456",
            "action": "read_tenant_data",
            "resource": "tenant_models",
            "timestamp": datetime.now(),
            "ip_address": "192.168.1.100"
        })
        
        # Verify log entry
        recent_logs = audit_logger.get_recent_logs(limit=10)
        assert len(recent_logs) > 0
        
        log_entry = recent_logs[0]
        assert log_entry["user_id"] == "admin123"
        assert log_entry["action"] == "read_tenant_data"
        assert "timestamp" in log_entry
        
        # Test log integrity
        is_valid = audit_logger.verify_log_integrity(log_entry["id"])
        assert is_valid is True
```

## Test Configuration

### Pytest Configuration

**pytest.ini:**
```ini
[tool:pytest]
minversion = 6.0
addopts = 
    -ra
    --strict-markers
    --strict-config
    --cov=app
    --cov-report=term-missing
    --cov-report=html
    --cov-report=xml
    --cov-fail-under=80
testpaths = tests
python_files = test_*.py
python_classes = Test*
python_functions = test_*
markers =
    unit: Unit tests
    integration: Integration tests
    api: API tests
    security: Security tests
    performance: Performance tests
    compliance: Compliance tests
    slow: Slow running tests
    asyncio: Async tests
```

**conftest.py:**
```python
# tests/conftest.py
import pytest
import asyncio
import os
from typing import AsyncGenerator
from httpx import AsyncClient
from unittest.mock import Mock

@pytest.fixture(scope="session")
def event_loop():
    """Create event loop for async tests"""
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()

@pytest.fixture
async def async_client() -> AsyncGenerator[AsyncClient, None]:
    """Create async HTTP client for API testing"""
    async with AsyncClient(base_url="http://localhost:8000") as client:
        yield client

@pytest.fixture
def mock_fhe_worker():
    """Mock FHE worker for testing"""
    worker = Mock()
    worker.encrypt_vector.return_value = "mock_encrypted_data"
    worker.decrypt_vector.return_value = [1.0, 2.0, 3.0]
    worker.add_encrypted_vectors.return_value = "mock_addition_result"
    return worker

@pytest.fixture
def sample_tenant_data():
    """Sample tenant data for testing"""
    return {
        "name": "Test Corp",
        "domain": "test.com",
        "compliance_level": "gdpr",
        "email": "test@test.com"
    }

@pytest.fixture
def sample_model_data():
    """Sample model data for testing"""
    return {
        "name": "test-classifier",
        "type": "classification",
        "framework": "pytorch",
        "version": "1.0.0",
        "encrypted": True
    }

@pytest.fixture(autouse=True)
def setup_test_environment():
    """Setup test environment"""
    # Set test environment variables
    os.environ["ENVIRONMENT"] = "test"
    os.environ["DATABASE_URL"] = "postgresql://test:test@localhost:5432/test_db"
    os.environ["REDIS_URL"] = "redis://localhost:6379/1"
    
    yield
    
    # Cleanup after tests
    # Reset environment variables if needed
```

### Environment-Specific Tests

**Development Tests:**
```bash
# Run with development settings
ENVIRONMENT=development pytest tests/ -v

# Include integration tests
pytest tests/integration/ -v

# Run with debug logging
LOG_LEVEL=DEBUG pytest tests/ -v -s
```

**Staging Tests:**
```bash
# Run full test suite against staging environment
STAGING_URL=https://staging-api.marketpulse.ai pytest tests/ -v

# Include performance tests
pytest tests/performance/ -v

# Security validation
pytest tests/security/ -v
```

**Production Smoke Tests:**
```bash
# Minimal smoke tests for production
pytest tests/api/ -v -k "test_health_endpoint"
pytest tests/ -v -k "smoke" --maxfail=5
```

## Continuous Testing

### GitHub Actions Integration

**.github/workflows/test.yml:**
```yaml
name: Test Suite

on:
  push:
    branches: [main, develop]
  pull_request:
    branches: [main]

jobs:
  unit-tests:
    runs-on: ubuntu-latest
    strategy:
      matrix:
        service: [control-plane, fhe-cluster, federated-orch]
    
    steps:
    - uses: actions/checkout@v3
    
    - name: Set up Python
      uses: actions/setup-python@v4
      with:
        python-version: '3.11'
    
    - name: Install dependencies
      run: |
        uv pip install -r requirements.txt
        uv pip install -r requirements-dev.txt
    
    - name: Run unit tests
      run: |
        cd services/${{ matrix.service }}
        pytest tests/unit/ -v --cov=app --cov-report=xml
    
    - name: Upload coverage
      uses: codecov/codecov-action@v3
      with:
        file: ./services/${{ matrix.service }}/coverage.xml

  integration-tests:
    runs-on: ubuntu-latest
    needs: unit-tests
    
    services:
      postgres:
        image: postgres:15
        env:
          POSTGRES_PASSWORD: test
          POSTGRES_DB: test_db
        options: >-
          --health-cmd pg_isready
          --health-interval 10s
          --health-timeout 5s
          --health-retries 5
      
      redis:
        image: redis:7-alpine
        options: >-
          --health-cmd "redis-cli ping"
          --health-interval 10s
          --health-timeout 5s
          --health-retries 5
    
    steps:
    - uses: actions/checkout@v3
    
    - name: Set up Python
      uses: actions/setup-python@v4
      with:
        python-version: '3.11'
    
    - name: Run integration tests
      run: |
        pytest tests/integration/ -v

  security-tests:
    runs-on: ubuntu-latest
    
    steps:
    - uses: actions/checkout@v3
    
    - name: Run security scan
      run: |
        uv pip install bandit safety
        bandit -r services/ -f json -o security-report.json
        safety check --json --output safety-report.json
    
    - name: Upload security reports
      uses: actions/upload-artifact@v3
      with:
        name: security-reports
        path: |
          security-report.json
          safety-report.json
```

### Test Automation Scripts

**run-all-tests.sh:**
```bash
#!/bin/bash
set -e

echo "🚀 Starting TrustAI AI Platform Test Suite"

# Pre-flight checks
echo "🔍 Running pre-flight checks..."
make check-env

# Unit tests
echo "🧪 Running unit tests..."
make test-unit

# Integration tests
echo "🔗 Running integration tests..."
make test-integration

# API tests
echo "🌐 Running API tests..."
make test-api

# Security tests
echo "🔒 Running security tests..."
make test-security

# Performance tests (optional, can be skipped)
if [ "$1" = "--performance" ]; then
    echo "⚡ Running performance tests..."
    make test-performance
fi

# Compliance tests
echo "📋 Running compliance tests..."
make test-compliance

# Generate coverage report
echo "📊 Generating coverage report..."
make test-coverage-report

echo "✅ All tests completed successfully!"
```

**test-performance.sh:**
```bash
#!/bin/bash
set -e

echo "⚡ Running Performance Tests"

# Load testing with locust
echo "📈 Running load tests..."
locust -f tests/performance/test_load.py \
  --host=http://localhost:8000 \
  --headless \
  -u 10 \
  -r 2 \
  -t 300s \
  --logfile=performance/load-test.log

# Benchmark tests
echo "⏱️ Running benchmark tests..."
pytest tests/performance/test_benchmark.py -v

# Memory profiling
echo "🧠 Running memory profiling..."
python -m pytest tests/performance/test_memory.py -v --profile

echo "✅ Performance tests completed!"
```

## Test Reporting

### Coverage Reports

```bash
# Generate comprehensive coverage report
make test-coverage-report

# View HTML coverage report
open coverage/html/index.html

# Upload to codecov
make upload-coverage
```

### Test Result Reports

```bash
# Generate test report in JUnit format
pytest tests/ --junitxml=test-results.xml

# Generate HTML test report
pytest tests/ --html=test-report.html --self-contained-html

# Generate JSON test report
pytest tests/ --json-report --json-report-file=test-results.json
```

### CI/CD Integration

- **GitHub Actions**: Automatic test execution on push/PR
- **Quality Gates**: Minimum 80% code coverage required
- **Performance Regression**: Alert on >10% performance degradation
- **Security Scanning**: Automated vulnerability detection

## Best Practices

### Test Organization

1. **Test Naming**: Use descriptive test names that explain what is being tested
2. **Test Independence**: Each test should be independent and not rely on other tests
3. **Test Data**: Use factories or fixtures for consistent test data
4. **Assertions**: Use specific assertions that provide clear failure messages
5. **Test Isolation**: Ensure tests don't affect each other

### Performance Considerations

1. **Parallel Execution**: Use pytest-xdist for parallel test execution
2. **Test Data Management**: Use in-memory databases for faster tests
3. **Mock External Services**: Mock slow or unreliable external dependencies
4. **Selective Test Running**: Run only relevant tests during development

### Maintenance

1. **Regular Updates**: Keep test dependencies up to date
2. **Test Cleanup**: Remove or update outdated tests
3. **Documentation**: Keep test documentation current
4. **Review Process**: Include test reviews in code review process

---

For more detailed information about specific test implementations, see the individual test files in each service directory.
