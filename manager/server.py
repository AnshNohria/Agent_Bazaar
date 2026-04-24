"""Manager WebSocket Server — the brain of Agent Bazaar.

Users communicate with the Manager via WebSocket. The Manager:
1. Parses user intent using LLM
2. Discovers specialists from the on-chain registry
3. Negotiates prices with ALL matching specialists
4. Picks the best deal
5. Funds escrow with native ETH
6. Waits for delivery and verifies quality
7. Streams real-time status updates back to the user's chat
"""

from __future__ import annotations

import asyncio
import json
import logging
import time

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
import httpx

from shared.blockchain import get_escrow_contract, get_w3, send_tx
from shared.config import (
    GROQ_API_KEY,
    GROQ_MODEL,
    MANAGER_PRIVATE_KEY,
    ORACLE_HOST,
    ORACLE_PORT,
    ORACLE_PRIVATE_KEY,
    HASH_DEADLINE_SECONDS,
    eth_to_wei,
)
from shared.models import (
    TaskRequest,
    TaskQuote,
    CounterOffer,
    NegotiationOutcome,
    DeliveryPayload,
    DisputeRequest,
    DisputeVerdict,
)
from shared.llm_utils import parse_llm_json
from manager.agent import discover_specialists, verify_delivery
from manager.tools.approve_payment import ApprovePaymentTool
from manager.tools.raise_dispute import RaiseDisputeTool

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")
logger = logging.getLogger("manager.server")

app = FastAPI(title="Manager Agent Server", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Compatibility cache for callback-style delivery POSTs.
_delivery_cache: dict[int, dict] = {}


def _get_llm():
    from langchain_groq import ChatGroq
    return ChatGroq(api_key=GROQ_API_KEY, model_name=GROQ_MODEL, temperature=0.1)


def _manager_address() -> str:
    from eth_account import Account
    return Account.from_key(MANAGER_PRIVATE_KEY).address


async def _send_status(ws: WebSocket, msg_type: str, content: str, data: dict = None):
    """Send a structured status message to the frontend chat."""
    payload = {"type": msg_type, "content": content}
    if data:
        payload["data"] = data
    await ws.send_json(payload)


async def _parse_user_intent(user_message: str) -> dict:
    """Use LLM to parse a natural language request into structured intent."""
    llm = _get_llm()
    prompt = (
        "You are a helpful assistant that parses user requests into structured parameters.\n"
        "The user wants to hire an AI agent from a marketplace.\n\n"
        f"User message: \"{user_message}\"\n\n"
        "Extract:\n"
        "- capability: what kind of service (e.g. 'web_research', 'summarize', 'code_review'). "
        "Default to 'web_research' if unclear.\n"
        "- topic: the subject matter they want researched or worked on\n"
        "- budget: max budget in ETH (a small number like 0.05). Default to 0.05 if not specified.\n\n"
        "Respond with ONLY this JSON (no markdown fences):\n"
        '{"capability": "<string>", "topic": "<string>", "budget": <float>}'
    )
    try:
        response = llm.invoke(prompt)
        content = response.content if hasattr(response, "content") else str(response)
        parsed = parse_llm_json(content)
        return {
            "capability": parsed.get("capability", "web_research"),
            "topic": parsed.get("topic", user_message),
            "budget": float(parsed.get("budget", 0.05)),
        }
    except Exception as e:
        logger.warning("Intent parsing failed (%s), using defaults", e)
        return {"capability": "web_research", "topic": user_message, "budget": 0.05}


async def _negotiate_with_specialist(endpoint: str, task: str, topic: str, max_budget: float) -> dict | None:
    """Send task request to a single specialist and get quote. Returns quote dict or None."""
    request = TaskRequest(
        task=task, topic=topic,
        max_budget=max_budget,
        manager_address=_manager_address(),
    )
    try:
        async with httpx.AsyncClient() as client:
            clean_endpoint = endpoint.replace("http://", "").replace("https://", "")
            resp = await client.post(
                f"http://{clean_endpoint}/task",
                json=request.model_dump(),
                headers={"X-Manager-Address": _manager_address()},
                timeout=30,
            )
            if resp.status_code in (402, 200):
                return resp.json()
    except Exception as e:
        logger.warning("Failed to reach specialist at %s: %s", endpoint, e)
    return None


async def _escalate_to_oracle(job_id: int, capability: str, topic: str, delivered_text: str) -> DisputeVerdict:
    """Ask Oracle server to arbitrate the disputed delivery and submit on-chain verdict."""
    oracle_url = f"http://{ORACLE_HOST}:{ORACLE_PORT}/judge"
    req = DisputeRequest(
        job_id=job_id,
        original_task=f"{capability}: {topic}",
        delivered_text=delivered_text,
    )
    async with httpx.AsyncClient() as client:
        resp = await client.post(oracle_url, json=req.model_dump(), timeout=60)
        resp.raise_for_status()
    return DisputeVerdict(**resp.json())


async def _run_full_protocol(ws: WebSocket, user_message: str):
    """Execute the full Manager-side protocol with live status updates."""

    # ── Step 1: Parse intent ──────────────────────────────────
    await _send_status(ws, "thinking", "🧠 Understanding your request...")
    intent = await _parse_user_intent(user_message)
    capability = intent["capability"]
    topic = intent["topic"]
    budget = intent["budget"]

    await _send_status(ws, "status", f"📋 Parsed request — **{capability}** on **\"{topic}\"** (budget: {budget} ETH)")

    # ── Step 2: Discover specialists ──────────────────────────
    await _send_status(ws, "status", "🔍 Searching the on-chain registry for specialists...")
    specialists = discover_specialists(capability)

    if not specialists:
        # Try broader search
        await _send_status(ws, "status", "No exact match found. Searching all available agents...")
        specialists = discover_specialists("web_research")

    if not specialists:
        await _send_status(ws, "error", "❌ No specialists found in the registry. Make sure agents are registered and running.")
        return

    await _send_status(ws, "status",
        f"✅ Found **{len(specialists)}** specialist(s): " +
        ", ".join(s.get("name", s["agent_address"][:10]) for s in specialists)
    )

    # ── Step 3: Negotiate with ALL specialists in parallel ────
    await _send_status(ws, "status", "💬 Negotiating prices with all specialists...")
    quotes = []

    for spec in specialists:
        name = spec.get("name", spec["agent_address"][:10])
        endpoint = spec["endpoint"]
        await _send_status(ws, "negotiation", f"  → Requesting quote from **{name}**...")

        quote_data = await _negotiate_with_specialist(endpoint, capability, topic, budget)
        if quote_data and "price" in quote_data:
            price = float(quote_data["price"])
            reasoning = quote_data.get("reasoning", "")
            await _send_status(ws, "negotiation",
                f"  ← **{name}** quoted **{price:.4f} ETH** — _{reasoning}_"
            )
            quotes.append({
                "specialist": spec,
                "quote": quote_data,
                "price": price,
            })
        else:
            await _send_status(ws, "negotiation", f"  ✗ **{name}** did not respond")

    if not quotes:
        await _send_status(ws, "error", "❌ No specialists returned a valid quote. Aborting.")
        return

    # ── Step 4: Select best deal ──────────────────────────────
    # Filter to within-budget, then pick cheapest
    affordable = [q for q in quotes if q["price"] <= budget]
    if not affordable:
        # Pick cheapest even if over budget, we'll note it
        affordable = sorted(quotes, key=lambda q: q["price"])
        await _send_status(ws, "status",
            f"⚠️ No quotes within budget ({budget} ETH). Selecting cheapest: {affordable[0]['price']:.4f} ETH"
        )

    best = min(affordable, key=lambda q: q["price"])
    chosen_spec = best["specialist"]
    chosen_price = best["price"]
    chosen_name = chosen_spec.get("name", chosen_spec["agent_address"][:10])

    await _send_status(ws, "status",
        f"✅ Selected **{chosen_name}** at **{chosen_price:.4f} ETH** (best price)"
    )

    # ── Step 5: Fund escrow on-chain ──────────────────────────
    await _send_status(ws, "status", "🔒 Funding escrow on-chain...")

    try:
        w3 = get_w3()
        escrow = get_escrow_contract(w3)
        amount_wei = eth_to_wei(chosen_price)
        hash_deadline = int(time.time()) + HASH_DEADLINE_SECONDS

        if ORACLE_PRIVATE_KEY:
            oracle_addr = w3.eth.account.from_key(ORACLE_PRIVATE_KEY).address
        else:
            oracle_addr = _manager_address()

        tx_hash = send_tx(
            w3,
            escrow.functions.createJob(
                w3.to_checksum_address(chosen_spec["agent_address"]),
                amount_wei,
                hash_deadline,
                w3.to_checksum_address(oracle_addr),
            ),
            MANAGER_PRIVATE_KEY,
            value=amount_wei,
        )

        # Get job ID from receipt
        from web3._utils.events import EventLogErrorFlags
        receipt = w3.eth.get_transaction_receipt(tx_hash)
        try:
            logs = escrow.events.JobCreated().process_receipt(receipt, errors=EventLogErrorFlags.Discard)
            job_id = logs[0]["args"]["jobId"] if logs else escrow.functions.nextJobId().call() - 1
        except Exception:
            job_id = escrow.functions.nextJobId().call() - 1

        await _send_status(ws, "status",
            f"✅ Escrow funded! Job **#{job_id}** created. tx: `{tx_hash[:16]}...`"
        )
    except Exception as e:
        await _send_status(ws, "error", f"❌ Escrow funding failed: {e}")
        return

    # ── Step 6: Wait for delivery ─────────────────────────────
    await _send_status(ws, "status", "⏳ Waiting for specialist to execute task and deliver results...")

    clean_endpoint = chosen_spec["endpoint"].replace("http://", "").replace("https://", "")
    delivery = None
    max_wait = 120  # 2 minutes max
    poll_interval = 3

    for elapsed in range(0, max_wait, poll_interval):
        await asyncio.sleep(poll_interval)

        # Check on-chain status
        try:
            job = escrow.functions.getJob(job_id).call()
            on_chain_status = job[5]  # enum index

            cached = _delivery_cache.get(job_id)
            if cached:
                delivery = cached
                break

            if on_chain_status >= 1:  # HashSubmitted or beyond
                # Try to fetch delivery from specialist
                try:
                    async with httpx.AsyncClient() as client:
                        resp = await client.get(f"http://{clean_endpoint}/delivery/{job_id}", timeout=10)
                        if resp.status_code == 200:
                            delivery = resp.json()
                            break
                except Exception:
                    pass

            if elapsed % 15 == 0 and elapsed > 0:
                await _send_status(ws, "status", f"⏳ Still waiting... ({elapsed}s elapsed)")

        except Exception as e:
            logger.warning("Poll error: %s", e)

    if not delivery:
        await _send_status(ws, "error", "❌ Delivery timeout — specialist did not respond in time.")
        return

    await _send_status(ws, "status", "📦 Delivery received! Verifying quality...")

    # ── Step 7: Verify delivery ───────────────────────────────
    result_text = delivery.get("result_text", "")

    try:
        delivery_obj = DeliveryPayload(
            task_id=delivery.get("task_id", ""),
            job_id=job_id,
            result_text=result_text,
        )
        approved, reason = verify_delivery(delivery_obj)
    except Exception as e:
        logger.warning("Verification error: %s", e)
        approved = True  # default to approve for prototype
        reason = "Auto-approved (verification error)"

    if approved:
        await _send_status(ws, "status", f"✅ Quality check **PASSED**: _{reason}_")

        # ── Step 8: Approve payment ───────────────────────────
        await _send_status(ws, "status", "💰 Releasing payment to specialist...")
        try:
            pay_result = ApprovePaymentTool()._run(job_id=job_id)
            await _send_status(ws, "status", f"✅ Payment released! {pay_result}")
            await _send_status(ws, "report", result_text, data={
                "specialist": chosen_name,
                "price": chosen_price,
                "job_id": job_id,
                "topic": topic,
            })
        except Exception as e:
            await _send_status(ws, "error", f"⚠️ Payment release failed: {e}")
    else:
        await _send_status(ws, "status", f"❌ Quality check **FAILED**: _{reason}_. Raising dispute...")
        try:
            RaiseDisputeTool()._run(job_id=job_id)
            await _send_status(ws, "status", "⚖️ Dispute raised on-chain. Waiting for Oracle decision...")

            verdict = await _escalate_to_oracle(job_id, capability, topic, result_text)
            if verdict.verdict == 1:
                await _send_status(
                    ws,
                    "status",
                    f"⚖️ Oracle decision: **Specialist wins** — _{verdict.reasoning or 'work judged adequate'}_."
                )
                await _send_status(ws, "report", result_text, data={
                    "specialist": chosen_name,
                    "price": chosen_price,
                    "job_id": job_id,
                    "topic": topic,
                })
            else:
                await _send_status(
                    ws,
                    "status",
                    f"⚖️ Oracle decision: **Manager wins** — _{verdict.reasoning or 'work judged inadequate'}_."
                )
                await _send_status(
                    ws,
                    "report",
                    "Oracle judged the delivery inadequate. Escrow refunded to Manager.",
                    data={
                        "specialist": chosen_name,
                        "price": chosen_price,
                        "job_id": job_id,
                        "topic": topic,
                    },
                )
        except Exception as e:
            await _send_status(ws, "error", f"Dispute failed: {e}")


# ── WebSocket endpoint ────────────────────────────────────────


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws.accept()
    logger.info("WebSocket client connected")

    try:
        while True:
            data = await ws.receive_text()
            try:
                msg = json.loads(data)
                user_message = msg.get("message", data)
            except json.JSONDecodeError:
                user_message = data

            if not user_message.strip():
                continue

            logger.info("User request: %s", user_message[:100])
            await _run_full_protocol(ws, user_message)

    except WebSocketDisconnect:
        logger.info("WebSocket client disconnected")
    except Exception as e:
        logger.error("WebSocket error: %s", e)


@app.post("/delivery")
async def delivery(payload: DeliveryPayload):
    """Compatibility endpoint for callback-style Specialist delivery POST."""
    _delivery_cache[payload.job_id] = payload.model_dump()
    logger.info("Callback delivery received for job %d", payload.job_id)
    return {"status": "received", "job_id": payload.job_id}


@app.get("/health")
async def health():
    return {"status": "ok", "role": "manager", "address": _manager_address()}


@app.get("/info")
async def info():
    """Return Manager wallet address so the frontend can send it funds."""
    return {
        "manager_address": _manager_address(),
        "chain_id": 31337,
        "rpc_url": "http://127.0.0.1:8545",
    }

