"""ApprovePaymentTool – calls approveAndPay on AgentEscrow."""

from __future__ import annotations

from typing import Type

from crewai.tools import BaseTool
from pydantic import BaseModel, Field

from shared.blockchain import get_escrow_contract, get_w3, send_tx
from shared.config import MANAGER_PRIVATE_KEY
from shared.models import JobIdInput


class ApprovePaymentInput(BaseModel):
    job_id: int = Field(..., description="On-chain job ID to approve")


class ApprovePaymentTool(BaseTool):
    name: str = "approve_payment"
    description: str = (
        "Approve a completed job and release the escrowed USDC to the "
        "Specialist's wallet. Call this after the delivered work passes "
        "both hash verification and LLM quality check."
    )
    args_schema: Type[BaseModel] = ApprovePaymentInput

    def _run(self, job_id: int) -> str:
        try:
            validated = JobIdInput(job_id=job_id)
            w3 = get_w3()
            escrow = get_escrow_contract(w3)

            tx_hash = send_tx(
                w3,
                escrow.functions.approveAndPay(validated.job_id),
                MANAGER_PRIVATE_KEY,
            )
            return f"Payment approved for job {validated.job_id}. tx={tx_hash}"

        except Exception as e:
            return f"ApprovePayment failed: {e}"
