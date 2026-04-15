"""Manager entry-point — runs the FULL 402-trigger protocol (States 0→6)
inside a single asyncio event loop.

Architecture:
  ┌─ run_protocol() ─────────────────────────────────────────────┐
  │  States 0–2   (sync: discovery → negotiation → escrow)       │
  │  ┌── callback server (port 8000, in-process)                 │
  │  ├── deadline watcher (30-second poll, auto-refund)          │
  │  └── await delivery ──→ State 4C–5 verify ──→ State 6       │
  │       ├─ 6A: approve & pay                                   │
  │       └─ 6B: dispute → Oracle escalation                     │
  └──────────────────────────────────────────────────────────────┘
"""

from __future__ import annotations

import asyncio
import logging
import re
import sys
import time

import httpx
import uvicorn
from fastapi import FastAPI

from shared.blockchain import get_escrow_contract, get_w3
from shared.config import (
    MANAGER_PRIVATE_KEY,
    ORACLE_HOST,
    ORACLE_PORT,
)
from shared.models import (
    DeliveryPayload,
    DisputeRequest,
    DisputeVerdict,
)
from manager.agent import (
    discover_specialists,
    negotiate_price,
    send_task_request,
    verify_delivery,
)
from manager.tools.fund_escrow import FundEscrowTool
from manager.tools.approve_payment import ApprovePaymentTool
from manager.tools.raise_dispute import RaiseDisputeTool
from manager.tools.refund import RefundTool

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")
logger = logging.getLogger("manager")


# ── Helpers ───────────────────────────────────────────────────


def _extract_job_id(tool_result: str) -> int:
    """Parse job_id from FundEscrowTool's output string."""
    m = re.search(r"job_id=(\d+)", tool_result)
    if m:
        return int(m.group(1))
    raise ValueError(f"Could not extract job_id from: {tool_result}")


# ── Deadline Watcher ──────────────────────────────────────────


async def _watch_deadlines(job_id: int, stop: asyncio.Event, poll_interval: int = 30):
    """Poll on-chain job state; auto-refund if any deadline expires.

    This is the "true protocol failure handler" — if the Specialist ghosts
    the job, the Manager recovers its escrowed USDC automatically.
    """
    w3 = get_w3()
    escrow = get_escrow_contract(w3)
    logger.info(
        "⏱  Deadline watcher ACTIVE for job %d (checking every %ds)",
        job_id, poll_interval,
    )

    while not stop.is_set():
        await asyncio.sleep(poll_interval)
        try:
            job = escrow.functions.getJob(job_id).call()
            status = job[5]   # enum index: 0=Created, 1=Hash, 2=Approved, 3=Disputed, 4=Refunded
            now = int(time.time())

            if status == 0 and now > job[6]:  # Created → hashDeadline expired
                logger.warning(
                    "DEADLINE BREACH: Specialist failed to commit hash for job %d "
                    "within deadline — auto-recovering escrowed USDC",
                    job_id,
                )
                result = RefundTool()._run(job_id=job_id)
                logger.info("Refund result: %s", result)
                stop.set()
                return

            if status == 1 and now > job[7]:  # HashSubmitted → deliveryDeadline expired
                logger.warning(
                    "DEADLINE BREACH: Delivery deadline expired for job %d "
                    "— auto-recovering escrowed USDC",
                    job_id,
                )
                result = RefundTool()._run(job_id=job_id)
                logger.info("Refund result: %s", result)
                stop.set()
                return

            if status >= 2:
                logger.info("Deadline watcher: job %d reached terminal state %d — stopping", job_id, status)
                return

        except asyncio.CancelledError:
            return
        except Exception as e:
            logger.error("Deadline watcher error: %s", e)


# ── Oracle Escalation ─────────────────────────────────────────


async def _escalate_to_oracle(delivery: DeliveryPayload, capability: str, topic: str):
    """POST the dispute to the Oracle Judge and log the on-chain outcome."""
    oracle_url = f"http://{ORACLE_HOST}:{ORACLE_PORT}/judge"
    dispute_req = DisputeRequest(
        job_id=delivery.job_id,
        original_task=f"{capability}: {topic}",
        delivered_text=delivery.result_text,
    )

    logger.info("Escalating dispute for job %d to Oracle at %s ...", delivery.job_id, oracle_url)

    async with httpx.AsyncClient() as client:
        resp = await client.post(
            oracle_url,
            json=dispute_req.model_dump(),
            timeout=60,
        )
        resp.raise_for_status()
        verdict = DisputeVerdict(**resp.json())

    if verdict.verdict == 1:
        logger.info(
            "ORACLE VERDICT: Specialist WINS (job %d) — '%s'  "
            "[USDC released to Specialist on-chain by Oracle]",
            delivery.job_id,
            verdict.reasoning,
        )
    else:
        logger.info(
            "ORACLE VERDICT: Manager WINS (job %d) — '%s'  "
            "[USDC refunded to Manager on-chain by Oracle]",
            delivery.job_id,
            verdict.reasoning,
        )

    return verdict


# ── Main Protocol ─────────────────────────────────────────────


async def run_protocol(
    capability: str = "web_research",
    topic: str = "quantum entanglement applications",
    max_budget: float = 0.05,
):
    """Execute the full Manager-side 402-trigger protocol (States 0→6)."""

    # ── State 0: Discovery ───────────────────────────────────
    logger.info("STATE 0  ▸ Discovering specialists for '%s' ...", capability)
    specialists = discover_specialists(capability)
    if not specialists:
        logger.error("No specialists found. Aborting.")
        return

    specialist = specialists[0]
    endpoint = specialist["endpoint"]
    logger.info(
        "Found specialist: %s at %s", specialist["agent_address"], endpoint
    )

    # ── State 0→1: Task request ──────────────────────────────
    logger.info("STATE 0→1  ▸ Sending task request ...")
    quote = send_task_request(endpoint, capability, topic, max_budget)
    if quote is None:
        logger.error("Specialist did not return a valid quote. Aborting.")
        return

    logger.info(
        "Received 402 quote: %.4f USDC for task %s",
        quote.price, quote.task_id,
    )
    logger.info("  Specialist's reasoning: \"%s\"", quote.reasoning or "(none)")

    # ── State 1.5: LLM-driven negotiation ────────────────────
    logger.info("STATE 1.5  ▸ LLM-driven price negotiation ...")
    agreed_price = negotiate_price(endpoint, quote, max_budget)
    if agreed_price is None:
        logger.error("Negotiation failed — agents could not agree on price. Aborting.")
        return

    logger.info("Agreed price: %.4f USDC", agreed_price)

    # ── State 2: Fund escrow ─────────────────────────────────
    logger.info("STATE 2  ▸ Approving USDC + calling createJob on escrow ...")
    fund_tool = FundEscrowTool()
    result = fund_tool._run(
        worker_address=quote.wallet_address,
        usdc_amount=agreed_price,
        task_id=quote.task_id,
    )
    logger.info("Escrow: %s", result)

    if result.startswith("FundEscrow failed"):
        logger.error("Escrow funding failed. Aborting.")
        return

    job_id = _extract_job_id(result)
    logger.info("On-chain job ID: %d", job_id)

    # ── Launch in-process callback server ────────────────────
    delivery_queue: asyncio.Queue[DeliveryPayload] = asyncio.Queue()

    cb_app = FastAPI(title="Manager Callback (in-process)")

    @cb_app.post("/delivery")
    async def _on_delivery(payload: DeliveryPayload):
        logger.info(
            "Callback: received delivery for job %d (%d chars)",
            payload.job_id, len(payload.result_text),
        )
        await delivery_queue.put(payload)
        return {"status": "received", "job_id": payload.job_id}

    @cb_app.get("/health")
    async def _health():
        return {"status": "ok", "role": "manager"}

    config = uvicorn.Config(cb_app, host="127.0.0.1", port=8000, log_level="warning")
    server = uvicorn.Server(config)
    server_task = asyncio.create_task(server.serve())
    await asyncio.sleep(0.5)
    logger.info("Callback server listening on :8000")

    # ── Launch deadline watcher ──────────────────────────────
    stop_event = asyncio.Event()
    watcher_task = asyncio.create_task(_watch_deadlines(job_id, stop_event))

    # ── State 3→4B: Wait for Specialist delivery ─────────────
    logger.info(
        "STATE 3→4  ▸ Waiting for Specialist to detect event, execute task, "
        "commit hash, and POST delivery ..."
    )

    delivery: DeliveryPayload | None = None
    try:
        delivery = await asyncio.wait_for(delivery_queue.get(), timeout=300)
    except asyncio.TimeoutError:
        if stop_event.is_set():
            logger.info("Delivery wait ended — deadline watcher already triggered refund.")
        else:
            logger.error("Timed out (5 min) waiting for delivery. Deadline watcher continues.")
    except asyncio.CancelledError:
        pass

    if delivery is None:
        server.should_exit = True
        watcher_task.cancel()
        return

    # ── State 4C + 5: Verify delivery ────────────────────────
    logger.info(
        "STATE 4C+5  ▸ Verifying delivery for job %d ...", delivery.job_id
    )
    approved, reason = verify_delivery(delivery)
    logger.info(
        "Verification: %s — %s", "PASS ✓" if approved else "FAIL ✗", reason
    )

    if approved:
        # ── State 6A: Approve & pay ──────────────────────────
        logger.info("STATE 6A  ▸ Work approved — releasing escrowed USDC to Specialist")
        pay_result = ApprovePaymentTool()._run(job_id=delivery.job_id)
        logger.info("Payment: %s", pay_result)

    else:
        # ── State 6B: Dispute → Oracle escalation ────────────
        logger.warning(
            "STATE 6B  ▸ Work REJECTED — raising on-chain dispute for job %d",
            delivery.job_id,
        )
        dispute_result = RaiseDisputeTool()._run(job_id=delivery.job_id)
        logger.info("Dispute raised: %s", dispute_result)

        try:
            verdict = await _escalate_to_oracle(delivery, capability, topic)
        except Exception as e:
            logger.error("Oracle escalation failed: %s", e)

    # ── Cleanup ──────────────────────────────────────────────
    stop_event.set()
    watcher_task.cancel()
    server.should_exit = True
    await asyncio.sleep(0.5)
    logger.info("Protocol complete. ✓")


# ── Legacy helper (kept for standalone callback_server.py) ────


def handle_delivery(delivery_data: dict):
    """Synchronous handler for the standalone callback_server.py.

    Prefer running run_protocol() which handles everything in-process.
    """
    delivery = DeliveryPayload(**delivery_data)
    logger.info("State 4C+5: Verifying delivery for job %s ...", delivery.job_id)
    approved, reason = verify_delivery(delivery)

    if approved:
        logger.info("State 6A: Work approved — releasing payment.")
        result = ApprovePaymentTool()._run(job_id=delivery.job_id)
        logger.info("Payment result: %s", result)
    else:
        logger.warning("State 6B: Work rejected — raising dispute. Reason: %s", reason)
        result = RaiseDisputeTool()._run(job_id=delivery.job_id)
        logger.info("Dispute result: %s", result)


if __name__ == "__main__":
    asyncio.run(run_protocol())
