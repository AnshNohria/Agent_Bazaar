"""RaiseDisputeTool – calls raiseDispute on AgentEscrow."""

from __future__ import annotations

from typing import Type

from crewai.tools import BaseTool
from pydantic import BaseModel, Field

from shared.blockchain import get_escrow_contract, get_w3, send_tx
from shared.config import MANAGER_PRIVATE_KEY
from shared.models import JobIdInput


class RaiseDisputeInput(BaseModel):
    job_id: int = Field(..., description="On-chain job ID to dispute")


class RaiseDisputeTool(BaseTool):
    name: str = "raise_dispute"
    description: str = (
        "Raise a formal dispute for a job where the delivered work failed "
        "quality verification. This pauses the escrow and hands control "
        "to the Oracle Judge for independent arbitration."
    )
    args_schema: Type[BaseModel] = RaiseDisputeInput

    def _run(self, job_id: int) -> str:
        try:
            validated = JobIdInput(job_id=job_id)
            w3 = get_w3()
            escrow = get_escrow_contract(w3)

            tx_hash = send_tx(
                w3,
                escrow.functions.raiseDispute(validated.job_id),
                MANAGER_PRIVATE_KEY,
            )
            return f"Dispute raised for job {validated.job_id}. tx={tx_hash}"

        except Exception as e:
            return f"RaiseDispute failed: {e}"
