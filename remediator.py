"""
Remediation module for self-healing system.

Handles both simulated and real remediation actions with cooldown policies
and integration with Kubernetes for actual pod restarts.
"""

import json
import logging
import os
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional

import db

# Kubernetes client (optional - only imported if K8S_ENABLED)
try:
    from kubernetes import client, config
    KUBERNETES_AVAILABLE = True
except ImportError:
    KUBERNETES_AVAILABLE = False

logger = logging.getLogger(__name__)

# Configuration
SIMULATE = os.getenv("SIMULATE", "true").lower() == "true"
K8S_ENABLED = os.getenv("K8S_ENABLED", "false").lower() == "true" and KUBERNETES_AVAILABLE
COOLDOWN_MINUTES = int(os.getenv("COOLDOWN_MINUTES", "15"))
MAX_RESTARTS_PER_COOLDOWN = int(os.getenv("MAX_RESTARTS_PER_COOLDOWN", "3"))

# Initialize Kubernetes client if enabled
k8s_v1 = None
if K8S_ENABLED:
    try:
        # Try in-cluster config first, then fall back to local kubeconfig
        try:
            config.load_incluster_config()
            logger.info("Loaded in-cluster Kubernetes configuration")
        except config.ConfigException:
            config.load_kube_config()
            logger.info("Loaded local Kubernetes configuration")
        
        k8s_v1 = client.CoreV1Api()
        logger.info("Kubernetes client initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize Kubernetes client: {e}")
        K8S_ENABLED = False


def simulate_restart(event: Dict) -> Dict:
    """
    Simulate a pod restart action for demo purposes.
    
    Args:
        event: Anomaly event dictionary containing service and pod information
        
    Returns:
        Dictionary with remediation result
    """
    service_name = event.get("service", "unknown")
    pod_name = event.get("pod", f"{service_name}-demo-pod")
    
    logger.info(f"SIMULATION: Restarting pod {pod_name} for service {service_name}")
    
    # Simulate processing time
    time.sleep(0.5)
    
    result = {
        "action": "simulate_restart",
        "status": "success",
        "message": f"Successfully simulated restart of pod {pod_name}",
        "pod": pod_name,
        "service": service_name,
        "timestamp": int(datetime.now().timestamp()),
        "simulated": True
    }
    
    logger.info(f"Simulated restart completed for {pod_name}")
    return result


def restart_pod_k8s(namespace: str, pod_name: str) -> Dict:
    """
    Perform actual Kubernetes pod restart by deleting the pod.
    
    Args:
        namespace: Kubernetes namespace
        pod_name: Name of pod to restart
        
    Returns:
        Dictionary with restart result
    """
    if not K8S_ENABLED or not k8s_v1:
        raise Exception("Kubernetes client not available or disabled")
    
    try:
        # Check if pod exists
        try:
            pod = k8s_v1.read_namespaced_pod(name=pod_name, namespace=namespace)
            logger.info(f"Found pod {pod_name} in namespace {namespace}")
        except client.exceptions.ApiException as e:
            if e.status == 404:
                return {
                    "action": "restart_pod",
                    "status": "error",
                    "message": f"Pod {pod_name} not found in namespace {namespace}",
                    "pod": pod_name,
                    "namespace": namespace
                }
            raise
        
        # Delete pod (Kubernetes will recreate it via ReplicaSet/Deployment)
        delete_response = k8s_v1.delete_namespaced_pod(
            name=pod_name,
            namespace=namespace,
            body=client.V1DeleteOptions()
        )
        
        result = {
            "action": "restart_pod",
            "status": "success",
            "message": f"Successfully deleted pod {pod_name} for restart",
            "pod": pod_name,
            "namespace": namespace,
            "timestamp": int(datetime.now().timestamp()),
            "k8s_response": str(delete_response.status),
            "simulated": False
        }
        
        logger.info(f"Successfully restarted pod {pod_name} in namespace {namespace}")
        return result
        
    except Exception as e:
        error_msg = f"Failed to restart pod {pod_name}: {str(e)}"
        logger.error(error_msg)
        return {
            "action": "restart_pod",
            "status": "error",
            "message": error_msg,
            "pod": pod_name,
            "namespace": namespace,
            "error": str(e),
            "simulated": False
        }


def check_cooldown_policy(service: str, action: str = "restart") -> Dict:
    """
    Check if service is within cooldown period for the specified action.
    
    Args:
        service: Service name
        action: Action type (default: "restart")
        
    Returns:
        Dictionary with cooldown status and details
    """
    try:
        # Get recent actions for this service
        recent_actions = db.get_recent_actions(
            service=service,
            action_type=f"{action}_pod" if not SIMULATE else f"simulate_{action}",
            minutes=COOLDOWN_MINUTES
        )
        
        cooldown_active = len(recent_actions) >= MAX_RESTARTS_PER_COOLDOWN
        
        result = {
            "service": service,
            "action": action,
            "cooldown_active": cooldown_active,
            "recent_actions_count": len(recent_actions),
            "max_allowed": MAX_RESTARTS_PER_COOLDOWN,
            "cooldown_minutes": COOLDOWN_MINUTES,
            "can_remediate": not cooldown_active
        }
        
        if cooldown_active and recent_actions:
            # Calculate when cooldown expires
            oldest_action = recent_actions[-1]  # recent_actions is sorted DESC
            oldest_timestamp = oldest_action["timestamp"]
            cooldown_expires = oldest_timestamp + (COOLDOWN_MINUTES * 60)
            
            result.update({
                "cooldown_expires_at": cooldown_expires,
                "cooldown_expires_in_seconds": max(0, cooldown_expires - int(datetime.now().timestamp()))
            })
        
        logger.debug(f"Cooldown check for {service}: {result}")
        return result
        
    except Exception as e:
        logger.error(f"Error checking cooldown policy: {e}")
        return {
            "service": service,
            "action": action,
            "cooldown_active": False,
            "can_remediate": True,
            "error": str(e)
        }


def auto_remediate(event: Dict) -> Dict:
    """
    Perform automatic remediation based on system configuration.
    
    Checks cooldown policies and performs either simulated or real remediation.
    
    Args:
        event: Anomaly event dictionary
        
    Returns:
        Dictionary with remediation result
    """
    service_name = event.get("service", "unknown")
    pod_name = event.get("pod", f"{service_name}-demo-pod")
    namespace = event.get("namespace", "default")
    
    logger.info(f"Starting auto-remediation for service {service_name}")
    
    try:
        # Check cooldown policy
        cooldown_status = check_cooldown_policy(service_name, "restart")
        
        if not cooldown_status["can_remediate"]:
            result = {
                "action": "auto_remediate",
                "status": "blocked",
                "message": f"Remediation blocked by cooldown policy for service {service_name}",
                "cooldown_info": cooldown_status,
                "service": service_name
            }
            logger.warning(f"Auto-remediation blocked for {service_name}: cooldown active")
            return result
        
        # Perform remediation based on configuration
        if SIMULATE:
            remediation_result = simulate_restart(event)
        else:
            if K8S_ENABLED:
                remediation_result = restart_pod_k8s(namespace, pod_name)
            else:
                # Fall back to simulation if K8s not available
                remediation_result = simulate_restart(event)
                remediation_result["message"] += " (K8s not available, fell back to simulation)"
        
        # Add auto-remediation metadata
        remediation_result.update({
            "auto_remediated": True,
            "cooldown_status": cooldown_status
        })
        
        logger.info(f"Auto-remediation completed for {service_name}: {remediation_result['status']}")
        return remediation_result
        
    except Exception as e:
        error_msg = f"Auto-remediation failed for service {service_name}: {str(e)}"
        logger.error(error_msg)
        return {
            "action": "auto_remediate",
            "status": "error",
            "message": error_msg,
            "service": service_name,
            "error": str(e),
            "auto_remediated": True
        }


def manual_remediate(event: Dict, action: str = "restart") -> Dict:
    """
    Perform manual remediation triggered by user action.
    
    Args:
        event: Anomaly event dictionary
        action: Remediation action to perform
        
    Returns:
        Dictionary with remediation result
    """
    service_name = event.get("service", "unknown")
    
    logger.info(f"Starting manual remediation ({action}) for service {service_name}")
    
    try:
        if action == "restart":
            if SIMULATE:
                result = simulate_restart(event)
            else:
                namespace = event.get("namespace", "default")
                pod_name = event.get("pod", f"{service_name}-demo-pod")
                if K8S_ENABLED:
                    result = restart_pod_k8s(namespace, pod_name)
                else:
                    result = simulate_restart(event)
                    result["message"] += " (K8s not available, using simulation)"
        else:
            # Future: support other remediation actions
            result = {
                "action": action,
                "status": "error",
                "message": f"Unsupported remediation action: {action}",
                "service": service_name
            }
        
        result.update({
            "manual_remediation": True,
            "triggered_by": "user"
        })
        
        logger.info(f"Manual remediation completed for {service_name}: {result['status']}")
        return result
        
    except Exception as e:
        error_msg = f"Manual remediation failed for service {service_name}: {str(e)}"
        logger.error(error_msg)
        return {
            "action": action,
            "status": "error",
            "message": error_msg,
            "service": service_name,
            "error": str(e),
            "manual_remediation": True
        }


def get_remediation_stats() -> Dict:
    """
    Get statistics about remediation actions.
    
    Returns:
        Dictionary with remediation statistics
    """
    try:
        # Get all actions from last 24 hours
        all_actions = db.get_actions(limit=1000)
        
        # Filter recent actions (last 24 hours)
        cutoff_time = int((datetime.now() - timedelta(days=1)).timestamp())
        recent_actions = [a for a in all_actions if a["timestamp"] >= cutoff_time]
        
        # Count by action type
        action_counts = {}
        for action in recent_actions:
            action_type = action["action"]
            action_counts[action_type] = action_counts.get(action_type, 0) + 1
        
        # Count by initiator
        initiator_counts = {}
        for action in recent_actions:
            initiator = action["initiator"]
            initiator_counts[initiator] = initiator_counts.get(initiator, 0) + 1
        
        stats = {
            "total_actions_24h": len(recent_actions),
            "total_actions_all_time": len(all_actions),
            "action_type_counts": action_counts,
            "initiator_counts": initiator_counts,
            "configuration": {
                "simulate_mode": SIMULATE,
                "k8s_enabled": K8S_ENABLED,
                "cooldown_minutes": COOLDOWN_MINUTES,
                "max_restarts_per_cooldown": MAX_RESTARTS_PER_COOLDOWN
            }
        }
        
        return stats
        
    except Exception as e:
        logger.error(f"Error getting remediation stats: {e}")
        return {
            "error": str(e),
            "configuration": {
                "simulate_mode": SIMULATE,
                "k8s_enabled": K8S_ENABLED,
                "cooldown_minutes": COOLDOWN_MINUTES,
                "max_restarts_per_cooldown": MAX_RESTARTS_PER_COOLDOWN
            }
        }


# Initialize logging for this module
logger.info(f"Remediator initialized - SIMULATE: {SIMULATE}, K8S_ENABLED: {K8S_ENABLED}")
if KUBERNETES_AVAILABLE:
    logger.info("Kubernetes client library is available")
else:
    logger.info("Kubernetes client library not available - install with 'pip install kubernetes'")