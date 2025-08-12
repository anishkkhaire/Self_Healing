"""
Main FastAPI application for self-healing anomaly detection system.

Provides REST API endpoints and WebSocket connections for real-time anomaly detection,
event management, and remediation actions.
"""

import asyncio
import json
import logging
import os
import uuid
from collections import defaultdict, deque
from datetime import datetime
from typing import Dict, List, Optional

import uvicorn
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

# Import local modules
import db
from detector.isoforest_model import IsoForestDetector
import remediator

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Environment configuration
AUTO_REMEDIATE = os.getenv("AUTO_REMEDIATE", "false").lower() == "true"
AUTO_REMEDIATE_THRESHOLD = float(os.getenv("AUTO_REMEDIATE_THRESHOLD", "0.8"))
SIMULATE = os.getenv("SIMULATE", "true").lower() == "true"
WINDOW_SIZE = int(os.getenv("WINDOW_SIZE", "20"))

# Initialize FastAPI app
app = FastAPI(
    title="Self-Healing Anomaly Detection System",
    description="Real-time anomaly detection with auto-remediation capabilities",
    version="1.0.0"
)

# Configure CORS for frontend integration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify exact origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global state management
metric_buffers: Dict[str, deque] = defaultdict(lambda: deque(maxlen=WINDOW_SIZE))
detectors: Dict[str, IsoForestDetector] = {}
websocket_connections: List[WebSocket] = []

# Initialize database
db_manager = db.init_database()

# Pydantic models for API contracts
class MetricData(BaseModel):
    """Incoming metric data schema"""
    timestamp: int = Field(..., description="Unix timestamp")
    service: str = Field(..., description="Service name")
    pod: str = Field(..., description="Pod name")
    namespace: str = Field(..., description="Kubernetes namespace")
    metric: str = Field(..., description="Metric name (e.g., latency_ms)")
    value: float = Field(..., description="Metric value")
    labels: Dict[str, str] = Field(default_factory=dict, description="Additional labels")


class RemediationRequest(BaseModel):
    """Remediation action request schema"""
    event_id: str = Field(..., description="Event ID to remediate")
    action: str = Field(..., description="Action to perform")
    initiator: str = Field(default="user", description="Who initiated the action")


class HealthResponse(BaseModel):
    """Health check response"""
    status: str
    timestamp: int
    version: str = "1.0.0"


# WebSocket connection management
class ConnectionManager:
    """Manages WebSocket connections for real-time event broadcasting"""
    
    def __init__(self):
        self.active_connections: List[WebSocket] = []
    
    async def connect(self, websocket: WebSocket):
        """Accept new WebSocket connection"""
        await websocket.accept()
        self.active_connections.append(websocket)
        logger.info(f"WebSocket connected. Total connections: {len(self.active_connections)}")
    
    def disconnect(self, websocket: WebSocket):
        """Remove WebSocket connection"""
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
            logger.info(f"WebSocket disconnected. Total connections: {len(self.active_connections)}")
    
    async def broadcast(self, message: dict):
        """Broadcast message to all connected clients"""
        if not self.active_connections:
            return
        
        message_json = json.dumps(message)
        disconnected = []
        
        for connection in self.active_connections:
            try:
                await connection.send_text(message_json)
            except Exception as e:
                logger.error(f"Error broadcasting to WebSocket: {e}")
                disconnected.append(connection)
        
        # Remove disconnected clients
        for connection in disconnected:
            self.disconnect(connection)
        
        logger.debug(f"Broadcasted message to {len(self.active_connections)} clients")


manager = ConnectionManager()


# Utility functions
def get_detector_key(service: str, metric: str) -> str:
    """Generate unique key for detector instance"""
    return f"{service}:{metric}"


def create_anomaly_event(
    service: str, 
    metric: str, 
    value: float, 
    window: List[float], 
    score: float, 
    pod: str = None
) -> Dict:
    """Create anomaly event dictionary"""
    return {
        "id": str(uuid.uuid4()),
        "timestamp": int(datetime.now().timestamp()),
        "service": service,
        "metric": metric,
        "value": value,
        "window": window,
        "score": score,
        "model": "isoforest_v1",
        "action_suggested": "simulate_restart",
        "action_taken": None,
        "notes": f"Anomaly detected with score {score:.3f}",
        "resolved": False,
        "pod": pod
    }


# API Routes
@app.get("/health", response_model=HealthResponse)
async def health_check():
    """Health check endpoint"""
    return HealthResponse(
        status="healthy",
        timestamp=int(datetime.now().timestamp())
    )


@app.post("/ingest")
async def ingest_metric(metric: MetricData, background_tasks: BackgroundTasks):
    """
    Ingest metric data and perform anomaly detection.
    
    Returns anomaly detection results and triggers auto-remediation if configured.
    """
    try:
        detector_key = get_detector_key(metric.service, metric.metric)
        
        # Add value to rolling window buffer
        metric_buffers[detector_key].append(metric.value)
        current_window = list(metric_buffers[detector_key])
        
        logger.debug(f"Ingested metric: {metric.service}.{metric.metric} = {metric.value}")
        
        # Only perform detection if we have enough data
        if len(current_window) < WINDOW_SIZE:
            return {
                "status": "ok",
                "anomaly": False,
                "message": f"Building window: {len(current_window)}/{WINDOW_SIZE}",
                "window_size": len(current_window)
            }
        
        # Get or create detector for this metric
        if detector_key not in detectors:
            detectors[detector_key] = IsoForestDetector(
                contamination=0.02,
                window_size=WINDOW_SIZE
            )
        
        detector = detectors[detector_key]
        
        # Perform anomaly detection
        is_anomaly, anomaly_score = detector.is_anomaly(current_window)
        
        if is_anomaly:
            # Create anomaly event
            event = create_anomaly_event(
                service=metric.service,
                metric=metric.metric,
                value=metric.value,
                window=current_window,
                score=anomaly_score,
                pod=metric.pod
            )
            
            # Save to database
            event_id = db.save_event(event)
            event["id"] = event_id
            
            # Broadcast to WebSocket clients
            await manager.broadcast(event)
            
            # Auto-remediation if enabled and score exceeds threshold
            if AUTO_REMEDIATE and anomaly_score >= AUTO_REMEDIATE_THRESHOLD:
                logger.info(f"Triggering auto-remediation for event {event_id}")
                background_tasks.add_task(
                    auto_remediate_task,
                    event
                )
            
            logger.warning(
                f"ANOMALY DETECTED: {metric.service}.{metric.metric} = {metric.value} "
                f"(score: {anomaly_score:.3f})"
            )
            
            return {
                "status": "anomaly",
                "anomaly": True,
                "id": event_id,
                "score": anomaly_score,
                "value": metric.value,
                "window_size": len(current_window)
            }
        else:
            return {
                "status": "ok",
                "anomaly": False,
                "score": anomaly_score,
                "value": metric.value,
                "window_size": len(current_window)
            }
            
    except Exception as e:
        logger.error(f"Error processing metric ingestion: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@app.get("/events")
async def get_events(limit: int = 100, service: Optional[str] = None):
    """
    Retrieve historical anomaly events.
    
    Args:
        limit: Maximum number of events to return (default 100)
        service: Filter by service name (optional)
    """
    try:
        events = db.get_events(limit=limit, service=service)
        return {
            "events": events,
            "count": len(events),
            "limit": limit,
            "service_filter": service
        }
    except Exception as e:
        logger.error(f"Error retrieving events: {e}")
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")


@app.post("/remediate")
async def remediate_event(request: RemediationRequest):
    """
    Perform remediation action for a specific event.
    
    Supports both manual (user-initiated) and automatic remediation.
    """
    try:
        # Get event details
        events = db.get_events(limit=1)  # This is not efficient, but for demo purposes
        event = None
        for e in events:
            if e["id"] == request.event_id:
                event = e
                break
        
        if not event:
            raise HTTPException(status_code=404, detail=f"Event {request.event_id} not found")
        
        # Perform remediation action
        if request.action == "simulate_restart":
            result = remediator.simulate_restart(event)
        else:
            # For future actions, delegate to remediator
            result = remediator.auto_remediate(event)
        
        # Save action to database
        action_data = {
            "event_id": request.event_id,
            "action": request.action,
            "timestamp": int(datetime.now().timestamp()),
            "result": json.dumps(result),
            "initiator": request.initiator
        }
        action_id = db.save_action(action_data)
        
        # Update event as remediated
        db.update_event(request.event_id, {
            "action_taken": request.action,
            "resolved": True,
            "notes": f"Remediation completed by {request.initiator}"
        })
        
        logger.info(f"Remediation completed: {request.action} for event {request.event_id}")
        
        return {
            "success": True,
            "action_id": action_id,
            "event_id": request.event_id,
            "action": request.action,
            "result": result,
            "initiator": request.initiator
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error performing remediation: {e}")
        raise HTTPException(status_code=500, detail=f"Remediation failed: {str(e)}")


@app.websocket("/ws/alerts")
async def websocket_endpoint(websocket: WebSocket):
    """
    WebSocket endpoint for real-time anomaly event broadcasting.
    
    Clients connect to receive live anomaly alerts.
    """
    await manager.connect(websocket)
    try:
        while True:
            # Keep connection alive - in a real system, you might want to
            # implement ping/pong to detect disconnections
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        manager.disconnect(websocket)


@app.get("/metrics")
async def get_metrics():
    """
    Get system metrics and statistics.
    
    Useful for monitoring and debugging.
    """
    try:
        total_events = len(db.get_events(limit=10000))  # Get large number for count
        active_detectors = len(detectors)
        active_connections = len(manager.active_connections)
        
        # Buffer statistics
        buffer_stats = {}
        for key, buffer in metric_buffers.items():
            buffer_stats[key] = {
                "size": len(buffer),
                "max_size": WINDOW_SIZE,
                "latest_value": buffer[-1] if buffer else None
            }
        
        return {
            "total_events": total_events,
            "active_detectors": active_detectors,
            "websocket_connections": active_connections,
            "buffer_stats": buffer_stats,
            "config": {
                "auto_remediate": AUTO_REMEDIATE,
                "auto_remediate_threshold": AUTO_REMEDIATE_THRESHOLD,
                "simulate": SIMULATE,
                "window_size": WINDOW_SIZE
            }
        }
    except Exception as e:
        logger.error(f"Error retrieving metrics: {e}")
        raise HTTPException(status_code=500, detail=f"Metrics error: {str(e)}")


# Background tasks
async def auto_remediate_task(event: Dict):
    """
    Background task for automatic remediation.
    
    Args:
        event: Anomaly event dictionary
    """
    try:
        result = remediator.auto_remediate(event)
        
        # Save auto-remediation action
        action_data = {
            "event_id": event["id"],
            "action": "auto_remediate",
            "timestamp": int(datetime.now().timestamp()),
            "result": json.dumps(result),
            "initiator": "system"
        }
        db.save_action(action_data)
        
        # Update event
        db.update_event(event["id"], {
            "action_taken": "auto_remediate",
            "notes": f"Auto-remediation: {result.get('message', 'completed')}"
        })
        
        logger.info(f"Auto-remediation completed for event {event['id']}: {result}")
        
    except Exception as e:
        logger.error(f"Auto-remediation failed for event {event['id']}: {e}")


# Application startup and shutdown
@app.on_event("startup")
async def startup_event():
    """Application startup initialization"""
    logger.info("Self-healing anomaly detection system starting...")
    logger.info(f"Configuration: AUTO_REMEDIATE={AUTO_REMEDIATE}, SIMULATE={SIMULATE}")
    logger.info(f"Window size: {WINDOW_SIZE}, Threshold: {AUTO_REMEDIATE_THRESHOLD}")


@app.on_event("shutdown")
async def shutdown_event():
    """Application shutdown cleanup"""
    logger.info("Shutting down self-healing system...")
    
    # Save detector models
    for key, detector in detectors.items():
        try:
            model_path = f"./models/{key.replace(':', '_')}_model.joblib"
            detector.save_model(model_path)
            logger.info(f"Saved detector model: {model_path}")
        except Exception as e:
            logger.error(f"Error saving detector {key}: {e}")


if __name__ == "__main__":
    # Development server
    uvicorn.run(
        "app:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )