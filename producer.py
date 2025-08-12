#!/usr/bin/env python3
"""
Synthetic metrics producer for self-healing anomaly detection system.

Generates realistic metric data with occasional anomalies to demonstrate
the system's detection and remediation capabilities.
"""

import json
import random
import time
import logging
from datetime import datetime
from typing import Dict, List
import requests
from requests.adapters import HTTPAdapter
from requests.packages.urllib3.util.retry import Retry

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Configuration
API_BASE_URL = "http://localhost:8000"
INGEST_ENDPOINT = f"{API_BASE_URL}/ingest"

# Metric patterns for different services
SERVICE_CONFIGS = {
    "orders-api": {
        "metrics": {
            "latency_ms": {"base": 80, "variance": 0.2, "anomaly_threshold": 400},
            "error_rate": {"base": 0.02, "variance": 0.5, "anomaly_threshold": 0.15},
            "cpu_percent": {"base": 45, "variance": 0.15, "anomaly_threshold": 85}
        },
        "routes": ["/checkout", "/orders", "/payment", "/inventory"],
        "namespace": "production",
        "anomaly_probability": 0.05  # 5% chance of anomaly per metric
    },
    "user-service": {
        "metrics": {
            "latency_ms": {"base": 120, "variance": 0.3, "anomaly_threshold": 500},
            "memory_mb": {"base": 256, "variance": 0.2, "anomaly_threshold": 512},
            "request_rate": {"base": 50, "variance": 0.4, "anomaly_threshold": 200}
        },
        "routes": ["/login", "/profile", "/preferences", "/auth"],
        "namespace": "production",
        "anomaly_probability": 0.04
    },
    "payment-gateway": {
        "metrics": {
            "latency_ms": {"base": 200, "variance": 0.25, "anomaly_threshold": 800},
            "success_rate": {"base": 0.99, "variance": 0.01, "anomaly_threshold": 0.90},
            "transaction_volume": {"base": 100, "variance": 0.6, "anomaly_threshold": 500}
        },
        "routes": ["/charge", "/refund", "/verify", "/webhook"],
        "namespace": "critical",
        "anomaly_probability": 0.03
    }
}

# HTTP session with retry strategy
session = requests.Session()
retry_strategy = Retry(
    total=3,
    status_forcelist=[429, 500, 502, 503, 504],
    method_whitelist=["HEAD", "GET", "POST"],
    backoff_factor=1
)
adapter = HTTPAdapter(max_retries=retry_strategy)
session.mount("http://", adapter)
session.mount("https://", adapter)


class MetricGenerator:
    """Generates realistic metric patterns with anomalies."""
    
    def __init__(self):
        self.time_offset = 0
        self.anomaly_cooldown = {}  # Track recent anomalies per service
        
    def generate_normal_value(self, base: float, variance: float) -> float:
        """Generate normal metric value with realistic variance."""
        # Use log-normal distribution for more realistic patterns
        sigma = variance
        mu = 0
        multiplier = random.lognormvariate(mu, sigma)
        return base * multiplier
    
    def should_inject_anomaly(self, service: str, probability: float) -> bool:
        """Determine if an anomaly should be injected."""
        # Check cooldown (don't inject too many anomalies too quickly)
        now = time.time()
        last_anomaly = self.anomaly_cooldown.get(service, 0)
        
        if now - last_anomaly < 30:  # 30 second cooldown
            return False
        
        if random.random() < probability:
            self.anomaly_cooldown[service] = now
            return True
        
        return False
    
    def generate_anomaly_value(self, base: float, threshold: float, metric_type: str) -> float:
        """Generate anomalous metric value."""
        if metric_type in ["latency_ms", "cpu_percent", "memory_mb", "request_rate", "transaction_volume"]:
            # Spike anomaly - value goes significantly high
            return random.uniform(threshold, threshold * 1.5)
        elif metric_type in ["error_rate"]:
            # Error rate spike
            return random.uniform(threshold, min(1.0, threshold * 2))
        elif metric_type in ["success_rate"]:
            # Success rate drop
            return random.uniform(0.5, threshold)
        else:
            # Default spike behavior
            return random.uniform(threshold, threshold * 1.5)
    
    def generate_metric(self, service: str, metric_name: str, config: Dict) -> Dict:
        """Generate a single metric data point."""
        service_config = SERVICE_CONFIGS[service]
        metric_config = config
        
        # Determine if this should be an anomaly
        is_anomaly = self.should_inject_anomaly(service, service_config["anomaly_probability"])
        
        if is_anomaly:
            value = self.generate_anomaly_value(
                metric_config["base"],
                metric_config["anomaly_threshold"],
                metric_name
            )
            logger.warning(f"🚨 INJECTING ANOMALY: {service}.{metric_name} = {value:.2f}")
        else:
            value = self.generate_normal_value(
                metric_config["base"],
                metric_config["variance"]
            )
        
        # Ensure value is within reasonable bounds
        if metric_name == "success_rate" or metric_name == "error_rate":
            value = max(0.0, min(1.0, value))
        else:
            value = max(0, value)
        
        # Select random route for this metric
        route = random.choice(service_config["routes"])
        
        return {
            "timestamp": int(time.time()) + self.time_offset,
            "service": service,
            "pod": f"{service}-{random.randint(1000, 9999)}",
            "namespace": service_config["namespace"],
            "metric": metric_name,
            "value": round(value, 2),
            "labels": {
                "route": route,
                "version": "v1",
                "environment": "production"
            }
        }


def send_metric(metric_data: Dict) -> bool:
    """Send metric data to ingestion endpoint."""
    try:
        response = session.post(
            INGEST_ENDPOINT,
            json=metric_data,
            timeout=5
        )
        
        if response.status_code == 200:
            result = response.json()
            if result.get("anomaly"):
                logger.warning(
                    f"🔥 ANOMALY DETECTED: {metric_data['service']}.{metric_data['metric']} = "
                    f"{metric_data['value']} (score: {result.get('score', 'N/A')})"
                )
            else:
                logger.debug(f"✓ Metric sent: {metric_data['service']}.{metric_data['metric']} = {metric_data['value']}")
            return True
        else:
            logger.error(f"HTTP {response.status_code}: {response.text}")
            return False
            
    except requests.exceptions.RequestException as e:
        logger.error(f"Failed to send metric: {e}")
        return False
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        return False


def run_continuous_producer(duration_seconds: int = None, interval: float = 0.5):
    """
    Run continuous metric production.
    
    Args:
        duration_seconds: How long to run (None for infinite)
        interval: Seconds between metric generations
    """
    generator = MetricGenerator()
    start_time = time.time()
    metrics_sent = 0
    anomalies_sent = 0
    
    logger.info(f"🚀 Starting metric producer - interval: {interval}s")
    logger.info(f"Services: {list(SERVICE_CONFIGS.keys())}")
    
    try:
        while True:
            # Check duration limit
            if duration_seconds and (time.time() - start_time) > duration_seconds:
                break
            
            # Generate metrics for each service
            for service_name, service_config in SERVICE_CONFIGS.items():
                for metric_name, metric_config in service_config["metrics"].items():
                    metric_data = generator.generate_metric(service_name, metric_name, metric_config)
                    
                    if send_metric(metric_data):
                        metrics_sent += 1
                        # Track anomalies for stats
                        if metric_data['value'] >= metric_config.get('anomaly_threshold', float('inf')):
                            anomalies_sent += 1
            
            # Progress logging every 50 metrics
            if metrics_sent % 50 == 0:
                logger.info(f"📊 Progress: {metrics_sent} metrics sent, ~{anomalies_sent} anomalies injected")
            
            time.sleep(interval)
            
    except KeyboardInterrupt:
        logger.info("🛑 Producer stopped by user")
    except Exception as e:
        logger.error(f"Producer error: {e}")
    finally:
        duration = time.time() - start_time
        logger.info(f"📈 Producer finished - Duration: {duration:.1f}s, Metrics: {metrics_sent}")


def run_burst_producer(num_metrics: int = 100, burst_interval: float = 0.1):
    """
    Run burst mode - send many metrics quickly for testing.
    
    Args:
        num_metrics: Number of metrics to send
        burst_interval: Interval between bursts
    """
    generator = MetricGenerator()
    logger.info(f"💥 Burst mode: sending {num_metrics} metrics quickly")
    
    for i in range(num_metrics):
        # Randomly select service and metric
        service_name = random.choice(list(SERVICE_CONFIGS.keys()))
        service_config = SERVICE_CONFIGS[service_name]
        metric_name = random.choice(list(service_config["metrics"].keys()))
        metric_config = service_config["metrics"][metric_name]
        
        metric_data = generator.generate_metric(service_name, metric_name, metric_config)
        send_metric(metric_data)
        
        if (i + 1) % 20 == 0:
            logger.info(f"Burst progress: {i + 1}/{num_metrics}")
        
        time.sleep(burst_interval)
    
    logger.info(f"Burst complete: {num_metrics} metrics sent")


def test_connection():
    """Test connection to the backend API."""
    try:
        health_url = f"{API_BASE_URL}/health"
        response = session.get(health_url, timeout=5)
        
        if response.status_code == 200:
            logger.info("✅ Connection to backend API successful")
            return True
        else:
            logger.error(f"❌ Backend API returned HTTP {response.status_code}")
            return False
            
    except Exception as e:
        logger.error(f"❌ Cannot connect to backend API: {e}")
        logger.error(f"Make sure the backend is running at {API_BASE_URL}")
        return False


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Synthetic metrics producer")
    parser.add_argument("--mode", choices=["continuous", "burst"], default="continuous",
                       help="Producer mode: continuous or burst")
    parser.add_argument("--duration", type=int, help="Duration in seconds (continuous mode)")
    parser.add_argument("--count", type=int, default=100, help="Number of metrics (burst mode)")
    parser.add_argument("--interval", type=float, default=0.5, help="Interval between metrics")
    parser.add_argument("--test", action="store_true", help="Test connection and exit")
    
    args = parser.parse_args()
    
    if args.test:
        test_connection()
        exit(0)
    
    # Test connection first
    if not test_connection():
        logger.error("Exiting due to connection failure")
        exit(1)
    
    # Run producer
    if args.mode == "continuous":
        run_continuous_producer(args.duration, args.interval)
    elif args.mode == "burst":
        run_burst_producer(args.count, args.interval)