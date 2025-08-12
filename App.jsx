import React, { useState, useEffect } from 'react';
import { Toaster, toast } from 'react-hot-toast';
import { 
  ExclamationTriangleIcon, 
  CheckCircleIcon,
  ClockIcon,
  CpuChipIcon,
  ChartBarIcon,
  WrenchScrewdriverIcon
} from '@heroicons/react/24/outline';
import AlertsTable from './components/AlertsTable';

// Configuration
const API_HOST = import.meta.env.VITE_API_HOST || 'http://localhost:8000';
const WS_HOST = import.meta.env.VITE_WS_HOST || 'ws://localhost:8000';

function App() {
  // State management
  const [events, setEvents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [wsConnected, setWsConnected] = useState(false);
  const [stats, setStats] = useState({
    totalEvents: 0,
    activeDetectors: 0,
    wsConnections: 0
  });
  const [filter, setFilter] = useState({
    service: '',
    limit: 100
  });

  // WebSocket connection
  useEffect(() => {
    let ws = null;
    
    const connectWebSocket = () => {
      try {
        ws = new WebSocket(`${WS_HOST}/ws/alerts`);
        
        ws.onopen = () => {
          console.log('WebSocket connected');
          setWsConnected(true);
          toast.success('Connected to real-time alerts');
        };
        
        ws.onmessage = (event) => {
          try {
            const anomalyEvent = JSON.parse(event.data);
            console.log('New anomaly event:', anomalyEvent);
            
            // Add to events list at the top
            setEvents(prev => [anomalyEvent, ...prev.slice(0, 99)]); // Keep last 100
            
            // Show toast notification
            toast.error(
              `🚨 Anomaly: ${anomalyEvent.service}.${anomalyEvent.metric} = ${anomalyEvent.value}`,
              { duration: 5000 }
            );
          } catch (err) {
            console.error('Error parsing WebSocket message:', err);
          }
        };
        
        ws.onclose = () => {
          console.log('WebSocket disconnected');
          setWsConnected(false);
          
          // Attempt to reconnect after 5 seconds
          setTimeout(connectWebSocket, 5000);
        };
        
        ws.onerror = (error) => {
          console.error('WebSocket error:', error);
          setWsConnected(false);
        };
        
      } catch (error) {
        console.error('Failed to create WebSocket connection:', error);
        setTimeout(connectWebSocket, 5000);
      }
    };
    
    connectWebSocket();
    
    // Cleanup on unmount
    return () => {
      if (ws) {
        ws.close();
      }
    };
  }, []);

  // Fetch initial events
  const fetchEvents = async () => {
    try {
      const params = new URLSearchParams();
      params.append('limit', filter.limit.toString());
      if (filter.service) {
        params.append('service', filter.service);
      }
      
      const response = await fetch(`${API_HOST}/events?${params}`);
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      
      const data = await response.json();
      setEvents(data.events || []);
      setLoading(false);
    } catch (error) {
      console.error('Error fetching events:', error);
      toast.error('Failed to fetch events');
      setLoading(false);
    }
  };

  // Fetch system metrics
  const fetchStats = async () => {
    try {
      const response = await fetch(`${API_HOST}/metrics`);
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      
      const data = await response.json();
      setStats({
        totalEvents: data.total_events || 0,
        activeDetectors: data.active_detectors || 0,
        wsConnections: data.websocket_connections || 0
      });
    } catch (error) {
      console.error('Error fetching stats:', error);
    }
  };

  // Initial data fetch
  useEffect(() => {
    fetchEvents();
    fetchStats();
  }, [filter]);

  // Periodic stats refresh
  useEffect(() => {
    const interval = setInterval(fetchStats, 30000); // Every 30 seconds
    return () => clearInterval(interval);
  }, []);

  // Handle remediation
  const handleRemediate = async (eventId) => {
    try {
      const response = await fetch(`${API_HOST}/remediate`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          event_id: eventId,
          action: 'simulate_restart',
          initiator: 'user'
        })
      });

      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      
      const result = await response.json();
      
      // Update the event in the list
      setEvents(prev => prev.map(event => 
        event.id === eventId 
          ? { ...event, action_taken: 'simulate_restart', resolved: true }
          : event
      ));
      
      toast.success(`Remediation successful: ${result.action}`);
      
    } catch (error) {
      console.error('Remediation error:', error);
      toast.error('Remediation failed');
    }
  };

  // Get unique services for filter
  const uniqueServices = [...new Set(events.map(e => e.service))];

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-50 flex items-center justify-center">
        <div className="text-center">
          <div className="animate-spin rounded-full h-32 w-32 border-b-2 border-blue-600 mx-auto"></div>
          <p className="mt-4 text-gray-600">Loading dashboard...</p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-50">
      <Toaster position="top-right" />
      
      {/* Header */}
      <header className="bg-white shadow">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex justify-between items-center py-6">
            <div>
              <h1 className="text-3xl font-bold text-gray-900 flex items-center">
                <CpuChipIcon className="h-8 w-8 mr-3 text-blue-600" />
                Self-Healing System Dashboard
              </h1>
              <p className="text-gray-600 mt-1">Real-time anomaly detection and auto-remediation</p>
            </div>
            
            {/* Connection Status */}
            <div className="flex items-center space-x-4">
              <div className={`flex items-center px-3 py-1 rounded-full text-sm font-medium ${
                wsConnected 
                  ? 'bg-green-100 text-green-800' 
                  : 'bg-red-100 text-red-800'
              }`}>
                <div className={`w-2 h-2 rounded-full mr-2 ${
                  wsConnected ? 'bg-green-500' : 'bg-red-500'
                }`}></div>
                {wsConnected ? 'Connected' : 'Disconnected'}
              </div>
            </div>
          </div>
        </div>
      </header>

      {/* Stats Cards */}
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <div className="grid grid-cols-1 md:grid-cols-4 gap-6 mb-8">
          
          {/* Total Events */}
          <div className="bg-white rounded-lg shadow p-6">
            <div className="flex items-center">
              <div className="p-2 bg-blue-100 rounded-lg">
                <ChartBarIcon className="h-6 w-6 text-blue-600" />
              </div>
              <div className="ml-4">
                <p className="text-sm font-medium text-gray-600">Total Events</p>
                <p className="text-2xl font-semibold text-gray-900">{stats.totalEvents}</p>
              </div>
            </div>
          </div>

          {/* Active Anomalies */}
          <div className="bg-white rounded-lg shadow p-6">
            <div className="flex items-center">
              <div className="p-2 bg-red-100 rounded-lg">
                <ExclamationTriangleIcon className="h-6 w-6 text-red-600" />
              </div>
              <div className="ml-4">
                <p className="text-sm font-medium text-gray-600">Unresolved</p>
                <p className="text-2xl font-semibold text-gray-900">
                  {events.filter(e => !e.resolved).length}
                </p>
              </div>
            </div>
          </div>

          {/* Active Detectors */}
          <div className="bg-white rounded-lg shadow p-6">
            <div className="flex items-center">
              <div className="p-2 bg-green-100 rounded-lg">
                <CpuChipIcon className="h-6 w-6 text-green-600" />
              </div>
              <div className="ml-4">
                <p className="text-sm font-medium text-gray-600">Active Detectors</p>
                <p className="text-2xl font-semibold text-gray-900">{stats.activeDetectors}</p>
              </div>
            </div>
          </div>

          {/* Resolved Events */}
          <div className="bg-white rounded-lg shadow p-6">
            <div className="flex items-center">
              <div className="p-2 bg-purple-100 rounded-lg">
                <CheckCircleIcon className="h-6 w-6 text-purple-600" />
              </div>
              <div className="ml-4">
                <p className="text-sm font-medium text-gray-600">Resolved</p>
                <p className="text-2xl font-semibold text-gray-900">
                  {events.filter(e => e.resolved).length}
                </p>
              </div>
            </div>
          </div>
        </div>

        {/* Filters */}
        <div className="bg-white rounded-lg shadow mb-6">
          <div className="px-6 py-4 border-b border-gray-200">
            <h2 className="text-lg font-medium text-gray-900">Filters</h2>
          </div>
          <div className="px-6 py-4">
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              
              {/* Service Filter */}
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-2">
                  Service
                </label>
                <select
                  value={filter.service}
                  onChange={(e) => setFilter(prev => ({ ...prev, service: e.target.value }))}
                  className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                >
                  <option value="">All Services</option>
                  {uniqueServices.map(service => (
                    <option key={service} value={service}>{service}</option>
                  ))}
                </select>
              </div>

              {/* Limit Filter */}
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-2">
                  Limit
                </label>
                <select
                  value={filter.limit}
                  onChange={(e) => setFilter(prev => ({ ...prev, limit: parseInt(e.target.value) }))}
                  className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                >
                  <option value={50}>50 events</option>
                  <option value={100}>100 events</option>
                  <option value={200}>200 events</option>
                </select>
              </div>

              {/* Refresh Button */}
              <div className="flex items-end">
                <button
                  onClick={fetchEvents}
                  className="w-full px-4 py-2 bg-blue-600 text-white rounded-md hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-500"
                >
                  Refresh Events
                </button>
              </div>
            </div>
          </div>
        </div>

        {/* Events Table */}
        <AlertsTable 
          events={events} 
          onRemediate={handleRemediate}
        />
      </div>
    </div>
  );
}

export default App;