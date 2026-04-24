"""Disk-backed shared state between the Specialist HTTP server and listener.

Since the server and listener run in separate processes, they need a file
to share state. We use a simple sqlite database.
"""

import sqlite3
import json
import threading
from typing import Optional

DB_PATH = 'specialist_state.db'
_lock = threading.Lock()

def _get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute('''
        CREATE TABLE IF NOT EXISTS pending_tasks (
            task_id TEXT PRIMARY KEY,
            manager_address TEXT,
            info_json TEXT
        )
    ''')
    conn.execute('''
        CREATE TABLE IF NOT EXISTS deliveries (
            job_id INTEGER PRIMARY KEY,
            payload_json TEXT
        )
    ''')
    conn.commit()
    return conn

# init
_get_db().close()

def store_pending_task(task_id: str, info: dict) -> None:
    with _lock:
        conn = _get_db()
        conn.execute(
            'INSERT OR REPLACE INTO pending_tasks (task_id, manager_address, info_json) VALUES (?, ?, ?)',
            (task_id, info.get('manager_address', '').lower(), json.dumps(info))
        )
        conn.commit()
        conn.close()

def get_pending_task_for_manager(manager_address: str) -> Optional[dict]:
    with _lock:
        conn = _get_db()
        cur = conn.cursor()
        # Get the most recent one for this manager
        cur.execute(
            'SELECT task_id, info_json FROM pending_tasks WHERE manager_address = ? ORDER BY rowid DESC LIMIT 1',
            (manager_address.lower(),)
        )
        row = cur.fetchone()
        if not row:
            # Fallback to absolute last if manager didn't match
            cur.execute('SELECT task_id, info_json FROM pending_tasks ORDER BY rowid DESC LIMIT 1')
            row = cur.fetchone()
        
        conn.close()
        
        if row:
            info = json.loads(row[1])
            info['task_id'] = row[0]
            return info
        return None

def store_delivery(job_id: int, payload: dict) -> None:
    with _lock:
        conn = _get_db()
        conn.execute(
            'INSERT OR REPLACE INTO deliveries (job_id, payload_json) VALUES (?, ?)',
            (job_id, json.dumps(payload))
        )
        conn.commit()
        conn.close()

def get_delivery(job_id: int) -> Optional[dict]:
    with _lock:
        conn = _get_db()
        cur = conn.cursor()
        cur.execute('SELECT payload_json FROM deliveries WHERE job_id = ?', (job_id,))
        row = cur.fetchone()
        conn.close()
        if row:
            return json.loads(row[0])
        return None
