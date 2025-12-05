#!/usr/bin/env python3
"""
TrustAI Federated Learning Orchestrator
Coordinates federated learning rounds across distributed clients
"""

import asyncio
import hashlib
import json
import logging
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple, Any, Set
from dataclasses import dataclass, asdict
from enum import Enum
import uuid

import structlog
from fastapi import FastAPI, HTTPException, BackgroundTasks
from pydantic import BaseModel, Field
import numpy as np
import redis
from sqlalchemy import create_engine, Column, String, DateTime, JSON, Integer, Float, Boolean
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
import docker

# Flower framework (mock for demonstration)
try:
    import flwr as fl
    from flwr.server import ServerConfig
    from flwr.common import Parameters, EvaluateIns, EvaluateRes, FitIns, FitRes
    from flwr.common import GetParametersIns, GetParametersRes
    FLOWER_AVAILABLE = True
except ImportError:
    FLOWER_AVAILABLE = False
    print("Warning: Flower framework not available, using mock implementation")

# Configure structured logging
structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="ISO"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
        structlog.processors.JSONRenderer()
    ],
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
    cache_logger_on_first_use=True,
)

logger = structlog.get_logger()

# Database setup
DATABASE_URL = "sqlite:///./federated_orch.db"
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# Redis setup
redis_client = redis.Redis(host='localhost', port=6379, db=1, decode_responses=True)

# Application setup
app = FastAPI(
    title="TrustAI Federated Learning Orchestrator",
    description="Coordinate federated learning across distributed clients",
    version="1.0.0"
)

# Enums
class RoundStatus(str, Enum):
    PENDING = "pending"
    TRAINING = "training"
    AGGREGATING = "aggregating"
    COMPLETED = "completed"
    FAILED = "failed"

class ClientStatus(str, Enum):
    AVAILABLE = "available"
    TRAINING = "training"
    BUSY = "busy"
    OFFLINE = "offline"

# Database Models
class FederatedConsortium(Base):
    __tablename__ = "federated_consortiums"
    
    consortium_id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String(255), nullable=False)
    owner_tenant_id = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    model_type = Column(String(100), nullable=False)
    min_clients = Column(Integer, default=2)
    max_clients = Column(Integer, default=100)
    privacy_budget = Column(Float, default=1.0)
    is_active = Column(Boolean, default=True)
    config = Column(JSON, default={})

class FederatedRound(Base):
    __tablename__ = "federated_rounds"
    
    round_id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    consortium_id = Column(String, nullable=False)
    round_number = Column(Integer, nullable=False)
    status = Column(String(50), default=RoundStatus.PENDING.value)
    created_at = Column(DateTime, default=datetime.utcnow)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    global_model_hash = Column(String(64), nullable=True)
    aggregation_method = Column(String(100), default="federated_averaging")
    selected_clients = Column(JSON, default=[])
    participating_clients = Column(JSON, default=[])
    results = Column(JSON, default={})

class FederatedClient(Base):
    __tablename__ = "federated_clients"
    
    client_id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id = Column(String, nullable=False)
    status = Column(String(50), default=ClientStatus.AVAILABLE.value)
    last_seen = Column(DateTime, default=datetime.utcnow)
    capabilities = Column(JSON, default={})
    training_data_size = Column(Integer, default=0)
    model_update = Column(String, nullable=True)  # Base64 encoded model parameters
    performance_metrics = Column(JSON, default={})
    attestation_data = Column(JSON, default={})

class PrivacyBudget(Base):
    __tablename__ = "privacy_budgets"
    
    budget_id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    consortium_id = Column(String, nullable=False)
    total_epsilon = Column(Float, default=1.0)
    used_epsilon = Column(Float, default=0.0)
    delta = Column(Float, default=1e-5)
    last_updated = Column(DateTime, default=datetime.utcnow)

# Pydantic Models
class ConsortiumCreate(BaseModel):
    name: str
    model_type: str = "neural_network"
    min_clients: int = 2
    max_clients: int = 100
    privacy_budget: float = 1.0
    config: Dict[str, Any] = {}

class ClientRegister(BaseModel):
    tenant_id: str
    capabilities: Dict[str, Any] = {}
    training_data_size: int = 0
    attestation_data: Dict[str, Any] = {}

class RoundStart(BaseModel):
    consortium_id: str
    round_number: int
    aggregation_method: str = "federated_averaging"
    min_participants: Optional[int] = None
    max_participants: Optional[int] = None

class ModelUpdate(BaseModel):
    round_id: str
    client_id: str
    model_parameters: str  # Base64 encoded parameters
    training_metrics: Dict[str, float]
    data_processed: int
    privacy_noise: Optional[Dict[str, Any]] = None

# Global components
docker_client = docker.from_env()

class FederatedOrchestrator:
    """Main federated learning orchestrator"""
    
    def __init__(self):
        self.active_rounds: Dict[str, FederatedRound] = {}
        self.client_selector = ClientSelector()
        self.privacy_accountant = PrivacyAccountant()
        self.secure_aggregator = SecureAggregator()
    
    async def create_consortium(self, tenant_id: str, consortium_data: ConsortiumCreate) -> str:
        """Create a new federated learning consortium"""
        
        consortium = FederatedConsortium(
            name=consortium_data.name,
            owner_tenant_id=tenant_id,
            model_type=consortium_data.model_type,
            min_clients=consortium_data.min_clients,
            max_clients=consortium_data.max_clients,
            privacy_budget=consortium_data.privacy_budget,
            config=consortium_data.config
        )
        
        db = SessionLocal()
        try:
            db.add(consortium)
            db.commit()
            db.refresh(consortium)
            
            # Initialize privacy budget
            privacy_budget = PrivacyBudget(
                consortium_id=consortium.consortium_id,
                total_epsilon=consortium_data.privacy_budget,
                used_epsilon=0.0
            )
            db.add(privacy_budget)
            db.commit()
            
            logger.info(
                "Consortium created",
                consortium_id=consortium.consortium_id,
                owner_tenant_id=tenant_id
            )
            
            return consortium.consortium_id
            
        finally:
            db.close()
    
    async def start_round(self, round_data: RoundStart) -> str:
        """Start a new federated learning round"""
        
        db = SessionLocal()
        try:
            # Get consortium
            consortium = db.query(FederatedConsortium).filter(
                FederatedConsortium.consortium_id == round_data.consortium_id
            ).first()
            
            if not consortium:
                raise HTTPException(status_code=404, detail="Consortium not found")
            
            # Check privacy budget
            privacy_budget = db.query(PrivacyBudget).filter(
                PrivacyBudget.consortium_id == round_data.consortium_id
            ).first()
            
            if privacy_budget and privacy_budget.used_epsilon >= privacy_budget.total_epsilon:
                raise HTTPException(
                    status_code=400,
                    detail="Privacy budget exhausted for this consortium"
                )
            
            # Create round record
            round_record = FederatedRound(
                consortium_id=round_data.consortium_id,
                round_number=round_data.round_number,
                status=RoundStatus.PENDING.value,
                aggregation_method=round_data.aggregation_method
            )
            
            db.add(round_record)
            db.commit()
            db.refresh(round_record)
            
            # Select clients
            selected_clients = await self.client_selector.select_clients(
                round_data.consortium_id,
                round_record.round_id,
                min_participants=round_data.min_participants or consortium.min_clients,
                max_participants=round_data.max_participants or consortium.max_clients
            )
            
            # Update round with selected clients
            round_record.selected_clients = [c.client_id for c in selected_clients]
            round_record.status = RoundStatus.TRAINING.value
            round_record.started_at = datetime.utcnow()
            
            db.commit()
            
            # Notify selected clients
            await self.notify_selected_clients(round_record, selected_clients)
            
            # Add to active rounds
            self.active_rounds[round_record.round_id] = round_record
            
            logger.info(
                "Federated round started",
                round_id=round_record.round_id,
                consortium_id=round_data.consortium_id,
                selected_clients=len(selected_clients)
            )
            
            return round_record.round_id
            
        finally:
            db.close()
    
    async def register_client(self, client_data: ClientRegister) -> str:
        """Register a new federated learning client"""
        
        client = FederatedClient(
            tenant_id=client_data.tenant_id,
            capabilities=client_data.capabilities,
            training_data_size=client_data.training_data_size,
            attestation_data=client_data.attestation_data
        )
        
        db = SessionLocal()
        try:
            db.add(client)
            db.commit()
            db.refresh(client)
            
            logger.info(
                "Client registered",
                client_id=client.client_id,
                tenant_id=client_data.tenant_id
            )
            
            return client.client_id
            
        finally:
            db.close()
    
    async def submit_model_update(self, update_data: ModelUpdate) -> Dict[str, Any]:
        """Submit model update from a client"""
        
        round_record = self.active_rounds.get(update_data.round_id)
        if not round_record:
            raise HTTPException(status_code=404, detail="Round not found or completed")
        
        if update_data.client_id not in round_record.selected_clients:
            raise HTTPException(status_code=403, detail="Client not selected for this round")
        
        db = SessionLocal()
        try:
            # Update client with model parameters
            client = db.query(FederatedClient).filter(
                FederatedClient.client_id == update_data.client_id
            ).first()
            
            client.model_update = update_data.model_parameters
            client.performance_metrics = update_data.training_metrics
            client.last_seen = datetime.utcnow()
            
            # Add to participating clients list if not already there
            participating = round_record.participating_clients or []
            if update_data.client_id not in participating:
                participating.append(update_data.client_id)
                round_record.participating_clients = participating
            
            db.commit()
            
            # Check if we have enough updates to proceed with aggregation
            required_min = len(round_record.selected_clients) // 2  # At least 50% participation
            if len(participating) >= required_min:
                await self.start_aggregation(round_record.round_id)
            
            logger.info(
                "Model update received",
                round_id=update_data.round_id,
                client_id=update_data.client_id,
                participating_count=len(participating)
            )
            
            return {
                "status": "received",
                "participating_clients": len(participating),
                "required_minimum": required_min
            }
            
        finally:
            db.close()
    
    async def start_aggregation(self, round_id: str):
        """Start model aggregation for a completed round"""
        
        round_record = self.active_rounds.get(round_id)
        if not round_record:
            return
        
        round_record.status = RoundStatus.AGGREGATING.value
        db = SessionLocal()
        try:
            db.commit()
            
            # Get all participating clients
            client_ids = round_record.participating_clients or []
            clients = db.query(FederatedClient).filter(
                FederatedClient.client_id.in_(client_ids)
            ).all()
            
            # Perform secure aggregation
            aggregated_model = await self.secure_aggregator.aggregate_updates(
                [c.model_update for c in clients if c.model_update]
            )
            
            # Calculate global model hash
            model_hash = hashlib.sha256(aggregated_model.encode()).hexdigest()
            
            # Update round with results
            round_record.status = RoundStatus.COMPLETED.value
            round_record.completed_at = datetime.utcnow()
            round_record.global_model_hash = model_hash
            round_record.results = {
                "aggregated_model": aggregated_model,
                "participating_clients": len(clients),
                "aggregation_method": round_record.aggregation_method,
                "privacy_accounting": await self.privacy_accountant.account_for_round(round_record.consortium_id)
            }
            
            # Update privacy budget usage
            privacy_budget = db.query(PrivacyBudget).filter(
                PrivacyBudget.consortium_id == round_record.consortium_id
            ).first()
            
            if privacy_budget:
                # Simplified epsilon accounting (in production, use advanced DP accounting)
                epsilon_used = 0.1  # Example: 0.1 epsilon per round
                privacy_budget.used_epsilon += epsilon_used
                privacy_budget.last_updated = datetime.utcnow()
            
            db.commit()
            
            # Remove from active rounds
            self.active_rounds.pop(round_id, None)
            
            # Notify all clients of completion
            await self.notify_aggregation_completion(round_record)
            
            logger.info(
                "Federated round completed",
                round_id=round_id,
                model_hash=model_hash,
                participating_clients=len(clients)
            )
            
        finally:
            db.close()
    
    async def notify_selected_clients(self, round_record: FederatedRound, selected_clients: List[FederatedClient]):
        """Notify selected clients to participate in the round"""
        
        # In production, this would send actual network requests to clients
        # For now, we just log the notification
        for client in selected_clients:
            notification = {
                "round_id": round_record.round_id,
                "consortium_id": round_record.consortium_id,
                "round_number": round_record.round_number,
                "deadline": (datetime.utcnow() + timedelta(minutes=30)).isoformat()
            }
            
            # Add to client notification queue
            redis_client.lpush(f"client_notifications:{client.client_id}", json.dumps(notification))
            
            logger.info(
                "Client notified for round",
                client_id=client.client_id,
                round_id=round_record.round_id
            )
    
    async def notify_aggregation_completion(self, round_record: FederatedRound):
        """Notify all clients that aggregation is complete"""
        
        # Notify all selected clients
        for client_id in round_record.selected_clients:
            notification = {
                "round_id": round_record.round_id,
                "status": "completed",
                "global_model_hash": round_record.global_model_hash,
                "results": round_record.results
            }
            
            redis_client.lpush(f"client_notifications:{client_id}", json.dumps(notification))

class ClientSelector:
    """Select clients for federated learning rounds"""
    
    async def select_clients(
        self,
        consortium_id: str,
        round_id: str,
        min_participants: int,
        max_participants: int
    ) -> List[FederatedClient]:
        """Select clients based on capabilities and availability"""
        
        db = SessionLocal()
        try:
            # Get available clients
            available_clients = db.query(FederatedClient).filter(
                FederatedClient.status == ClientStatus.AVAILABLE.value
            ).all()
            
            if len(available_clients) < min_participants:
                raise HTTPException(
                    status_code=400,
                    detail=f"Insufficient available clients: {len(available_clients)} < {min_participants}"
                )
            
            # Sort by capabilities (data size, performance metrics, etc.)
            # For simplicity, we'll use a basic selection strategy
            selected_clients = available_clients[:min(max_participants, len(available_clients))]
            
            # Update client status
            for client in selected_clients:
                client.status = ClientStatus.TRAINING.value
                client.last_seen = datetime.utcnow()
            
            db.commit()
            
            return selected_clients
            
        finally:
            db.close()

class PrivacyAccountant:
    """Differential privacy accounting for federated learning"""
    
    async def account_for_round(self, consortium_id: str) -> Dict[str, float]:
        """Calculate privacy accounting for a federated round"""
        
        db = SessionLocal()
        try:
            privacy_budget = db.query(PrivacyBudget).filter(
                PrivacyBudget.consortium_id == consortium_id
            ).first()
            
            if not privacy_budget:
                return {"epsilon_used": 0.0, "remaining_budget": float('inf')}
            
            # Simplified privacy accounting (in production, use advanced DP accounting)
            epsilon_used = 0.1  # Example per-round epsilon
            remaining_budget = max(0.0, privacy_budget.total_epsilon - privacy_budget.used_epsilon)
            
            return {
                "epsilon_used": epsilon_used,
                "total_epsilon": privacy_budget.total_epsilon,
                "used_epsilon": privacy_budget.used_epsilon,
                "remaining_budget": remaining_budget,
                "delta": privacy_budget.delta
            }
            
        finally:
            db.close()

class SecureAggregator:
    """Secure aggregation of model updates"""
    
    async def aggregate_updates(self, model_updates: List[str]) -> str:
        """Securely aggregate model updates using MPC/TEE"""
        
        if not model_updates:
            return ""
        
        # For demo purposes, we'll use a simple averaging approach
        # In production, this would use secure aggregation protocols
        
        # Parse model updates (simplified - assumes JSON format)
        parsed_updates = []
        for update in model_updates:
            try:
                parsed_updates.append(json.loads(update))
            except json.JSONDecodeError:
                # Fallback: treat as simple string
                parsed_updates.append({"data": update})
        
        # Perform aggregation (simplified)
        if len(parsed_updates) == 1:
            return model_updates[0]  # Single client case
        
        # Simple averaging for demo (in production, use secure averaging)
        aggregated = parsed_updates[0].copy()
        
        for update in parsed_updates[1:]:
            for key, value in update.items():
                if isinstance(value, (int, float)) and isinstance(aggregated.get(key), (int, float)):
                    aggregated[key] = (aggregated[key] + value) / 2.0
                else:
                    aggregated[key] = value  # Non-numeric values: take first
        
        return json.dumps(aggregated)

# Global orchestrator instance
orchestrator = FederatedOrchestrator()

# API Endpoints

@app.get("/health", tags=["health"])
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "service": "federated-orchestrator",
        "timestamp": datetime.utcnow().isoformat(),
        "flower_available": FLOWER_AVAILABLE,
        "active_rounds": len(orchestrator.active_rounds)
    }

@app.post("/v1/consortiums", tags=["consortiums"])
async def create_consortium(
    consortium_data: ConsortiumCreate,
    tenant_id: str = "demo-tenant"
):
    """Create a new federated learning consortium"""
    
    consortium_id = await orchestrator.create_consortium(tenant_id, consortium_data)
    
    return {
        "consortium_id": consortium_id,
        "status": "created",
        "message": "Consortium created successfully"
    }

@app.get("/v1/consortiums", tags=["consortiums"])
async def list_consortiums(
    tenant_id: str = "demo-tenant"
):
    """List federated learning consortia"""
    
    db = SessionLocal()
    try:
        consortia = db.query(FederatedConsortium).filter(
            FederatedConsortium.owner_tenant_id == tenant_id,
            FederatedConsortium.is_active == True
        ).all()
        
        return {
            "consortia": [
                {
                    "consortium_id": c.consortium_id,
                    "name": c.name,
                    "model_type": c.model_type,
                    "min_clients": c.min_clients,
                    "max_clients": c.max_clients,
                    "created_at": c.created_at.isoformat()
                }
                for c in consortia
            ]
        }
        
    finally:
        db.close()

@app.post("/v1/clients/register", tags=["clients"])
async def register_client(client_data: ClientRegister):
    """Register a new federated learning client"""
    
    client_id = await orchestrator.register_client(client_data)
    
    return {
        "client_id": client_id,
        "status": "registered",
        "message": "Client registered successfully"
    }

@app.post("/v1/rounds/start", tags=["rounds"])
async def start_round(round_data: RoundStart):
    """Start a new federated learning round"""
    
    round_id = await orchestrator.start_round(round_data)
    
    return {
        "round_id": round_id,
        "status": "started",
        "message": "Federated learning round started"
    }

@app.get("/v1/rounds/{round_id}", tags=["rounds"])
async def get_round_status(round_id: str):
    """Get status of a federated round"""
    
    round_record = orchestrator.active_rounds.get(round_id)
    if not round_record:
        # Try to get from database
        db = SessionLocal()
        try:
            round_record = db.query(FederatedRound).filter(
                FederatedRound.round_id == round_id
            ).first()
        finally:
            db.close()
    
    if not round_record:
        raise HTTPException(status_code=404, detail="Round not found")
    
    return {
        "round_id": round_record.round_id,
        "consortium_id": round_record.consortium_id,
        "round_number": round_record.round_number,
        "status": round_record.status,
        "created_at": round_record.created_at.isoformat(),
        "started_at": round_record.started_at.isoformat() if round_record.started_at else None,
        "completed_at": round_record.completed_at.isoformat() if round_record.completed_at else None,
        "selected_clients": round_record.selected_clients,
        "participating_clients": round_record.participating_clients,
        "global_model_hash": round_record.global_model_hash
    }

@app.post("/v1/updates/submit", tags=["updates"])
async def submit_model_update(update_data: ModelUpdate):
    """Submit model update from a client"""
    
    result = await orchestrator.submit_model_update(update_data)
    
    return {
        "status": result["status"],
        "participating_clients": result["participating_clients"],
        "required_minimum": result["required_minimum"]
    }

@app.get("/v1/clients", tags=["clients"])
async def list_clients(
    status: Optional[str] = None,
    tenant_id: Optional[str] = None
):
    """List registered clients"""
    
    db = SessionLocal()
    try:
        query = db.query(FederatedClient)
        
        if status:
            query = query.filter(FederatedClient.status == status)
        if tenant_id:
            query = query.filter(FederatedClient.tenant_id == tenant_id)
        
        clients = query.all()
        
        return {
            "clients": [
                {
                    "client_id": c.client_id,
                    "tenant_id": c.tenant_id,
                    "status": c.status,
                    "last_seen": c.last_seen.isoformat(),
                    "capabilities": c.capabilities,
                    "training_data_size": c.training_data_size
                }
                for c in clients
            ]
        }
        
    finally:
        db.close()

# Background Tasks

async def cleanup_stale_rounds():
    """Cleanup stale rounds"""
    while True:
        try:
            db = SessionLocal()
            try:
                # Find rounds that have been running for more than 2 hours
                cutoff_time = datetime.utcnow() - timedelta(hours=2)
                stale_rounds = db.query(FederatedRound).filter(
                    FederatedRound.created_at < cutoff_time,
                    FederatedRound.status.in_([RoundStatus.PENDING.value, RoundStatus.TRAINING.value])
                ).all()
                
                for round_record in stale_rounds:
                    round_record.status = RoundStatus.FAILED.value
                    
                    # Update client statuses back to available
                    for client_id in round_record.selected_clients:
                        client = db.query(FederatedClient).filter(
                            FederatedClient.client_id == client_id
                        ).first()
                        if client:
                            client.status = ClientStatus.AVAILABLE.value
                
                db.commit()
                
                if stale_rounds:
                    logger.info(f"Cleaned up {len(stale_rounds)} stale rounds")
                    
            finally:
                db.close()
            
            await asyncio.sleep(300)  # Run every 5 minutes
            
        except Exception as e:
            logger.error("Round cleanup failed", error=str(e))
            await asyncio.sleep(600)  # Retry after 10 minutes

@app.on_event("startup")
async def startup_event():
    """Application startup tasks"""
    logger.info("Starting Federated Learning Orchestrator")
    
    # Create database tables
    Base.metadata.create_all(bind=engine)
    
    # Start background tasks
    asyncio.create_task(cleanup_stale_rounds())

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8082)
