"""
Database layer for self-healing system using SQLite.

Handles persistence of anomaly events and remediation actions with thread-safe operations.
"""

import sqlite3
import json
import logging
import os
from typing import Dict, List, Optional
from contextlib import contextmanager
from datetime import datetime, timedelta
import uuid

logger = logging.getLogger(__name__)


class DatabaseManager:
    """
    SQLite database manager for events and actions persistence.
    
    Provides thread-safe operations and automatic table creation.
    """
    
    def __init__(self, db_path: str = "./data/events.db"):
        """
        Initialize database manager and create tables if they don't exist.
        
        Args:
            db_path: Path to SQLite database file
        """
        self.db_path = db_path
        
        # Ensure data directory exists
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        
        # Initialize database tables
        self._init_tables()
        
        logger.info(f"DatabaseManager initialized with database at {db_path}")
    
    @contextmanager
    def get_connection(self):
        """
        Context manager for database connections.
        Ensures proper connection cleanup and error handling.
        """
        conn = None
        try:
            conn = sqlite3.connect(self.db_path, timeout=30.0)
            conn.row_factory = sqlite3.Row  # Enable dict-like access
            yield conn
        except Exception as e:
            if conn:
                conn.rollback()
            logger.error(f"Database error: {e}")
            raise
        finally:
            if conn:
                conn.close()
    
    def _init_tables(self) -> None:
        """Create database tables if they don't exist."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            
            # Create events table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS events (
                    id TEXT PRIMARY KEY,
                    timestamp INTEGER NOT NULL,
                    service TEXT NOT NULL,
                    metric TEXT NOT NULL,
                    value REAL NOT NULL,
                    window TEXT NOT NULL,
                    score REAL NOT NULL,
                    model TEXT NOT NULL,
                    action_suggested TEXT,
                    action_taken TEXT,
                    notes TEXT,
                    resolved BOOLEAN DEFAULT FALSE,
                    created_at INTEGER DEFAULT (strftime('%s', 'now'))
                )
            """)
            
            # Create actions table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS actions (
                    id TEXT PRIMARY KEY,
                    event_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    timestamp INTEGER NOT NULL,
                    result TEXT,
                    initiator TEXT DEFAULT 'system',
                    created_at INTEGER DEFAULT (strftime('%s', 'now')),
                    FOREIGN KEY (event_id) REFERENCES events (id)
                )
            """)
            
            # Create indices for better performance
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_events_service ON events(service)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_events_timestamp ON events(timestamp)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_actions_event_id ON actions(event_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_actions_timestamp ON actions(timestamp)")
            
            conn.commit()
            logger.info("Database tables initialized successfully")


def save_event(event_dict: Dict) -> str:
    """
    Save anomaly event to database.
    
    Args:
        event_dict: Dictionary containing event data
        
    Returns:
        Event ID (UUID)
        
    Example:
        event = {
            "timestamp": 1690000003,
            "service": "orders-api",
            "metric": "latency_ms", 
            "value": 950,
            "window": [120,130,115,950],
            "score": 0.85,
            "model": "isoforest_v1",
            "action_suggested": "simulate_restart",
            "notes": "spike > 3*std"
        }
        event_id = save_event(event)
    """
    db = DatabaseManager()
    
    # Generate UUID if not provided
    event_id = event_dict.get('id', str(uuid.uuid4()))
    
    # Serialize window array to JSON string
    window_json = json.dumps(event_dict.get('window', []))
    
    with db.get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO events (
                id, timestamp, service, metric, value, window, score, model,
                action_suggested, action_taken, notes, resolved
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            event_id,
            event_dict.get('timestamp', int(datetime.now().timestamp())),
            event_dict['service'],
            event_dict['metric'],
            event_dict['value'],
            window_json,
            event_dict['score'],
            event_dict.get('model', 'isoforest_v1'),
            event_dict.get('action_suggested'),
            event_dict.get('action_taken'),
            event_dict.get('notes'),
            event_dict.get('resolved', False)
        ))
        conn.commit()
    
    logger.info(f"Event {event_id} saved for service {event_dict['service']}")
    return event_id


def save_action(action_dict: Dict) -> str:
    """
    Save remediation action to database.
    
    Args:
        action_dict: Dictionary containing action data
        
    Returns:
        Action ID (UUID)
        
    Example:
        action = {
            "event_id": "uuid-v4",
            "action": "simulate_restart",
            "result": "success",
            "initiator": "user"
        }
        action_id = save_action(action)
    """
    db = DatabaseManager()
    
    # Generate UUID if not provided
    action_id = action_dict.get('id', str(uuid.uuid4()))
    
    with db.get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO actions (
                id, event_id, action, timestamp, result, initiator
            ) VALUES (?, ?, ?, ?, ?, ?)
        """, (
            action_id,
            action_dict['event_id'],
            action_dict['action'],
            action_dict.get('timestamp', int(datetime.now().timestamp())),
            action_dict.get('result'),
            action_dict.get('initiator', 'system')
        ))
        conn.commit()
    
    logger.info(f"Action {action_id} saved for event {action_dict['event_id']}")
    return action_id


def get_events(limit: int = 100, service: Optional[str] = None) -> List[Dict]:
    """
    Retrieve events from database.
    
    Args:
        limit: Maximum number of events to return
        service: Optional service filter
        
    Returns:
        List of event dictionaries
        
    Example:
        # Get last 50 events
        events = get_events(limit=50)
        
        # Get events for specific service
        events = get_events(service="orders-api")
    """
    db = DatabaseManager()
    
    with db.get_connection() as conn:
        cursor = conn.cursor()
        
        # Build query with optional service filter
        query = "SELECT * FROM events"
        params = []
        
        if service:
            query += " WHERE service = ?"
            params.append(service)
        
        query += " ORDER BY timestamp DESC LIMIT ?"
        params.append(limit)
        
        cursor.execute(query, params)
        rows = cursor.fetchall()
        
        # Convert rows to dictionaries and parse JSON fields
        events = []
        for row in rows:
            event = dict(row)
            # Parse window JSON back to list
            event['window'] = json.loads(event['window'])
            events.append(event)
        
        logger.debug(f"Retrieved {len(events)} events (limit={limit}, service={service})")
        return events


def get_actions(event_id: Optional[str] = None, limit: int = 100) -> List[Dict]:
    """
    Retrieve actions from database.
    
    Args:
        event_id: Optional event ID filter
        limit: Maximum number of actions to return
        
    Returns:
        List of action dictionaries
    """
    db = DatabaseManager()
    
    with db.get_connection() as conn:
        cursor = conn.cursor()
        
        query = "SELECT * FROM actions"
        params = []
        
        if event_id:
            query += " WHERE event_id = ?"
            params.append(event_id)
        
        query += " ORDER BY timestamp DESC LIMIT ?"
        params.append(limit)
        
        cursor.execute(query, params)
        rows = cursor.fetchall()
        
        actions = [dict(row) for row in rows]
        logger.debug(f"Retrieved {len(actions)} actions for event_id={event_id}")
        return actions


def update_event(event_id: str, updates: Dict) -> bool:
    """
    Update an existing event record.
    
    Args:
        event_id: Event ID to update
        updates: Dictionary of fields to update
        
    Returns:
        True if update was successful
        
    Example:
        # Mark event as resolved
        update_event(event_id, {"resolved": True, "notes": "Fixed manually"})
    """
    db = DatabaseManager()
    
    if not updates:
        return False
    
    # Build dynamic update query
    set_clauses = []
    params = []
    
    for field, value in updates.items():
        if field in ['action_taken', 'notes', 'resolved']:
            set_clauses.append(f"{field} = ?")
            params.append(value)
    
    if not set_clauses:
        logger.warning(f"No valid fields to update for event {event_id}")
        return False
    
    params.append(event_id)
    
    with db.get_connection() as conn:
        cursor = conn.cursor()
        query = f"UPDATE events SET {', '.join(set_clauses)} WHERE id = ?"
        cursor.execute(query, params)
        
        success = cursor.rowcount > 0
        conn.commit()
    
    if success:
        logger.info(f"Event {event_id} updated successfully")
    else:
        logger.warning(f"Event {event_id} not found for update")
    
    return success


def get_recent_actions(service: str, action_type: str, minutes: int = 15) -> List[Dict]:
    """
    Get recent actions for a service within specified time window.
    Used for implementing cooldown policies.
    
    Args:
        service: Service name
        action_type: Action type (e.g., "simulate_restart")
        minutes: Time window in minutes
        
    Returns:
        List of recent actions
    """
    db = DatabaseManager()
    
    # Calculate timestamp threshold
    threshold = int((datetime.now() - timedelta(minutes=minutes)).timestamp())
    
    with db.get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT a.* FROM actions a
            JOIN events e ON a.event_id = e.id
            WHERE e.service = ? AND a.action = ? AND a.timestamp >= ?
            ORDER BY a.timestamp DESC
        """, (service, action_type, threshold))
        
        rows = cursor.fetchall()
        actions = [dict(row) for row in rows]
        
        logger.debug(f"Found {len(actions)} recent {action_type} actions for {service}")
        return actions


# Initialize database on module import
_db_manager = None

def init_database(db_path: str = "./data/events.db") -> DatabaseManager:
    """Initialize database manager singleton."""
    global _db_manager
    if _db_manager is None:
        _db_manager = DatabaseManager(db_path)
    return _db_manager