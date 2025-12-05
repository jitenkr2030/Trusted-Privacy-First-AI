"""
TrustAI Python SDK

A comprehensive Python client for the TrustAI privacy-first AI platform.

Features:
- Secure API communication with JWT authentication
- Homomorphic encryption support
- Federated learning coordination
- Zero-knowledge proof generation
- Model management and deployment
- Audit trail and compliance features

Usage:
    from trustai import TrustAIClient
    
    # Initialize client
    client = TrustAIClient(
        api_key="your-api-key",
        endpoint="https://api.trustai.ai"
    )
    
    # Upload and register a model
    model_id = client.models.upload("path/to/model.pkl")
    
    # Perform encrypted inference
    result = client.inference.encrypted_inference(
        model_id=model_id,
        encrypted_data=encrypted_input
    )
"""

__version__ = "1.0.0"
__author__ = "TrustAI Platform Team"
__email__ = "platform@trustai.ai"

from .client import TrustAIClient
from .models import ModelManager
from .inference import InferenceEngine
from .federated import FederatedLearning
from .crypto import CryptoUtils
from .audit import AuditLogger

__all__ = [
    "TrustAIClient",
    "ModelManager",
    "InferenceEngine",
    "FederatedLearning",
    "CryptoUtils",
    "AuditLogger",
]
