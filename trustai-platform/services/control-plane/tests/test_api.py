"""Test cases for control plane API endpoints"""

import pytest
import json
from fastapi.testclient import TestClient
from unittest.mock import Mock, patch
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Import the FastAPI app
from main import app

# Test database setup
SQLITE_DATABASE_URL = "sqlite:///./test.db"
engine = create_engine(SQLITE_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

@pytest.fixture
def db():
    """Create test database"""
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()

@pytest.fixture
def client():
    """Create test client"""
    with TestClient(app) as c:
        yield c

@pytest.fixture
def mock_verify_token():
    """Mock token verification"""
    with patch('main.verify_token') as mock:
        mock.return_value = {
            "tenant_id": "test-tenant-123",
            "role": "admin"
        }
        yield mock

class TestHealthEndpoint:
    """Test health check endpoint"""
    
    def test_health_check(self, client):
        """Test health endpoint returns correct status"""
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "timestamp" in data
        assert "version" in data

class TestTenantEndpoints:
    """Test tenant management endpoints"""
    
    def test_create_tenant_success(self, client, mock_verify_token):
        """Test successful tenant creation"""
        tenant_data = {
            "name": "Test Company",
            "admin_email": "admin@test.com",
            "subscription_tier": "enterprise"
        }
        
        response = client.post(
            "/v1/tenants",
            json=tenant_data,
            headers={"Authorization": "Bearer test-token"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == tenant_data["name"]
        assert data["admin_email"] == tenant_data["admin_email"]
        assert data["tenant_id"] is not None
    
    def test_create_tenant_duplicate_email(self, client, mock_verify_token, db):
        """Test tenant creation with duplicate email"""
        # Create first tenant
        tenant_data = {
            "name": "First Company",
            "admin_email": "duplicate@test.com",
            "subscription_tier": "basic"
        }
        
        client.post(
            "/v1/tenants",
            json=tenant_data,
            headers={"Authorization": "Bearer test-token"}
        )
        
        # Try to create second tenant with same email
        duplicate_data = {
            "name": "Second Company",
            "admin_email": "duplicate@test.com",
            "subscription_tier": "enterprise"
        }
        
        response = client.post(
            "/v1/tenants",
            json=duplicate_data,
            headers={"Authorization": "Bearer test-token"}
        )
        
        assert response.status_code == 400
        assert "already exists" in response.json()["detail"]
    
    def test_get_tenant_success(self, client, mock_verify_token, db):
        """Test successful tenant retrieval"""
        # Create tenant first
        tenant_data = {
            "name": "Test Company",
            "admin_email": "test@example.com",
            "subscription_tier": "basic"
        }
        
        create_response = client.post(
            "/v1/tenants",
            json=tenant_data,
            headers={"Authorization": "Bearer test-token"}
        )
        tenant_id = create_response.json()["tenant_id"]
        
        # Retrieve tenant
        response = client.get(
            f"/v1/tenants/{tenant_id}",
            headers={"Authorization": "Bearer test-token"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["tenant_id"] == tenant_id
        assert data["name"] == tenant_data["name"]
    
    def test_get_tenant_not_found(self, client, mock_verify_token):
        """Test retrieval of non-existent tenant"""
        response = client.get(
            "/v1/tenants/non-existent-id",
            headers={"Authorization": "Bearer test-token"}
        )
        
        assert response.status_code == 404
        assert "not found" in response.json()["detail"]

class TestModelEndpoints:
    """Test model management endpoints"""
    
    @patch('main.s3_client')
    @patch('main.hashlib.sha256')
    def test_upload_model_success(self, mock_hash, mock_s3, client, mock_verify_token):
        """Test successful model upload"""
        # Mock file content and hash
        test_content = b"test model data"
        mock_hash.return_value.hexdigest.return_value = "abc123"
        mock_s3.put_object.return_value = {}
        
        # Create test file
        test_file = {
            "file": ("test_model.pt", test_content, "application/octet-stream")
        }
        model_metadata = {
            "model_name": "test-model",
            "model_type": "pytorch",
            "framework": "pytorch",
            "input_shape": [1, 784],
            "output_shape": [10]
        }
        
        response = client.post(
            "/v1/models/upload",
            files=test_file,
            data={"model_metadata": json.dumps(model_metadata)},
            headers={"Authorization": "Bearer test-token"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["model_id"] is not None
        assert data["model_hash"] == "abc123"
        assert data["attestation_required"] is True

class TestInferenceEndpoints:
    """Test inference endpoints"""
    
    def test_encrypted_inference_fhe(self, client):
        """Test encrypted inference with FHE"""
        inference_data = {
            "model_id": "test-model-123",
            "encrypted_data": "base64_encrypted_data",
            "encryption_scheme": "fhe",
            "client_context": {"source": "test"}
        }
        
        with patch('main.route_to_fhe_cluster') as mock_route:
            mock_route.return_value = {
                "status": "routed_to_fhe_cluster",
                "worker_id": "fhe-worker-001"
            }
            
            response = client.post(
                "/v1/inference/encrypted",
                json=inference_data
            )
            
            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "routed_to_fhe_cluster"
    
    def test_encrypted_inference_unsupported_scheme(self, client):
        """Test inference with unsupported encryption scheme"""
        inference_data = {
            "model_id": "test-model-123",
            "encrypted_data": "base64_encrypted_data",
            "encryption_scheme": "unsupported",
            "client_context": {}
        }
        
        response = client.post(
            "/v1/inference/encrypted",
            json=inference_data
        )
        
        assert response.status_code == 400
        assert "Unsupported encryption scheme" in response.json()["detail"]

class TestAuditEndpoints:
    """Test audit logging endpoints"""
    
    def test_log_audit_event_success(self, client, mock_verify_token):
        """Test successful audit event logging"""
        audit_data = {
            "tenant_id": "test-tenant-123",
            "action": "model_upload",
            "resource_type": "model",
            "resource_id": "model-123",
            "metadata": {"size": 1024}
        }
        
        response = client.post(
            "/v1/audit/log",
            json=audit_data,
            headers={"Authorization": "Bearer test-token"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "logged"

class TestSecurity:
    """Test security features"""
    
    def test_authentication_required(self, client):
        """Test that authentication is required"""
        response = client.get("/v1/tenants/test-id")
        assert response.status_code == 401
    
    def test_invalid_token_format(self, client):
        """Test invalid token format rejection"""
        headers = {"Authorization": "Invalid token"}
        response = client.get("/v1/tenants/test-id", headers=headers)
        assert response.status_code == 401
    
    def test_cors_headers(self, client):
        """Test CORS headers are present"""
        response = client.options("/health")
        assert "access-control-allow-origin" in response.headers