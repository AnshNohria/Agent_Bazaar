"""Specialist blockchain listener — watches for JobCreated events and
executes the commit-reveal delivery protocol.

State 3 → 4A → 4B flow:
  1. Detect JobCreated event on-chain
  2. Look up the actual task type and topic from shared state
  3. Execute the task via LLM
  4. Commit SHA-256 hash on-chain (submitWorkHash)
  5. POST result text to Manager off-chain
"""

from __future__ import annotations

import asyncio
import logging

import httpx

from shared.blockchain import (
    get_escrow_contract,
    get_w3,
    send_tx,
    sha256_hash,
)
from shared.config import SPECIALIST_PRIVATE_KEY
from shared.models import DeliveryPayload
from specialist.state import get_pending_task_for_manager, store_delivery
from specialist.worker import execute_task

logger = logging.getLogger(__name__)


def _specialist_address() -> str:
    from eth_account import Account

    return Account.from_key(SPECIALIST_PRIVATE_KEY).address


async def listen_and_execute(
    manager_callback_url: str = "http://127.0.0.1:8000/delivery",
    poll_interval: int = 5,
):
    """Poll for JobCreated events and process them."""
    w3 = get_w3()
    escrow = get_escrow_contract(w3)
    my_addr = _specialist_address().lower()
    last_block = w3.eth.block_number
    processed_jobs: set[int] = set()

    logger.info("Specialist listener started at block %d", last_block)
    logger.info("Watching for jobs assigned to %s", my_addr)

    while True:
        try:
            current = w3.eth.block_number
            if current > last_block:
                event_filter = escrow.events.JobCreated.create_filter(
                    from_block=last_block + 1, to_block=current
                )
                for log in event_filter.get_all_entries():
                    args = log["args"]
                    job_id = args["jobId"]
                    if args["worker"].lower() == my_addr and job_id not in processed_jobs:
                        processed_jobs.add(job_id)
                        logger.info(
                            "JobCreated: jobId=%d, amount=%d, from manager=%s",
                            job_id,
                            args["amount"],
                            args["manager"],
                        )
                        await _process_job(
                            w3, escrow, job_id, args["manager"], manager_callback_url
                        )
                last_block = current
        except Exception as e:
            logger.error("Listener error: %s", e)

        await asyncio.sleep(poll_interval)


async def _process_job(w3, escrow, job_id: int, manager_address: str, callback_url: str):
    """Full State 3→4 flow for a single job."""

    # Look up the off-chain task details from the shared state populated by /task
    pending = get_pending_task_for_manager(manager_address)
    if pending:
        task_type = pending["task"]
        task_topic = pending["topic"]
        task_id_str = pending.get("task_id", str(job_id))
        logger.info(
            "Matched on-chain job %d to off-chain task '%s' on '%s'",
            job_id, task_type, task_topic,
        )
    else:
        task_type = "web_research"
        task_topic = "general knowledge"
        task_id_str = str(job_id)
        logger.warning(
            "No pending task found for manager %s — using defaults", manager_address
        )

    # ── Execute the task ─────────────────────────────────────
    logger.info("Executing task '%s' on '%s' for job %d...", task_type, task_topic, job_id)
    result_text = execute_task(task_type, task_topic)

    # ── State 4A: Commit hash on-chain ───────────────────────
    data_hash = sha256_hash(result_text)
    logger.info("Submitting work hash for job %d: %s", job_id, data_hash)

    hash_bytes = bytes.fromhex(data_hash[2:])
    tx_hash = send_tx(
        w3,
        escrow.functions.submitWorkHash(job_id, hash_bytes),
        SPECIALIST_PRIVATE_KEY,
    )
    logger.info("Hash submitted on-chain, tx=%s", tx_hash)

    # ── State 4B: Deliver result off-chain ───────────────────
    delivery = DeliveryPayload(
        task_id=task_id_str,
        job_id=job_id,
        result_text=result_text,
    )
    
    # Store locally for the frontend browser to fetch via GET
    store_delivery(job_id, delivery.model_dump())
    
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                callback_url,
                json=delivery.model_dump(),
                timeout=30,
            )
            logger.info("Delivery POST status: %d", resp.status_code)
    except Exception as e:
        logger.error("Failed to deliver result to manager off-chain webhook: %s", e)
