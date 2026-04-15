"""Oracle Judge — independent third-party arbitrator for dispute resolution.

When two AI agents disagree over work quality (Manager rejects, Specialist
believes its work was adequate), the Oracle provides an independent evaluation
and settles the dispute on-chain by calling fulfillDisputeJudgment.

Flow:
  1. Manager raises dispute on-chain → DisputeRaised event emitted, status = Disputed
  2. Manager POSTs the dispute details (original task + delivered text) here
  3. This server calls an independent LLM (deliberately separate from either party)
     to evaluate whether the delivered work fulfills the original task
  4. The server calls fulfillDisputeJudgment on-chain:
       verdict=1 → Specialist wins → USDC released to Specialist
       verdict=0 → Manager wins   → USDC refunded to Manager
"""

from __future__ import annotations

import logging

from fastapi import FastAPI
from langchain_groq import ChatGroq

from shared.blockchain import get_escrow_contract, get_w3, send_tx
from shared.config import GROQ_API_KEY, ORACLE_HOST, ORACLE_PORT, ORACLE_PRIVATE_KEY
from shared.models import DisputeRequest, DisputeVerdict

logger = logging.getLogger(__name__)
app = FastAPI(title="Oracle Judge", version="2.0.0")


def _get_judge_llm() -> ChatGroq:
    """Deliberately use a different temperature than either party's LLM."""
    return ChatGroq(
        api_key=GROQ_API_KEY,
        model_name="llama-3.3-70b-versatile",
        temperature=0.0,
    )


@app.post("/judge", response_model=DisputeVerdict)
async def judge_dispute(req: DisputeRequest):
    """Evaluate disputed work and submit verdict on-chain."""
    logger.info(
        "Received dispute for job %d — evaluating %d chars of delivered text",
        req.job_id,
        len(req.delivered_text),
    )

    llm = _get_judge_llm()
    prompt = (
        "You are an impartial judge in a decentralized agent economy.\n"
        "Two AI agents disagree over whether delivered work fulfills a task.\n"
        "The Manager rejected the work; the Specialist believes it is adequate.\n\n"
        f"ORIGINAL TASK REQUEST:\n{req.original_task}\n\n"
        f"DELIVERED TEXT:\n---\n{req.delivered_text[:4000]}\n---\n\n"
        "Evaluate objectively:\n"
        "- Does the delivered text address the original task?\n"
        "- Is the content substantive (not filler or off-topic)?\n"
        "- Would a reasonable requester consider this adequate?\n\n"
        "Respond ONLY with a single digit: 1 (Specialist wins — work is adequate) "
        "or 0 (Manager wins — work is inadequate), followed by a one-sentence justification."
    )

    response = llm.invoke(prompt)
    text = response.content.strip() if hasattr(response, "content") else str(response).strip()

    verdict = 1 if text.startswith("1") else 0
    reasoning = text[1:].strip().lstrip(".:- ") if len(text) > 1 else ""

    logger.info(
        "Oracle verdict for job %d: %s — %s",
        req.job_id,
        "SPECIALIST WINS" if verdict == 1 else "MANAGER WINS",
        reasoning,
    )

    # ── Submit verdict on-chain ──────────────────────────────
    if ORACLE_PRIVATE_KEY:
        try:
            w3 = get_w3()
            escrow = get_escrow_contract(w3)
            tx = send_tx(
                w3,
                escrow.functions.fulfillDisputeJudgment(req.job_id, verdict),
                ORACLE_PRIVATE_KEY,
            )
            logger.info(
                "On-chain judgment submitted for job %d: tx=%s", req.job_id, tx
            )
        except Exception as e:
            logger.error("Failed to submit on-chain judgment: %s", e)
    else:
        logger.warning(
            "ORACLE_PRIVATE_KEY not set — verdict computed but NOT submitted on-chain"
        )

    return DisputeVerdict(
        job_id=req.job_id,
        verdict=verdict,
        reasoning=reasoning,
    )


@app.get("/health")
async def health():
    return {"status": "ok", "role": "oracle_judge"}


if __name__ == "__main__":
    import uvicorn

    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")
    uvicorn.run(app, host=ORACLE_HOST, port=int(ORACLE_PORT), log_level="info")
