# Self-Healing Anomaly Detection System

A **lightweight, local demo** that ingests synthetic metrics, uses **IsolationForest** to detect anomalies in real time, broadcasts anomaly events via **WebSockets** to a **React dashboard**, and simulates remediation actions with logs persisted to **SQLite**.

## 🏗️ Architecture

- **Producer** (`producer/producer.py`) — Generates synthetic metrics → HTTP POST
- **Backend** (`backend/`) — FastAPI service with:
  - `/ingest` — Receive metric JSON, run anomaly detection
  - `/events` — List historical events  
  - `/remediate` — Trigger remediation actions
  - `/ws/alerts` — WebSocket for real-time alerts
- **Dashboard** (`dashboard/`) — React + Vite app with real-time UI
- **Database** — SQLite for event and action persistence
- **Docker** — Complete containerized setup

## 🚀 Quick Start

### Prerequisites
- **Docker** and **Docker Compose**
- **Python 3.11+** (for running producer outside container)
- **Node.js 20+** (for local dashboard development)

### 1. Clone and Build

```bash
# Clone the repository
git clone <your-repo-url>
cd self-heal-fresher

# Build and start all services
cd infra
docker compose up --build -d
```

### 2. Start Producer

```bash
# In a new terminal, navigate to producer directory
cd producer

# Install dependencies
pip install requests

# Start generating synthetic metrics (with occasional anomalies)
python producer.py
```

### 3. Access Dashboard

Open your browser to: **http://localhost:3000**

The dashboard will show:
- Real-time anomaly alerts
- Event history table
- System statistics
- Manual remediation controls

### 4. Observe Anomalies

- The producer injects anomalies ~5% of the time
- When anomalies occur, they'll appear instantly in the dashboard
- You can click **"Remediate"** to simulate fixing the issue
- Check `infra/backend_data/events.db` for persisted data

## 📁 Project Structure

```
self-heal-fresher/
├── infra/
│   └── docker-compose.yml          # Complete infrastructure setup
├── producer/
│   └── producer.py                 # Synthetic metrics generator
├── backend/
│   ├── Dockerfile                  # Backend container config
│   ├── app.py                      # Main FastAPI application
│   ├── requirements.txt            # Python dependencies
│   ├── db.py                       # SQLite database layer
│   ├── remediator.py               # Remediation logic
│   └── detector/
│       └── isoforest_model.py      # ML anomaly detection
├── dashboard/
│   ├── Dockerfile                  # Frontend container config  
│   ├── package.json                # Node.js dependencies
│   └── src/
│       ├── main.jsx                # React app entry point
│       ├── App.jsx                 # Main dashboard component
│       ├── components/AlertsTable.jsx  # Events table component
│       └── index.css               # Tailwind CSS styles
└── docs/
    └── README.md                   # This file
```

## 🔧 Configuration

### Environment Variables

**Backend** (docker-compose.yml):
```yaml
environment:
  - AUTO_REMEDIATE=false           # Enable automatic remediation
  - SIMULATE=true                  # Use simulation vs real K8s actions
  - AUTO_REMEDIATE_THRESHOLD=0.8   # Score threshold for auto-remediation
  - WINDOW_SIZE=20                 # Rolling window size for detection
  - K8S_ENABLED=false             # Enable Kubernetes integration
  - COOLDOWN_MINUTES=15           # Cooldown between remediation actions
```

**Dashboard**:
```yaml
environment:
  - VITE_API_HOST=http://localhost:8000    # Backend API URL
  - VITE_WS_HOST=ws://localhost:8000       # WebSocket URL
```

### Producer Configuration

Edit `producer/producer.py` to adjust:
- **Service patterns** — Add/modify services and their metrics
- **Anomaly probability** — Change injection rates
- **Metric behaviors** — Modify base values and variance

## 🧪 Testing Scenarios

### Basic Anomaly Detection
```bash
# Run producer in continuous mode
python producer.py --mode continuous

# Run producer in burst mode (many metrics quickly)
python producer.py --mode burst --count 200 --interval 0.1
```

### Auto-Remediation Testing
```bash
# Enable auto-remediation
cd infra
# Edit docker-compose.yml: set AUTO_REMEDIATE=true
docker compose up -d

# Start producer and observe automatic actions
cd ../producer
python producer.py
```

### Manual Testing
1. **Dashboard Interaction**: Open http://localhost:3000
2. **API Testing**: 
   ```bash
   # Check system health
   curl http://localhost:8000/health
   
   # Get recent events
   curl http://localhost:8000/events?limit=10
   
   # Manually trigger remediation
   curl -X POST http://localhost:8000/remediate \
     -H "Content-Type: application/json" \
     -d '{"event_id":"<uuid>","action":"simulate_restart","initiator":"user"}'
   ```

## 📊 Monitoring & Observability

### Built-in Endpoints
- **Health**: `GET /health`
- **Events**: `GET /events?limit=100&service=orders-api`
- **Metrics**: `GET /metrics` (system statistics)
- **WebSocket**: `ws://localhost:8000/ws/alerts`

### Optional: Prometheus + Grafana
```bash
# Start monitoring stack
cd infra
docker compose --profile monitoring up -d

# Access Grafana: http://localhost:3001 (admin/admin)
# Access Prometheus: http://localhost:9090
```

### Database Inspection
```bash
# Connect to SQLite database
sqlite3 infra/backend_data/events.db

# Useful queries:
.schema events
SELECT * FROM events ORDER BY timestamp DESC LIMIT 10;
SELECT service, COUNT(*) FROM events GROUP BY service;
```

## 🔄 Development

### Local Backend Development
```bash
cd backend

# Install dependencies
pip install -r requirements.txt

# Run locally
uvicorn app:app --reload --host 0.0.0.0 --port 8000
```

### Local Dashboard Development
```bash
cd dashboard

# Install dependencies
npm install

# Start dev server
npm run dev
```

### Adding New Services
1. **Update Producer**: Add service config in `producer.py`
2. **No Backend Changes**: Detection is automatic per service:metric
3. **Dashboard**: New services appear automatically in filters

## 🛠️ Troubleshooting

### Common Issues

**WebSocket Connection Failed**:
```bash
# Check backend is running
curl http://localhost:8000/health

# Check Docker logs
docker logs selfheal_backend
```

**Producer Can't Connect**:
```bash
# Test backend connection
python producer.py --test

# Check if ports are available
netstat -tulpn | grep :8000
```

**Dashboard Not Loading**:
```bash
# Check dashboard logs
docker logs selfheal_dashboard

# Verify environment variables
docker exec selfheal_dashboard env | grep VITE
```

**No Anomalies Detected**:
- Anomalies are injected randomly (~5% chance)
- Try burst mode: `python producer.py --mode burst --count 100`
- Lower detection threshold in `backend/detector/isoforest_model.py`

### Reset Everything
```bash
# Stop all containers and remove data
cd infra
docker compose down -v
rm -rf backend_data/ backend_models/ backend_logs/

# Rebuild and restart
docker compose up --build -d
```

## 📈 Performance Tuning

### Anomaly Detection
- **Window Size**: Larger = more stable, smaller = more responsive
- **Contamination**: Higher = more sensitive to anomalies
- **Buffer Size**: Adjust in `app.py` for memory usage

### Database
- **SQLite** is sufficient for demos (< 10k events/day)
- For production: switch to PostgreSQL/MySQL
- **Indices**: Already optimized for common queries

### WebSocket
- **Connection Limit**: Handled by FastAPI/uvicorn defaults
- **Message Rate**: No throttling currently implemented
- **Reconnection**: Automatic in dashboard with 5s retry

## 🚀 Production Considerations

### Security
```bash
# Current setup is for DEMO ONLY
# For production:
- Remove CORS wildcard (allow specific origins)
- Add authentication/authorization
- Use HTTPS/WSS
- Secure database connections
- Validate all inputs
```

### Scalability
- **Horizontal**: Run multiple backend instances behind load balancer
- **Database**: PostgreSQL with connection pooling
- **Message Queue**: Add Redis/RabbitMQ for async processing
- **Kubernetes**: Enable real pod restart functionality

### Observability
- **Structured Logging**: JSON format with correlation IDs
- **Metrics**: Export to Prometheus/DataDog
- **Tracing**: Add OpenTelemetry integration
- **Alerting**: PagerDuty/Slack notifications

## 📝 API Documentation

Once running, visit **http://localhost:8000/docs** for interactive Swagger documentation.

### Key Endpoints

**POST /ingest** - Submit metric data
```json
{
  "timestamp": 1690000000,
  "service": "orders-api",
  "pod": "orders-api-5f6b8",
  "namespace": "default", 
  "metric": "latency_ms",
  "value": 234.5,
  "labels": {"route": "/checkout", "version": "v1"}
}
```

**GET /events** - Retrieve historical events
```
?limit=100&service=orders-api
```

**POST /remediate** - Trigger remediation
```json
{
  "event_id": "uuid-v4",
  "action": "simulate_restart",
  "initiator": "user"
}
```

---

## 🎯 Demo Script

Perfect for showcasing the system:

```bash
#!/bin/bash
# Complete demo run

# 1. Start infrastructure
cd infra && docker compose up -d --build

# 2. Wait for services
echo "Waiting for services to start..."
sleep 10

# 3. Open dashboard
echo "Opening dashboard..."
open http://localhost:3000  # macOS
# xdg-open http://localhost:3000  # Linux

# 4. Start producer
cd ../producer && python producer.py &
PRODUCER_PID=$!

# 5. Let it run for 60 seconds
echo "Running demo for 60 seconds..."
sleep 60

# 6. Clean up
kill $PRODUCER_PID
cd ../infra && docker compose down

echo "Demo complete! Check the dashboard for results."
```

This system demonstrates modern observability patterns with **real-time anomaly detection**, **automated remediation**, and **comprehensive monitoring** in a lightweight, easily deployable package.