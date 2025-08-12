import React, { useState } from 'react';
import { format } from 'date-fns';
import { 
  ExclamationTriangleIcon, 
  CheckCircleIcon,
  WrenchScrewdriverIcon,
  EyeIcon,
  ChevronUpDownIcon
} from '@heroicons/react/24/outline';

const AlertsTable = ({ events, onRemediate }) => {
  const [sortField, setSortField] = useState('timestamp');
  const [sortDirection, setSortDirection] = useState('desc');
  const [selectedEvent, setSelectedEvent] = useState(null);

  // Sort events
  const sortedEvents = [...events].sort((a, b) => {
    const aValue = a[sortField];
    const bValue = b[sortField];
    
    if (sortDirection === 'asc') {
      return aValue > bValue ? 1 : -1;
    } else {
      return aValue < bValue ? 1 : -1;
    }
  });

  // Handle sort
  const handleSort = (field) => {
    if (sortField === field) {
      setSortDirection(sortDirection === 'asc' ? 'desc' : 'asc');
    } else {
      setSortField(field);
      setSortDirection('desc');
    }
  };

  // Format timestamp
  const formatTimestamp = (timestamp) => {
    try {
      return format(new Date(timestamp * 1000), 'MMM dd, HH:mm:ss');
    } catch (error) {
      return 'Invalid date';
    }
  };

  // Get severity badge
  const getSeverityBadge = (score) => {
    if (score >= 0.8) {
      return <span className="px-2 py-1 text-xs font-medium bg-red-100 text-red-800 rounded-full">Critical</span>;
    } else if (score >= 0.6) {
      return <span className="px-2 py-1 text-xs font-medium bg-orange-100 text-orange-800 rounded-full">High</span>;
    } else if (score >= 0.4) {
      return <span className="px-2 py-1 text-xs font-medium bg-yellow-100 text-yellow-800 rounded-full">Medium</span>;
    } else {
      return <span className="px-2 py-1 text-xs font-medium bg-blue-100 text-blue-800 rounded-full">Low</span>;
    }
  };

  // Get status badge
  const getStatusBadge = (event) => {
    if (event.resolved) {
      return (
        <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-green-100 text-green-800">
          <CheckCircleIcon className="w-3 h-3 mr-1" />
          Resolved
        </span>
      );
    } else {
      return (
        <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-red-100 text-red-800">
          <ExclamationTriangleIcon className="w-3 h-3 mr-1" />
          Active
        </span>
      );
    }
  };

  // Sort header component
  const SortHeader = ({ field, children }) => (
    <th 
      className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider cursor-pointer hover:bg-gray-50"
      onClick={() => handleSort(field)}
    >
      <div className="flex items-center space-x-1">
        <span>{children}</span>
        <ChevronUpDownIcon className="w-4 h-4" />
      </div>
    </th>
  );

  if (events.length === 0) {
    return (
      <div className="bg-white rounded-lg shadow">
        <div className="px-6 py-4 border-b border-gray-200">
          <h2 className="text-lg font-medium text-gray-900">Anomaly Events</h2>
        </div>
        <div className="p-12 text-center">
          <ExclamationTriangleIcon className="mx-auto h-12 w-12 text-gray-400" />
          <h3 className="mt-2 text-sm font-medium text-gray-900">No anomaly events</h3>
          <p className="mt-1 text-sm text-gray-500">
            Events will appear here when anomalies are detected.
          </p>
        </div>
      </div>
    );
  }

  return (
    <>
      <div className="bg-white rounded-lg shadow">
        <div className="px-6 py-4 border-b border-gray-200">
          <h2 className="text-lg font-medium text-gray-900">Anomaly Events ({events.length})</h2>
        </div>
        
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-gray-200">
            <thead className="bg-gray-50">
              <tr>
                <SortHeader field="timestamp">Time</SortHeader>
                <SortHeader field="service">Service</SortHeader>
                <SortHeader field="metric">Metric</SortHeader>
                <SortHeader field="value">Value</SortHeader>
                <SortHeader field="score">Score</SortHeader>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                  Severity
                </th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                  Status
                </th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                  Actions
                </th>
              </tr>
            </thead>
            <tbody className="bg-white divide-y divide-gray-200">
              {sortedEvents.map((event) => (
                <tr key={event.id} className="hover:bg-gray-50">
                  <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900">
                    {formatTimestamp(event.timestamp)}
                  </td>
                  <td className="px-6 py-4 whitespace-nowrap">
                    <div className="text-sm font-medium text-gray-900">{event.service}</div>
                    <div className="text-sm text-gray-500">{event.pod || 'N/A'}</div>
                  </td>
                  <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900">
                    {event.metric}
                  </td>
                  <td className="px-6 py-4 whitespace-nowrap">
                    <div className="text-sm font-medium text-gray-900">
                      {typeof event.value === 'number' ? event.value.toFixed(2) : event.value}
                    </div>
                  </td>
                  <td className="px-6 py-4 whitespace-nowrap">
                    <div className="text-sm font-medium text-gray-900">
                      {(event.score * 100).toFixed(1)}%
                    </div>
                  </td>
                  <td className="px-6 py-4 whitespace-nowrap">
                    {getSeverityBadge(event.score)}
                  </td>
                  <td className="px-6 py-4 whitespace-nowrap">
                    {getStatusBadge(event)}
                  </td>
                  <td className="px-6 py-4 whitespace-nowrap text-sm font-medium">
                    <div className="flex space-x-2">
                      <button
                        onClick={() => setSelectedEvent(event)}
                        className="text-blue-600 hover:text-blue-900 flex items-center"
                      >
                        <EyeIcon className="w-4 h-4 mr-1" />
                        View
                      </button>
                      {!event.resolved && (
                        <button
                          onClick={() => onRemediate(event.id)}
                          className="text-green-600 hover:text-green-900 flex items-center"
                        >
                          <WrenchScrewdriverIcon className="w-4 h-4 mr-1" />
                          Remediate
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Event Detail Modal */}
      {selectedEvent && (
        <div className="fixed inset-0 bg-gray-600 bg-opacity-50 overflow-y-auto h-full w-full z-50">
          <div className="relative top-20 mx-auto p-5 border w-11/12 md:w-3/4 lg:w-1/2 shadow-lg rounded-md bg-white">
            <div className="mt-3">
              <div className="flex items-center justify-between mb-4">
                <h3 className="text-lg font-medium text-gray-900">Event Details</h3>
                <button
                  onClick={() => setSelectedEvent(null)}
                  className="text-gray-400 hover:text-gray-600"
                >
                  <span className="sr-only">Close</span>
                  ✕
                </button>
              </div>
              
              <div className="space-y-4">
                <div className="grid grid-cols-2 gap-4">
                  <div>
                    <label className="block text-sm font-medium text-gray-700">Event ID</label>
                    <p className="mt-1 text-sm text-gray-900 font-mono">{selectedEvent.id}</p>
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-gray-700">Timestamp</label>
                    <p className="mt-1 text-sm text-gray-900">{formatTimestamp(selectedEvent.timestamp)}</p>
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-gray-700">Service</label>
                    <p className="mt-1 text-sm text-gray-900">{selectedEvent.service}</p>
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-gray-700">Metric</label>
                    <p className="mt-1 text-sm text-gray-900">{selectedEvent.metric}</p>
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-gray-700">Value</label>
                    <p className="mt-1 text-sm text-gray-900 font-semibold text-red-600">
                      {typeof selectedEvent.value === 'number' ? selectedEvent.value.toFixed(2) : selectedEvent.value}
                    </p>
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-gray-700">Anomaly Score</label>
                    <p className="mt-1 text-sm text-gray-900">
                      {(selectedEvent.score * 100).toFixed(1)}% ({getSeverityBadge(selectedEvent.score)})
                    </p>
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-gray-700">Model</label>
                    <p className="mt-1 text-sm text-gray-900">{selectedEvent.model || 'N/A'}</p>
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-gray-700">Status</label>
                    <p className="mt-1">{getStatusBadge(selectedEvent)}</p>
                  </div>
                </div>
                
                {selectedEvent.window && selectedEvent.window.length > 0 && (
                  <div>
                    <label className="block text-sm font-medium text-gray-700">Window Values</label>
                    <div className="mt-1 p-3 bg-gray-50 rounded-md">
                      <div className="flex flex-wrap gap-1">
                        {selectedEvent.window.map((value, index) => (
                          <span
                            key={index}
                            className={`inline-block px-2 py-1 text-xs rounded ${
                              index === selectedEvent.window.length - 1
                                ? 'bg-red-100 text-red-800 font-semibold'
                                : 'bg-gray-200 text-gray-700'
                            }`}
                          >
                            {typeof value === 'number' ? value.toFixed(2) : value}
                          </span>
                        ))}
                      </div>
                      <p className="text-xs text-gray-500 mt-2">
                        Latest value highlighted in red. Window size: {selectedEvent.window.length}
                      </p>
                    </div>
                  </div>
                )}
                
                <div>
                  <label className="block text-sm font-medium text-gray-700">Action Suggested</label>
                  <p className="mt-1 text-sm text-gray-900">{selectedEvent.action_suggested || 'None'}</p>
                </div>
                
                {selectedEvent.action_taken && (
                  <div>
                    <label className="block text-sm font-medium text-gray-700">Action Taken</label>
                    <p className="mt-1 text-sm text-green-600 font-medium">{selectedEvent.action_taken}</p>
                  </div>
                )}
                
                {selectedEvent.notes && (
                  <div>
                    <label className="block text-sm font-medium text-gray-700">Notes</label>
                    <p className="mt-1 text-sm text-gray-900">{selectedEvent.notes}</p>
                  </div>
                )}
              </div>
              
              <div className="mt-6 flex justify-between">
                <button
                  onClick={() => setSelectedEvent(null)}
                  className="px-4 py-2 bg-gray-300 text-gray-700 rounded-md hover:bg-gray-400 focus:outline-none focus:ring-2 focus:ring-gray-500"
                >
                  Close
                </button>
                {!selectedEvent.resolved && (
                  <button
                    onClick={() => {
                      onRemediate(selectedEvent.id);
                      setSelectedEvent(null);
                    }}
                    className="px-4 py-2 bg-green-600 text-white rounded-md hover:bg-green-700 focus:outline-none focus:ring-2 focus:ring-green-500"
                  >
                    <WrenchScrewdriverIcon className="w-4 h-4 mr-2 inline" />
                    Remediate Now
                  </button>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </>
  );
};

export default AlertsTable;