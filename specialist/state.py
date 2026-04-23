"""Thread-safe shared state between the Specialist HTTP server and blockchain listener.

The HTTP server stores pending task metadata here when it receives a /task POST.
The blockchain listener reads it back when a JobCreated event fires so it knows
the actual task type and topic (which are off-chain concepts, not stored on-chain).
"""

from __future__ import annotations

import threading
from typing import Optional

_lock = threading.Lock()
_pending: dict[str, dict] = {}  # task_id → {task, topic, manager_address, ...}


def store_pending_task(task_id: str, info: dict) -> None:
    with _lock:
        _pending[task_id] = info


def get_pending_task_for_manager(manager_address: str) -> Optional[dict]:
    """Return the most recent pending task from *manager_address*."""
    with _lock:
        for task_id in reversed(list(_pending.keys())):
            entry = _pending[task_id]
            if entry.get("manager_address", "").lower() == manager_address.lower():
                return {**entry, "task_id": task_id}
        if _pending:
            last_key = list(_pending.keys())[-1]
            return {**_pending[last_key], "task_id": last_key}
        return None

_deliveries: dict[int, dict] = {} # job_id -> delivery payload dict

def store_delivery(job_id: int, payload: dict) -> None:
    with _lock:
        _deliveries[job_id] = payload

def get_delivery(job_id: int) -> Optional[dict]:
    with _lock:
        return _deliveries.get(job_id)

