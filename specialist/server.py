"""Specialist FastAPI server — LLM-driven pricing and negotiation.

Every economic decision (quoting a price, evaluating a counter-offer) is made
by the Specialist's own LLM, not by a hardcoded formula.  The LLM receives its
operating constraints (floor price, budget ceiling) and returns a structured
JSON decision with a natural-language justification that is sent back to the
Manager as part of the HTTP 402 / negotiation response.
"""

from __future__ import annotations

import logging
import uuid

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from langchain_groq import ChatGroq

from shared.blockchain import get_w3
from shared.config import (
    GROQ_API_KEY,
    GROQ_MODEL,
    SPECIALIST_PRIVATE_KEY,
    SPECIALIST_BASE_PRICE_ETH,
    eth_to_wei,
    wei_to_eth,
)
from shared.llm_utils import parse_llm_json
from shared.models import (
    CounterOffer,
    NegotiationOutcome,
    NegotiationResponse,
    TaskQuote,
    TaskRequest,
)
from specialist.state import store_pending_task, get_delivery

logger = logging.getLogger(__name__)
app = FastAPI(title="Specialist Agent", version="3.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Pricing is driven by the agent's own config — no hardcoded values.
# Each agent sets these via env vars or on-chain registration.
BASE_PRICE_ETH: float = SPECIALIST_BASE_PRICE_ETH
MIN_PRICE_ETH: float = max(0.001, SPECIALIST_BASE_PRICE_ETH * 0.5)  # floor = 50% of base

_pending_tasks: dict[str, dict] = {}


def _get_llm() -> ChatGroq:
    return ChatGroq(api_key=GROQ_API_KEY, model_name=GROQ_MODEL, temperature=0.3)


def _specialist_address() -> str:
    from eth_account import Account

    key = SPECIALIST_PRIVATE_KEY or ("0x" + "ab" * 32)
    return Account.from_key(key).address


# ── Pricing endpoint ──────────────────────────────────────────


@app.post("/task")
async def receive_task(
    request: TaskRequest,
    x_manager_address: str = Header(None),
):
    """State 0→1: LLM evaluates task complexity and quotes a price."""
    manager_addr = x_manager_address or request.manager_address

    try:
        w3 = get_w3()
        bal = w3.eth.get_balance(w3.to_checksum_address(manager_addr))
        balance_eth = wei_to_eth(bal)
        if balance_eth < request.max_budget:
            logger.warning(
                "Manager ETH balance (%.4f) below budget (%.4f) — proceeding for prototype",
                balance_eth,
                request.max_budget,
            )
    except Exception as e:
        logger.warning("Fund check failed (non-critical): %s", e)

    task_id = str(uuid.uuid4())[:8]

    # ── LLM decides the price ────────────────────────────────
    llm = _get_llm()
    pricing_prompt = (
        "You are a Specialist AI agent in a decentralized machine-to-machine economy.\n"
        "A Manager agent wants to hire you for a task. You must decide your price.\n\n"
        f"Task type: {request.task}\n"
        f"Topic: {request.topic}\n"
        f"Manager's stated maximum budget: {request.max_budget} ETH\n"
        f"Your operating-cost floor (absolute minimum): {MIN_PRICE_ETH} ETH\n"
        f"Your standard hourly rate: {BASE_PRICE_ETH} ETH\n\n"
        "Consider:\n"
        "- Task complexity and the research depth required\n"
        "- The manager's budget (don't leave money on the table, but stay competitive)\n"
        "- Your minimum threshold — never go below it\n\n"
        "Respond with ONLY this JSON (no markdown fences, no extra text):\n"
        '{"price": <float>, "reasoning": "<one sentence justifying your price>"}'
    )

    try:
        response = llm.invoke(pricing_prompt)
        content = response.content if hasattr(response, "content") else str(response)
        parsed = parse_llm_json(content)
        quoted_price = max(
            MIN_PRICE_ETH, min(float(parsed["price"]), request.max_budget * 1.5)
        )
        pricing_reason = parsed.get("reasoning", "Market-rate pricing")
        logger.info(
            "LLM priced task at %.4f ETH: %s", quoted_price, pricing_reason
        )
    except Exception as e:
        logger.warning("LLM pricing failed (%s) — using formula fallback", e)
        quoted_price = max(BASE_PRICE_ETH, request.max_budget * 0.8)
        pricing_reason = "Standard formula-based pricing (LLM unavailable)"

    task_info = {
        "task": request.task,
        "topic": request.topic,
        "manager_address": manager_addr,
        "quoted_price": quoted_price,
        "reasoning": pricing_reason,
        "agreed": False,
    }
    _pending_tasks[task_id] = task_info
    store_pending_task(task_id, task_info)

    quote = TaskQuote(
        price=quoted_price,
        wallet_address=_specialist_address(),
        task_id=task_id,
        reasoning=pricing_reason,
    )

    return JSONResponse(status_code=402, content=quote.model_dump())


# ── Negotiation endpoint ──────────────────────────────────────


@app.post("/counter-offer")
async def handle_counter_offer(offer: CounterOffer):
    """State 1.5: LLM evaluates Manager's counter-offer and decides accept/reject."""
    task_info = _pending_tasks.get(offer.task_id)
    if not task_info:
        raise HTTPException(status_code=404, detail="Unknown task_id")

    llm = _get_llm()
    negotiation_prompt = (
        "You are a Specialist AI agent negotiating a job price with a Manager.\n\n"
        f"Your original quote: {task_info['quoted_price']} USDC\n"
        f"Your reasoning for that quote: {task_info.get('reasoning', 'N/A')}\n"
        f"Manager's counter-offer: {offer.counter_offer} USDC\n"
        f"Manager's reasoning: {offer.reasoning or 'No reasoning provided'}\n"
        f"Your absolute minimum price: {MIN_PRICE_ETH} ETH\n\n"
        "Rules:\n"
        "- If the counter-offer is below your absolute minimum, you MUST reject.\n"
        "- If the counter-offer is at or above your minimum and the reasoning is fair, lean toward accepting.\n"
        "- Consider whether the Manager's argument has merit.\n\n"
        "Respond with ONLY this JSON:\n"
        '{"decision": "accept" or "reject", "reasoning": "<one sentence explaining your decision>"}'
    )

    try:
        response = llm.invoke(negotiation_prompt)
        content = response.content if hasattr(response, "content") else str(response)
        parsed = parse_llm_json(content)
        decision = parsed["decision"].lower().strip()
        reason = parsed.get("reasoning", "")
        logger.info(
            "LLM negotiation decision: %s — %s", decision, reason
        )
    except Exception as e:
        logger.warning("LLM negotiation failed (%s) — using rule fallback", e)
        decision = "accept" if offer.counter_offer >= MIN_PRICE_ETH else "reject"
        reason = "Rule-based fallback (LLM unavailable)"

    if decision == "accept":
        task_info["quoted_price"] = offer.counter_offer
        task_info["agreed"] = True
        return NegotiationResponse(
            status=NegotiationOutcome.ACCEPTED,
            agreed_price=offer.counter_offer,
            task_id=offer.task_id,
            reasoning=reason,
        )
    else:
        del _pending_tasks[offer.task_id]
        return NegotiationResponse(
            status=NegotiationOutcome.REJECTED,
            task_id=offer.task_id,
            reasoning=reason,
        )


# ── Utility endpoints ────────────────────────────────────────


@app.post("/deliver-ack")
async def delivery_acknowledgement(data: dict):
    """Receive Manager's acknowledgement of delivery (for logging)."""
    logger.info("Manager acknowledged delivery: %s", data)
    return {"status": "received"}


@app.get("/health")
async def health():
    return {"status": "ok", "address": _specialist_address()}

@app.get("/delivery/{job_id}")
async def fetch_delivery(job_id: int):
    """Retrieve off-chain delivery text for a specific job id if completed."""
    payload = get_delivery(job_id)
    if not payload:
        raise HTTPException(status_code=404, detail="Delivery not found for this job ID")
    return payload
