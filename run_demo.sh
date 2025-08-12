#!/usr/bin/env bash
set -e

# Self-Healing System Demo Script
# Automates the complete testing workflow

echo "🚀 Self-Healing Anomaly Detection System Demo"
echo "=============================================="

# Configuration
DEMO_DURATION=${1:-60}  # Default 60 seconds
PRODUCER_MODE=${2:-continuous}  # continuous or burst

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

log_info() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

log_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

log_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Check prerequisites
check_prerequisites() {
    log_info "Checking prerequisites..."
    
    if ! command -v docker &> /dev/null; then
        log_error "Docker is not installed or not in PATH"
        exit 1
    fi
    
    if ! command -v docker-compose &> /dev/null && ! docker compose version &> /dev/null; then
        log_error "Docker Compose is not installed or not in PATH"
        exit 1
    fi
    
    if ! command -v python3 &> /dev/null && ! command -v python &> /dev/null; then
        log_error "Python is not installed or not in PATH"
        exit 1
    fi
    
    log_success "Prerequisites check passed"
}

# Start infrastructure
start_infrastructure() {
    log_info "Starting infrastructure with Docker Compose..."
    
    cd infra
    
    # Stop any existing containers
    docker compose down --remove-orphans 2>/dev/null || true
    
    # Build and start services
    if docker compose up -d --build; then
        log_success "Infrastructure started successfully"
    else
        log_error "Failed to start infrastructure"
        exit 1
    fi
    
    cd ..
    
    # Wait for services to be ready
    log_info "Waiting for services to start..."
    sleep 10
    
    # Check backend health
    for i in {1..10}; do
        if curl -f http://localhost:8000/health > /dev/null 2>&1; then
            log_success "Backend is healthy"
            break
        fi
        if [ $i -eq 10 ]; then
            log_error "Backend health check failed after 10 attempts"
            show_logs
            exit 1
        fi
        log_info "Waiting for backend... (attempt $i/10)"
        sleep 3
    done
    
    # Check dashboard
    for i in {1..5}; do
        if curl -f http://localhost:3000 > /dev/null 2>&1; then
            log_success "Dashboard is accessible"
            break
        fi
        if [ $i -eq 5 ]; then
            log_warning "Dashboard may not be ready yet, but continuing..."
            break
        fi
        log_info "Waiting for dashboard... (attempt $i/5)"
        sleep 2
    done
}

# Install producer dependencies
setup_producer() {
    log_info "Setting up producer dependencies..."
    
    cd producer
    
    if python3 -c "import requests" 2>/dev/null || python -c "import requests" 2>/dev/null; then
        log_success "Producer dependencies already installed"
    else
        log_info "Installing requests library..."
        if python3 -m pip install requests 2>/dev/null || python -m pip install requests 2>/dev/null; then
            log_success "Producer dependencies installed"
        else
            log_error "Failed to install producer dependencies"
            exit 1
        fi
    fi
    
    cd ..
}

# Test API connectivity
test_connectivity() {
    log_info "Testing API connectivity..."
    
    # Test backend health
    if curl -f http://localhost:8000/health > /dev/null 2>&1; then
        log_success "Backend API is responding"
    else
        log_error "Backend API is not responding"
        show_logs
        exit 1
    fi
    
    # Test producer connectivity
    cd producer
    if python3 producer.py --test 2>/dev/null || python producer.py --test 2>/dev/null; then
        log_success "Producer can connect to backend"
    else
        log_error "Producer cannot connect to backend"
        exit 1
    fi
    cd ..
}

# Run producer
run_producer() {
    log_info "Starting producer in $PRODUCER_MODE mode for $DEMO_DURATION seconds..."
    
    cd producer
    
    if [ "$PRODUCER_MODE" = "burst" ]; then
        # Burst mode - send many metrics quickly
        python3 producer.py --mode burst --count 200 --interval 0.1 &
    else
        # Continuous mode
        python3 producer.py --mode continuous --duration $DEMO_DURATION &
    fi
    
    PRODUCER_PID=$!
    cd ..
    
    log_success "Producer started (PID: $PRODUCER_PID)"
    
    # Monitor progress
    log_info "Demo running... (Press Ctrl+C to stop early)"
    
    if [ "$PRODUCER_MODE" = "continuous" ]; then
        # Show progress for continuous mode
        for ((i=1; i<=DEMO_DURATION; i++)); do
            sleep 1
            if [ $((i % 10)) -eq 0 ]; then
                log_info "Demo progress: $i/$DEMO_DURATION seconds"
            fi
            
            # Check if producer is still running
            if ! kill -0 $PRODUCER_PID 2>/dev/null; then
                log_warning "Producer stopped unexpectedly"
                break
            fi
        done
    else
        # For burst mode, just wait for completion
        wait $PRODUCER_PID
    fi
    
    # Stop producer if still running
    if kill -0 $PRODUCER_PID 2>/dev/null; then
        log_info "Stopping producer..."
        kill $PRODUCER_PID 2>/dev/null || true
        wait $PRODUCER_PID 2>/dev/null || true
    fi
}

# Show demo results
show_results() {
    log_info "Gathering demo results..."
    
    # Get event count
    EVENT_COUNT=$(curl -s http://localhost:8000/events?limit=1000 2>/dev/null | python3 -c "import sys, json; data=json.load(sys.stdin); print(len(data.get('events', [])))" 2>/dev/null || echo "0")
    
    # Get system metrics
    METRICS=$(curl -s http://localhost:8000/metrics 2>/dev/null || echo '{}')
    
    echo ""
    echo "📊 DEMO RESULTS"
    echo "==============="
    echo "Total Events Generated: $EVENT_COUNT"
    echo "Dashboard URL: http://localhost:3000"
    echo "API Documentation: http://localhost:8000/docs"
    echo ""
    
    if [ "$EVENT_COUNT" -gt 0 ]; then
        log_success "Demo completed successfully! $EVENT_COUNT events were generated."
        log_info "Check the dashboard at http://localhost:3000 to see the results."
        
        # Show recent events
        echo ""
        echo "Recent Events:"
        curl -s http://localhost:8000/events?limit=5 2>/dev/null | python3 -c "
import sys, json
try:
    data = json.load(sys.stdin)
    events = data.get('events', [])
    for event in events[:5]:
        timestamp = event.get('timestamp', 0)
        service = event.get('service', 'unknown')
        metric = event.get('metric', 'unknown')
        value = event.get('value', 0)
        score = event.get('score', 0)
        resolved = '✅' if event.get('resolved') else '🚨'
        print(f'  {resolved} {service}.{metric} = {value:.2f} (score: {score:.3f})')
except:
    print('  Unable to parse events')
" 2>/dev/null || echo "  Unable to fetch recent events"
    else
        log_warning "No events were generated. This might indicate an issue with the producer or detection logic."
    fi
}

# Show service logs
show_logs() {
    log_info "Container logs (last 20 lines each):"
    echo ""
    
    echo "=== Backend Logs ==="
    docker logs --tail 20 selfheal_backend 2>/dev/null || echo "Backend logs not available"
    
    echo ""
    echo "=== Dashboard Logs ==="
    docker logs --tail 20 selfheal_dashboard 2>/dev/null || echo "Dashboard logs not available"
}

# Cleanup function
cleanup() {
    log_info "Cleaning up..."
    
    # Kill producer if running
    if [ ! -z "$PRODUCER_PID" ] && kill -0 $PRODUCER_PID 2>/dev/null; then
        kill $PRODUCER_PID 2>/dev/null || true
        wait $PRODUCER_PID 2>/dev/null || true
    fi
    
    # Stop Docker services
    cd infra 2>/dev/null && docker compose down > /dev/null 2>&1 || true
    
    log_success "Cleanup completed"
}

# Open browser (optional)
open_browser() {
    log_info "Opening dashboard in browser..."
    
    if command -v xdg-open > /dev/null; then
        xdg-open http://localhost:3000 > /dev/null 2>&1 &
    elif command -v open > /dev/null; then
        open http://localhost:3000 > /dev/null 2>&1 &
    else
        log_info "Please open http://localhost:3000 in your browser manually"
    fi
}

# Main demo function
run_demo() {
    echo "Demo Configuration:"
    echo "  Duration: $DEMO_DURATION seconds"
    echo "  Producer Mode: $PRODUCER_MODE"
    echo ""
    
    check_prerequisites
    start_infrastructure
    setup_producer
    test_connectivity
    
    # Open browser in background
    open_browser
    
    run_producer
    show_results
    
    log_info "Demo completed! Services are still running."
    log_info "Visit http://localhost:3000 to explore the dashboard."
    log_info "Run '$0 cleanup' to stop all services."
}

# Trap Ctrl+C
trap cleanup EXIT INT TERM

# Parse command line arguments
case "${1:-demo}" in
    "demo")
        run_demo
        ;;
    "cleanup")
        cleanup
        ;;
    "logs")
        show_logs
        ;;
    "status")
        log_info "Checking service status..."
        docker ps --filter name=selfheal
        ;;
    "help"|"-h"|"--help")
        echo "Usage: $0 [command] [duration] [mode]"
        echo ""
        echo "Commands:"
        echo "  demo      Run the complete demo (default)"
        echo "  cleanup   Stop all services and cleanup"
        echo "  logs      Show recent service logs"
        echo "  status    Show Docker container status"
        echo "  help      Show this help message"
        echo ""
        echo "Demo Arguments:"
        echo "  duration  Demo duration in seconds (default: 60)"
        echo "  mode      Producer mode: continuous|burst (default: continuous)"
        echo ""
        echo "Examples:"
        echo "  $0 demo 30 burst      # 30-second burst demo"
        echo "  $0 demo 120           # 2-minute continuous demo"
        echo "  $0 cleanup            # Stop all services"
        ;;
    *)
        # Assume first arg is duration, second is mode
        DEMO_DURATION=${1:-60}
        PRODUCER_MODE=${2:-continuous}
        run_demo
        ;;
esac