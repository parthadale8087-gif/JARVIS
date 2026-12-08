"""
Memory Manager for JARVIS.
Handles persistent storage of conversations, preferences, and learned information.
Uses SQLite with optional encryption.
"""

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from dataclasses import dataclass, asdict
import hashlib

from application.config_loader import get_config
from application.logging_setup import get_logger

logger = get_logger(__name__)


@dataclass
class ConversationEntry:
    """A single conversation exchange."""
    id: Optional[int] = None
    timestamp: str = ""
    user_input: str = ""
    assistant_response: str = ""
    intent: str = ""
    success: bool = True
    metadata: str = "{}"


@dataclass
class LongTermMemory:
    """A long-term memory entry."""
    id: Optional[int] = None
    key: str = ""
    value: str = ""
    category: str = "general"
    confidence: float = 1.0
    created_at: str = ""
    updated_at: str = ""
    access_count: int = 0
    tags: str = "[]"


@dataclass
class UserPreference:
    """A user preference setting."""
    id: Optional[int] = None
    key: str = ""
    value: str = ""
    category: str = "general"
    source: str = "explicit"  # explicit, inferred, learned
    confidence: float = 1.0
    created_at: str = ""
    updated_at: str = ""


class MemoryManager:
    """Manages all persistent memory for JARVIS."""

    def __init__(self, config=None):
        self.config = config or get_config()
        self.db_path = Path(self.config.memory.database_path).expanduser().resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._local = threading.local()
        self._lock = threading.RLock()
        self._initialized = False

    @property
    def _conn(self) -> sqlite3.Connection:
        """Get thread-local database connection."""
        if not hasattr(self._local, 'conn') or self._local.conn is None:
            self._local.conn = sqlite3.connect(
                str(self.db_path),
                check_same_thread=False,
                timeout=30.0
            )
            self._local.conn.row_factory = sqlite3.Row
            # Enable WAL mode for better concurrency
            self._local.conn.execute('PRAGMA journal_mode=WAL')
            self._local.conn.execute('PRAGMA foreign_keys=ON')
        return self._local.conn

    @contextmanager
    def transaction(self):
        """Context manager for database transactions."""
        conn = self._conn
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise

    async def initialize(self) -> None:
        """Initialize database schema."""
        with self._lock:
            with self.transaction() as conn:
                # Conversations table
                conn.execute('''
                    CREATE TABLE IF NOT EXISTS conversations (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        timestamp TEXT NOT NULL,
                        user_input TEXT NOT NULL,
                        assistant_response TEXT NOT NULL,
                        intent TEXT DEFAULT '',
                        success BOOLEAN DEFAULT 1,
                        metadata TEXT DEFAULT '{}'
                    )
                ''')
                conn.execute('CREATE INDEX IF NOT EXISTS idx_conversations_timestamp ON conversations(timestamp)')

                # Long-term memories table
                conn.execute('''
                    CREATE TABLE IF NOT EXISTS long_term_memories (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        key TEXT UNIQUE NOT NULL,
                        value TEXT NOT NULL,
                        category TEXT DEFAULT 'general',
                        confidence REAL DEFAULT 1.0,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        access_count INTEGER DEFAULT 0,
                        tags TEXT DEFAULT '[]'
                    )
                ''')
                conn.execute('CREATE INDEX IF NOT EXISTS idx_ltm_category ON long_term_memories(category)')
                conn.execute('CREATE INDEX IF NOT EXISTS idx_ltm_key ON long_term_memories(key)')

                # User preferences table
                conn.execute('''
                    CREATE TABLE IF NOT EXISTS user_preferences (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        key TEXT UNIQUE NOT NULL,
                        value TEXT NOT NULL,
                        category TEXT DEFAULT 'general',
                        source TEXT DEFAULT 'explicit',
                        confidence REAL DEFAULT 1.0,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    )
                ''')
                conn.execute('CREATE INDEX IF NOT EXISTS idx_prefs_category ON user_preferences(category)')

                # Command history for analytics
                conn.execute('''
                    CREATE TABLE IF NOT EXISTS command_history (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        timestamp TEXT NOT NULL,
                        command TEXT NOT NULL,
                        intent TEXT NOT NULL,
                        success BOOLEAN NOT NULL,
                        duration_ms INTEGER DEFAULT 0,
                        error TEXT DEFAULT ''
                    )
                ''')
                conn.execute('CREATE INDEX IF NOT EXISTS idx_cmd_timestamp ON command_history(timestamp)')
                conn.execute('CREATE INDEX IF NOT EXISTS idx_cmd_intent ON command_history(intent)')

                # Pending clarifications for ambiguous commands
                conn.execute('''
                    CREATE TABLE IF NOT EXISTS pending_clarifications (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        session_id TEXT NOT NULL,
                        original_query TEXT NOT NULL,
                        options TEXT NOT NULL,
                        selected_option INTEGER DEFAULT -1,
                        created_at TEXT NOT NULL,
                        expires_at TEXT NOT NULL
                    )
                ''')

            self._initialized = True
            logger.info(f"Memory database initialized at {self.db_path}")
            return True

    async def shutdown(self) -> None:
        """Close database connections."""
        with self._lock:
            if hasattr(self._local, 'conn') and self._local.conn:
                self._local.conn.close()
                self._local.conn = None
        logger.info("Memory system shutdown complete")

    # --- Conversation History ---

    def add_conversation(self, user_input: str, assistant_response: str, 
                         intent: str = "", success: bool = True, 
                         metadata: Optional[Dict] = None) -> int:
        """Add a conversation entry."""
        now = datetime.now().isoformat()
        meta = json.dumps(metadata or {})
        
        with self.transaction() as conn:
            cursor = conn.execute('''
                INSERT INTO conversations (timestamp, user_input, assistant_response, intent, success, metadata)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (now, user_input, assistant_response, intent, success, meta))
            return cursor.lastrowid

    def get_recent_conversations(self, limit: int = 10) -> List[ConversationEntry]:
        """Get recent conversation history."""
        with self.transaction() as conn:
            rows = conn.execute('''
                SELECT * FROM conversations ORDER BY timestamp DESC LIMIT ?
            ''', (limit,)).fetchall()
        
        return [ConversationEntry(**dict(row)) for row in reversed(rows)]

    def get_conversation_context(self, max_entries: int = 5) -> str:
        """Get formatted conversation context for LLM."""
        entries = self.get_recent_conversations(max_entries)
        if not entries:
            return ""
        
        lines = []
        for entry in entries:
            lines.append(f"User: {entry.user_input}")
            lines.append(f"Assistant: {entry.assistant_response}")
        return "\n".join(lines)

    def clear_conversation_history(self) -> int:
        """Clear all conversation history. Returns count of deleted entries."""
        with self.transaction() as conn:
            cursor = conn.execute('DELETE FROM conversations')
            return cursor.rowcount

    # --- Long-term Memories ---

    def set_memory(self, key: str, value: str, category: str = "general",
                   confidence: float = 1.0, tags: Optional[List[str]] = None) -> bool:
        """Store or update a long-term memory."""
        now = datetime.now().isoformat()
        tags_json = json.dumps(tags or [])
        
        with self.transaction() as conn:
            # Check if exists
            existing = conn.execute(
                'SELECT id, access_count FROM long_term_memories WHERE key = ?', (key,)
            ).fetchone()
            
            if existing:
                conn.execute('''
                    UPDATE long_term_memories 
                    SET value = ?, category = ?, confidence = ?, updated_at = ?, tags = ?
                    WHERE key = ?
                ''', (value, category, confidence, now, tags_json, key))
            else:
                conn.execute('''
                    INSERT INTO long_term_memories (key, value, category, confidence, created_at, updated_at, tags)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                ''', (key, value, category, confidence, now, now, tags_json))
        return True

    def get_memory(self, key: str, default: Any = None) -> Any:
        """Retrieve a long-term memory by key."""
        with self.transaction() as conn:
            row = conn.execute('''
                SELECT value, access_count FROM long_term_memories WHERE key = ?
            ''', (key,)).fetchone()
            
            if row:
                # Increment access count
                conn.execute('''
                    UPDATE long_term_memories SET access_count = access_count + 1 WHERE key = ?
                ''', (key,))
                return row['value']
        return default

    def get_memories_by_category(self, category: str, limit: int = 50) -> List[LongTermMemory]:
        """Get all memories in a category."""
        with self.transaction() as conn:
            rows = conn.execute('''
                SELECT * FROM long_term_memories WHERE category = ? ORDER BY access_count DESC LIMIT ?
            ''', (category, limit)).fetchall()
        
        return [LongTermMemory(**dict(row)) for row in rows]

    def search_memories(self, query: str, limit: int = 10) -> List[LongTermMemory]:
        """Search memories by key or value (simple text search)."""
        with self.transaction() as conn:
            rows = conn.execute('''
                SELECT * FROM long_term_memories 
                WHERE key LIKE ? OR value LIKE ?
                ORDER BY access_count DESC LIMIT ?
            ''', (f'%{query}%', f'%{query}%', limit)).fetchall()
        
        return [LongTermMemory(**dict(row)) for row in rows]

    def delete_memory(self, key: str) -> bool:
        """Delete a memory by key."""
        with self.transaction() as conn:
            cursor = conn.execute('DELETE FROM long_term_memories WHERE key = ?', (key,))
            return cursor.rowcount > 0

    # --- User Preferences ---

    def set_preference(self, key: str, value: str, category: str = "general",
                       source: str = "explicit", confidence: float = 1.0) -> bool:
        """Set a user preference."""
        now = datetime.now().isoformat()
        
        with self.transaction() as conn:
            existing = conn.execute(
                'SELECT id FROM user_preferences WHERE key = ?', (key,)
            ).fetchone()
            
            if existing:
                conn.execute('''
                    UPDATE user_preferences 
                    SET value = ?, category = ?, source = ?, confidence = ?, updated_at = ?
                    WHERE key = ?
                ''', (value, category, source, confidence, now, key))
            else:
                conn.execute('''
                    INSERT INTO user_preferences (key, value, category, source, confidence, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                ''', (key, value, category, source, confidence, now, now))
        return True

    def get_preference(self, key: str, default: Any = None) -> Any:
        """Get a user preference."""
        with self.transaction() as conn:
            row = conn.execute('SELECT value FROM user_preferences WHERE key = ?', (key,)).fetchone()
            return row['value'] if row else default

    def get_preferences_by_category(self, category: str) -> List[UserPreference]:
        """Get all preferences in a category."""
        with self.transaction() as conn:
            rows = conn.execute('''
                SELECT * FROM user_preferences WHERE category = ?
            ''', (category,)).fetchall()
        
        return [UserPreference(**dict(row)) for row in rows]

    def delete_preference(self, key: str) -> bool:
        """Delete a preference."""
        with self.transaction() as conn:
            cursor = conn.execute('DELETE FROM user_preferences WHERE key = ?', (key,))
            return cursor.rowcount > 0

    # --- Command History / Analytics ---

    def log_command(self, command: str, intent: str, success: bool, 
                    duration_ms: int = 0, error: str = "") -> int:
        """Log a command execution for analytics."""
        now = datetime.now().isoformat()
        
        with self.transaction() as conn:
            cursor = conn.execute('''
                INSERT INTO command_history (timestamp, command, intent, success, duration_ms, error)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (now, command, intent, success, duration_ms, error))
            return cursor.lastrowid

    def get_command_stats(self, days: int = 7) -> Dict[str, Any]:
        """Get command execution statistics."""
        from datetime import timedelta
        cutoff = (datetime.now() - timedelta(days=days)).isoformat()
        
        with self.transaction() as conn:
            total = conn.execute('''
                SELECT COUNT(*) as cnt FROM command_history WHERE timestamp > ?
            ''', (cutoff,)).fetchone()['cnt']
            
            success = conn.execute('''
                SELECT COUNT(*) as cnt FROM command_history WHERE timestamp > ? AND success = 1
            ''', (cutoff,)).fetchone()['cnt']
            
            by_intent = conn.execute('''
                SELECT intent, COUNT(*) as cnt, 
                       SUM(CASE WHEN success = 1 THEN 1 ELSE 0 END) as success_cnt
                FROM command_history WHERE timestamp > ?
                GROUP BY intent ORDER BY cnt DESC
            ''', (cutoff,)).fetchall()
        
        return {
            'total_commands': total,
            'successful_commands': success,
            'success_rate': success / total if total > 0 else 0,
            'by_intent': [dict(row) for row in by_intent]
        }

    # --- Pending Clarifications ---

    def store_clarification(self, session_id: str, original_query: str, 
                           options: List[str], expires_in_seconds: int = 300) -> int:
        """Store a pending clarification for ambiguous commands."""
        from datetime import timedelta
        now = datetime.now().isoformat()
        expires = (datetime.now() + timedelta(seconds=expires_in_seconds)).isoformat()
        options_json = json.dumps(options)
        
        with self.transaction() as conn:
            cursor = conn.execute('''
                INSERT INTO pending_clarifications (session_id, original_query, options, created_at, expires_at)
                VALUES (?, ?, ?, ?, ?)
            ''', (session_id, original_query, options_json, now, expires))
            return cursor.lastrowid

    def get_pending_clarification(self, session_id: str) -> Optional[Dict]:
        """Get a pending clarification by session ID."""
        with self.transaction() as conn:
            row = conn.execute('''
                SELECT * FROM pending_clarifications 
                WHERE session_id = ? AND expires_at > datetime('now') AND selected_option = -1
                ORDER BY created_at DESC LIMIT 1
            ''', (session_id,)).fetchone()
            
            if row:
                return {
                    'id': row['id'],
                    'original_query': row['original_query'],
                    'options': json.loads(row['options']),
                    'selected_option': row['selected_option']
                }
        return None

    def resolve_clarification(self, clarification_id: int, selected_index: int) -> bool:
        """Mark a clarification as resolved with user's selection."""
        with self.transaction() as conn:
            cursor = conn.execute('''
                UPDATE pending_clarifications SET selected_option = ? WHERE id = ?
            ''', (selected_index, clarification_id))
            return cursor.rowcount > 0

    def cleanup_expired_clarifications(self) -> int:
        """Remove expired clarifications."""
        with self.transaction() as conn:
            cursor = conn.execute('''
                DELETE FROM pending_clarifications WHERE expires_at <= datetime('now')
            ''')
            return cursor.rowcount

    # --- Maintenance ---

    def vacuum(self) -> None:
        """Vacuum database to reclaim space."""
        with self.transaction() as conn:
            conn.execute('VACUUM')
        logger.info("Database vacuumed")

    def export_memory(self, output_path: str) -> bool:
        """Export all memory to JSON file."""
        try:
            data = {
                'conversations': [dict(r) for r in self._conn.execute('SELECT * FROM conversations').fetchall()],
                'long_term_memories': [dict(r) for r in self._conn.execute('SELECT * FROM long_term_memories').fetchall()],
                'user_preferences': [dict(r) for r in self._conn.execute('SELECT * FROM user_preferences').fetchall()],
                'command_history': [dict(r) for r in self._conn.execute('SELECT * FROM command_history').fetchall()],
                'exported_at': datetime.now().isoformat()
            }
            with open(output_path, 'w') as f:
                json.dump(data, f, indent=2)
            logger.info(f"Memory exported to {output_path}")
            return True
        except Exception as e:
            logger.error(f"Failed to export memory: {e}")
            return False

    def get_stats(self) -> Dict[str, int]:
        """Get database statistics."""
        with self.transaction() as conn:
            return {
                'conversations': conn.execute('SELECT COUNT(*) FROM conversations').fetchone()[0],
                'long_term_memories': conn.execute('SELECT COUNT(*) FROM long_term_memories').fetchone()[0],
                'user_preferences': conn.execute('SELECT COUNT(*) FROM user_preferences').fetchone()[0],
                'command_history': conn.execute('SELECT COUNT(*) FROM command_history').fetchone()[0],
                'pending_clarifications': conn.execute('SELECT COUNT(*) FROM pending_clarifications').fetchone()[0],
            }