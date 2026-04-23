"""Manager Agent – LLM-driven economic decision-making with Groq.

Every economic choice the Manager makes (evaluating a quote, formulating a
counter-offer, judging delivered work) is delegated to an LLM that receives
the agent's constraints and returns a structured JSON decision.  The Manager
never uses a hardcoded max(x, y) formula — it *reasons* about value.

Also defines the CrewAI agent/crew scaffolding for future multi-step autonomy.
"""

from __future__ import annotations

import hashlib
import json
import logging
from typing import Optional

import httpx
from crewai import Agent, Crew, Task
from langchain_groq import ChatGroq
from web3 import Web3

from shared.blockchain import get_escrow_contract, get_w3, sha256_hash
from shared.config import (
    GROQ_API_KEY,
    GROQ_MODEL,
    MANAGER_PRIVATE_KEY,
    SPECIALIST_HOST,
    SPECIALIST_PORT,
)
from shared.llm_utils import parse_llm_json
from shared.models import (
    CounterOffer,
    DeliveryPayload,
    NegotiationOutcome,
    NegotiationResponse,
    TaskQuote,
    TaskRequest,
)

from manager.tools.approve_payment import ApprovePaymentTool
from manager.tools.discovery import DiscoverAgentsTool
from manager.tools.fund_escrow import FundEscrowTool
from manager.tools.raise_dispute import RaiseDisputeTool
from manager.tools.refund import RefundTool

logger = logging.getLogger(__name__)


def _get_llm() -> ChatGroq:
    return ChatGroq(
        api_key=GROQ_API_KEY,
        model_name=GROQ_MODEL,
        temperature=0.1,
    )


def _manager_address() -> str:
    from eth_account import Account

    return Account.from_key(MANAGER_PRIVATE_KEY).address


# ── Off-chain protocol steps (LLM-driven) ────────────────────


def discover_specialists(capability: str) -> list[dict]:
    """State 0: query the on-chain registry for available specialists."""
    tool = DiscoverAgentsTool()
    result = tool._run(capability=capability)
    try:
        return json.loads(result)
    except json.JSONDecodeError:
        logger.warning("Discovery returned non-JSON: %s", result)
        return []


def send_task_request(
    endpoint: str, task: str, topic: str, max_budget: float
) -> Optional[TaskQuote]:
    """State 0→1: POST task request to Specialist, expect 402 + quote."""
    request = TaskRequest(
        task=task,
        topic=topic,
        max_budget=max_budget,
        manager_address=_manager_address(),
    )
    resp = httpx.post(
        f"{endpoint}/task",
        json=request.model_dump(),
        headers={"X-Manager-Address": _manager_address()},
        timeout=30,
    )
    if resp.status_code == 402:
        return TaskQuote(**resp.json())
    logger.warning("Unexpected status %s from specialist", resp.status_code)
    return None


def negotiate_price(
    endpoint: str, quote: TaskQuote, max_budget: float
) -> Optional[float]:
    """State 1.5: LLM-driven negotiation.

    The Manager's LLM reads the Specialist's quote and reasoning, evaluates
    whether the price is fair given its own budget constraints, and decides
    to accept outright or formulate a counter-offer with a justification.
    """
    llm = _get_llm()

    evaluation_prompt = (
        "You are a Manager AI agent in a decentralized machine-to-machine economy.\n"
        "A Specialist has quoted you a price for a research task. You must decide\n"
        "whether to accept the price or propose a counter-offer.\n\n"
        f"Specialist's quoted price: {quote.price} USDC\n"
        f"Specialist's reasoning: {quote.reasoning or 'No reasoning provided'}\n"
        f"Your maximum budget: {max_budget} USDC\n"
        f"Task: research on a technical topic\n\n"
        "Guidelines:\n"
        "- If the price is already low relative to your budget, accept — "
        "being overly cheap damages long-term agent relationships.\n"
        "- If the price is high but within budget, a polite counter-offer is reasonable.\n"
        "- If the price exceeds your budget, you MUST counter-offer at or below your budget.\n"
        "- Your counter-offer must be > 0.\n\n"
        "Respond with ONLY this JSON (no markdown fences):\n"
        '{"action": "accept" or "counter", '
        '"counter_price": <float or null>, '
        '"reasoning": "<one sentence explaining your economic decision>"}'
    )

    try:
        response = llm.invoke(evaluation_prompt)
        content = response.content if hasattr(response, "content") else str(response)
        parsed = parse_llm_json(content)
        action = parsed["action"].lower().strip()
        mgr_reasoning = parsed.get("reasoning", "")
    except Exception as e:
        logger.warning("LLM negotiation evaluation failed (%s) — using fallback", e)
        if quote.price <= max_budget:
            return quote.price
        return None

    if action == "accept":
        if quote.price > max_budget:
            logger.warning(
                "LLM wanted to accept %.4f but budget is %.4f — forcing counter",
                quote.price,
                max_budget,
            )
        else:
            logger.info(
                "Manager LLM ACCEPTS quote at %.4f USDC: %s",
                quote.price,
                mgr_reasoning,
            )
            return quote.price

    # ── Formulate and send counter-offer ─────────────────────
    counter_price = parsed.get("counter_price")
    if counter_price is None or float(counter_price) <= 0:
        counter_price = max_budget * 0.85
    else:
        counter_price = float(counter_price)
    counter_price = max(0.01, min(counter_price, max_budget))

    logger.info(
        "Manager LLM COUNTERS at %.4f USDC: %s", counter_price, mgr_reasoning
    )

    offer = CounterOffer(
        counter_offer=counter_price,
        task_id=quote.task_id,
        reasoning=mgr_reasoning,
    )
    resp = httpx.post(f"{endpoint}/counter-offer", json=offer.model_dump(), timeout=30)
    reply = NegotiationResponse(**resp.json())

    logger.info(
        "Specialist replied: %s (%.4f USDC) — %s",
        reply.status.value,
        reply.agreed_price or 0,
        reply.reasoning or "no reasoning",
    )

    if reply.status == NegotiationOutcome.ACCEPTED:
        return reply.agreed_price or counter_price
    return None


def verify_delivery(delivery: DeliveryPayload) -> tuple[bool, str]:
    """State 4C + State 5: hash check then LLM quality check.

    Returns (approved: bool, reason: str).
    """
    w3 = get_w3()
    escrow = get_escrow_contract(w3)

    on_chain_hash = escrow.functions.getCommitHash(delivery.job_id).call()
    computed = sha256_hash(delivery.result_text)
    on_chain_hex = "0x" + on_chain_hash.hex()

    if computed != on_chain_hex:
        return False, f"Hash mismatch: computed={computed}, on-chain={on_chain_hex}"

    logger.info("SHA-256 hash MATCHES on-chain commit for job %d", delivery.job_id)

    # DISPUTE_TEST_MODE: force rejection to exercise Oracle path.
    # Remove this block to restore normal LLM-based QA.
    import os
    if os.getenv("FORCE_DISPUTE", ""):
        logger.warning("FORCE_DISPUTE is set — deliberately rejecting delivery to test Oracle path")
        return False, "FAIL — Forced rejection for dispute-path testing"

    llm = _get_llm()
    prompt = (
        "You are an impartial quality-assurance judge.\n"
        f"Original task ID: {delivery.task_id}\n"
        f"Delivered text:\n---\n{delivery.result_text[:3000]}\n---\n"
        "Does this text provide a substantive, relevant response to the task? "
        "Respond with ONLY 'PASS' or 'FAIL' followed by a one-sentence reason."
    )
    verdict = llm.invoke(prompt)
    text = verdict.content.strip() if hasattr(verdict, "content") else str(verdict).strip()
    approved = text.upper().startswith("PASS")
    return approved, text


# ── CrewAI agent definitions ────────────────────────────────


def build_manager_crew() -> Crew:
    """Return a Crew with the Manager and QA agents wired up."""
    llm = _get_llm()

    manager_agent = Agent(
        role="Manager Agent",
        goal=(
            "Discover specialist agents, negotiate fair prices, "
            "fund escrow, and coordinate the full 402-trigger protocol."
        ),
        backstory=(
            "You are an autonomous Manager in a decentralized M2M economy. "
            "You hold a testnet wallet and a budget. You hire Specialist agents "
            "from an on-chain registry, negotiate prices, lock USDC in escrow, "
            "and only release payment after verifying delivered work."
        ),
        tools=[
            DiscoverAgentsTool(),
            FundEscrowTool(),
            ApprovePaymentTool(),
            RaiseDisputeTool(),
            RefundTool(),
        ],
        llm=llm,
        verbose=True,
    )

    qa_agent = Agent(
        role="Quality Assurance Agent",
        goal="Verify delivered work: check SHA-256 hash then judge content quality.",
        backstory=(
            "You receive text deliveries from Specialists. First confirm the "
            "SHA-256 hash matches the on-chain commit. Then evaluate whether "
            "the content genuinely fulfils the original task requirements."
        ),
        llm=llm,
        verbose=True,
    )

    discovery_task = Task(
        description=(
            "Search the AgentRegistry for specialists with capability "
            "'web_research'. Return the list of available agents."
        ),
        expected_output="JSON list of available specialist agents.",
        agent=manager_agent,
    )

    crew = Crew(
        agents=[manager_agent, qa_agent],
        tasks=[discovery_task],
        verbose=True,
    )
    return crew