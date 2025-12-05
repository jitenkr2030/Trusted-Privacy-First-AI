"""
TrustAI Python SDK - Main Client

This module provides the main TrustAIClient class for interacting with
the TrustAI privacy-first AI platform.
"""

import asyncio
import base64
import json
import logging
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Union
from pathlib import Path

import aiohttp
import jwt
from pydantic import ValidationError

from .models import ModelManager
from .inference import InferenceEngine
from .federated import FederatedLearning
from .crypto import CryptoUtils
from .audit import AuditLogger
from .exceptions import (
    TrustAIError,
    AuthenticationError,
    ModelNotFoundError,
    InferenceError,
    FederatedLearningError,
    CryptoError,
)
from .config import ClientConfig

logger = logging.getLogger(__name__)


class TrustAIClient:
    """
    Main client for interacting with the TrustAI platform.
    
    This client provides access to all platform services including:
    - Model management and deployment
    - Encrypted inference with FHE
    - Federated learning coordination
    - Zero-knowledge proof generation
    - Audit logging and compliance
    """
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        jwt_token: Optional[str] = None,
        endpoint: str = "https://api.trustai.ai",
        config: Optional[ClientConfig] = None,
        session: Optional[aiohttp.ClientSession] = None,
    ):
        """
        Initialize the TrustAI client.
        
        Args:
            api_key: API key for authentication
            jwt_token: Pre-generated JWT token
            endpoint: API endpoint URL
            config: Client configuration
            session: AsyncHTTP session for HTTP requests
        """
        self.config = config or ClientConfig()
        self.endpoint = endpoint.rstrip("/")
        self.session = session or aiohttp.ClientSession()
        
        # Initialize authentication
        self._api_key = api_key
        self._jwt_token = jwt_token
        self._token_expiry = None
        
        # Initialize component managers
        self.models = ModelManager(self)
        self.inference = InferenceEngine(self)
        self.federated = FederatedLearning(self)
        self.crypto = CryptoUtils(self)
        self.audit = AuditLogger(self)
        
        # Initialize component clients
        self._init_sub_clients()
        
        logger.info(f"TrustAI client initialized for endpoint: {self.endpoint}")
    
    def _init_sub_clients(self):
        """Initialize component-specific clients."""
        # Component clients will be initialized with references to this main client
        pass
    
    async def authenticate(self) -> str:
        """
        Authenticate with the platform and get JWT token.
        
        Returns:
            JWT token for API authentication
            
        Raises:
            AuthenticationError: If authentication fails
        """
        if self._jwt_token and self._token_expiry and datetime.utcnow() < self._token_expiry:
            return self._jwt_token
        
        if not self._api_key:
            raise AuthenticationError("No API key or JWT token provided")
        
        try:
            auth_data = {
                "api_key": self._api_key,
                "client_info": {
                    "sdk_version": "1.0.0",
                    "platform": "python",
                    "user_agent": f"trustai-sdk-python/1.0.0"
                }
            }
            
            async with self.session.post(
                f"{self.endpoint}/v1/auth/token",
                json=auth_data,
                headers={"Content-Type": "application/json"}
            ) as response:
                if response.status != 200:
                    error_text = await response.text()
                    raise AuthenticationError(f"Authentication failed: {error_text}")
                
                auth_response = await response.json()
                
                self._jwt_token = auth_response["access_token"]
                
                # Calculate token expiry
                expires_in = auth_response.get("expires_in", 3600)
                self._token_expiry = datetime.utcnow() + timedelta(seconds=expires_in)
                
                logger.info("Successfully authenticated with TrustAI platform")
                return self._jwt_token
                
        except aiohttp.ClientError as e:
            raise AuthenticationError(f"Network error during authentication: {e}")
        except Exception as e:
            raise AuthenticationError(f"Authentication error: {e}")
    
    async def _get_auth_headers(self) -> Dict[str, str]:
        """Get authentication headers for API requests."""
        token = await self.authenticate()
        return {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "trustai-sdk-python/1.0.0"
        }
    
    async def _make_request(
        self,
        method: str,
        endpoint: str,
        data: Optional[Dict[str, Any]] = None,
        files: Optional[Dict[str, Any]] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Make authenticated HTTP request to the platform.
        
        Args:
            method: HTTP method (GET, POST, PUT, DELETE)
            endpoint: API endpoint path
            data: Request data
            files: Files to upload
            **kwargs: Additional arguments for aiohttp request
            
        Returns:
            JSON response data
            
        Raises:
            TrustAIError: For API errors
        """
        headers = await self._get_auth_headers()
        
        url = f"{self.endpoint}{endpoint}"
        
        try:
            if files:
                # Multi-part request for file uploads
                form_data = aiohttp.FormData()
                if data:
                    for key, value in data.items():
                        form_data.add_field(key, str(value))
                
                for key, file_path in files.items():
                    if isinstance(file_path, (str, Path)):
                        with open(file_path, 'rb') as f:
                            form_data.add_field(key, f, filename=Path(file_path).name)
                    else:
                        form_data.add_field(key, file_path)
                
                headers.pop("Content-Type", None)  # Let aiohttp set multipart boundary
                
                async with self.session.request(
                    method, url, data=form_data, headers=headers, **kwargs
                ) as response:
                    return await self._handle_response(response)
            else:
                # JSON request
                async with self.session.request(
                    method, url, json=data, headers=headers, **kwargs
                ) as response:
                    return await self._handle_response(response)
                    
        except aiohttp.ClientError as e:
            raise TrustAIError(f"Network error: {e}")
        except Exception as e:
            raise TrustAIError(f"Request failed: {e}")
    
    async def _handle_response(self, response: aiohttp.ClientResponse) -> Dict[str, Any]:
        """Handle HTTP response and errors."""
        try:
            response_data = await response.json()
        except Exception:
            response_data = {"error": await response.text()}
        
        if response.status >= 400:
            error_msg = response_data.get("error", response_data.get("detail", "Unknown error"))
            error_type = response_data.get("error_type", "APIError")
            
            if response.status == 401:
                raise AuthenticationError(error_msg)
            elif response.status == 404:
                raise ModelNotFoundError(error_msg)
            else:
                raise TrustAIError(f"{error_type}: {error_msg}")
        
        return response_data
    
    async def health_check(self) -> Dict[str, Any]:
        """
        Check platform health status.
        
        Returns:
            Health status information
        """
        logger.info("Checking platform health")
        
        try:
            async with self.session.get(f"{self.endpoint}/health") as response:
                if response.status == 200:
                    health_data = await response.json()
                    logger.info("Platform is healthy")
                    return health_data
                else:
                    raise TrustAIError(f"Health check failed: {response.status}")
                    
        except aiohttp.ClientError as e:
            raise TrustAIError(f"Health check network error: {e}")
    
    async def get_platform_info(self) -> Dict[str, Any]:
        """
        Get platform information and capabilities.
        
        Returns:
            Platform information
        """
        return await self._make_request("GET", "/v1/platform/info")
    
    async def get_usage_metrics(self) -> Dict[str, Any]:
        """
        Get usage metrics for the authenticated tenant.
        
        Returns:
            Usage metrics and quotas
        """
        return await self._make_request("GET", "/v1/usage/metrics")
    
    async def close(self):
        """Close the HTTP session."""
        if self.session:
            await self.session.close()
            logger.info("TrustAI client session closed")
    
    async def __aenter__(self):
        """Async context manager entry."""
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.close()
    
    # Convenience methods for common operations
    
    async def quick_inference(
        self,
        model_id: str,
        data: Union[Dict[str, Any], List[float], np.ndarray],
        encryption: str = "clear"
    ) -> Dict[str, Any]:
        """
        Perform a quick inference with automatic encryption/decryption.
        
        Args:
            model_id: Model to use for inference
            data: Input data
            encryption: Encryption method ("clear", "fhe", "tee")
            
        Returns:
            Inference results
        """
        if encryption == "fhe":
            # Encrypt data for FHE inference
            encrypted_data = await self.crypto.encrypt_for_fhe(data)
            result = await self.inference.fhe_inference(model_id, encrypted_data)
            return await self.crypto.decrypt_fhe_result(result)
        elif encryption == "tee":
            # Encrypt data for TEE inference
            encrypted_data = await self.crypto.encrypt_for_tee(data)
            result = await self.inference.tee_inference(model_id, encrypted_data)
            return await self.crypto.decrypt_tee_result(result)
        else:
            # Clear text inference
            return await self.inference.clear_inference(model_id, data)
    
    async def federated_demo(
        self,
        model_type: str = "simple_classifier",
        num_rounds: int = 5,
        num_clients: int = 3
    ) -> Dict[str, Any]:
        """
        Run a demonstration federated learning experiment.
        
        Args:
            model_type: Type of model to train
            num_rounds: Number of federated rounds
            num_clients: Number of simulated clients
            
        Returns:
            Federated learning results
        """
        logger.info(f"Starting federated learning demo: {model_type}")
        
        # Create consortium
        consortium_data = {
            "name": f"Demo Consortium {int(time.time())}",
            "model_type": model_type,
            "min_clients": 2,
            "max_clients": num_clients,
            "privacy_budget": 10.0
        }
        
        consortium = await self.federated.create_consortium(consortium_data)
        
        # Register clients (simulated)
        client_ids = []
        for i in range(num_clients):
            client_data = {
                "tenant_id": f"demo-client-{i}",
                "capabilities": {
                    "data_size": 1000,
                    "model_type": model_type
                },
                "training_data_size": 1000
            }
            client_id = await self.federated.register_client(client_data)
            client_ids.append(client_id)
        
        # Run federated rounds
        results = []
        for round_num in range(1, num_rounds + 1):
            round_data = {
                "consortium_id": consortium["consortium_id"],
                "round_number": round_num
            }
            
            round_result = await self.federated.start_round(round_data)
            results.append(round_result)
            
            logger.info(f"Completed federated round {round_num}/{num_rounds}")
            
            # Simulate training time
            await asyncio.sleep(2)
        
        return {
            "consortium": consortium,
            "client_count": len(client_ids),
            "rounds_completed": num_rounds,
            "results": results
        }
    
    async def generate_compliance_report(
        self,
        start_date: datetime,
        end_date: datetime,
        compliance_framework: str = "GDPR"
    ) -> Dict[str, Any]:
        """
        Generate compliance report for the specified time period.
        
        Args:
            start_date: Report start date
            end_date: Report end date
            compliance_framework: Compliance framework (GDPR, HIPAA, SOC2)
            
        Returns:
            Compliance report
        """
        logger.info(f"Generating {compliance_framework} compliance report")
        
        report_data = {
            "framework": compliance_framework,
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "request_id": f"report_{int(time.time())}"
        }
        
        return await self._make_request("POST", "/v1/compliance/report", report_data)
    
    # Context managers for resource management
    
    @property
    def models(self) -> ModelManager:
        """Model management interface."""
        return self._models
    
    @models.setter
    def models(self, value: ModelManager):
        self._models = value
    
    @property
    def inference(self) -> InferenceEngine:
        """Inference engine interface."""
        return self._inference
    
    @inference.setter
    def inference(self, value: InferenceEngine):
        self._inference = value
    
    @property
    def federated(self) -> FederatedLearning:
        """Federated learning interface."""
        return self._federated
    
    @federated.setter
    def federated(self, value: FederatedLearning):
        self._federated = value
    
    @property
    def crypto(self) -> CryptoUtils:
        """Cryptographic utilities interface."""
        return self._crypto
    
    @crypto.setter
    def crypto(self, value: CryptoUtils):
        self._crypto = value
    
    @property
    def audit(self) -> AuditLogger:
        """Audit logging interface."""
        return self._audit
    
    @audit.setter
    def audit(self, value: AuditLogger):
        self._audit = value
