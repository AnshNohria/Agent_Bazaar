"""RefundTool – calls refundManager on AgentEscrow when a deadline expires."""

from __future__ import annotations

from typing import Type

from crewai.tools import BaseTool
from pydantic import BaseModel, Field

from shared.blockchain import get_escrow_contract, get_w3, send_tx
from shared.config import MANAGER_PRIVATE_KEY
from shared.models import JobIdInput


class RefundInput(BaseModel):
    job_id: int = Field(..., description="On-chain job ID to refund")


class RefundTool(BaseTool):
    name: str = "refund_escrow"
    description: str = (
        "Reclaim escrowed USDC when the Specialist has missed a deadline. "
        "Works if: (a) hash deadline expired without a commit hash, or "
        "(b) delivery deadline expired without an approved delivery."
    )
    args_schema: Type[BaseModel] = RefundInput

    def _run(self, job_id: int) -> str:
        try:
            validated = JobIdInput(job_id=job_id)
            w3 = get_w3()
            escrow = get_escrow_contract(w3)

            tx_hash = send_tx(
                w3,
                escrow.functions.refundManager(validated.job_id),
                MANAGER_PRIVATE_KEY,
            )
            return f"Refund completed for job {validated.job_id}. tx={tx_hash}"

        except Exception as e:
            return f"Refund failed: {e}"
