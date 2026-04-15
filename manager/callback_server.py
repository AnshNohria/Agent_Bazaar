"""Manager callback server — receives delivery POSTs from the Specialist.

This lightweight FastAPI app runs alongside the Manager agent and handles
the incoming delivery (State 4B), then triggers verification (4C→5→6).
"""

from __future__ import annotations

import logging

from fastapi import FastAPI

from shared.models import DeliveryPayload
from manager.run import handle_delivery

logger = logging.getLogger(__name__)
app = FastAPI(title="Manager Callback Server", version="1.0.0")


@app.post("/delivery")
async def receive_delivery(payload: DeliveryPayload):
    """Specialist POSTs the result text here after committing the hash."""
    logger.info(
        "Received delivery for job %d (task %s), %d chars",
        payload.job_id,
        payload.task_id,
        len(payload.result_text),
    )
    handle_delivery(payload.model_dump())
    return {"status": "received", "job_id": payload.job_id}


@app.get("/health")
async def health():
    return {"status": "ok", "role": "manager_callback"}
