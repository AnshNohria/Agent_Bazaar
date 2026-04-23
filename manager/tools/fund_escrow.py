"""FundEscrowTool – calls createJob on AgentEscrow with native ETH."""

from __future__ import annotations

import time
from typing import Type

from crewai.tools import BaseTool
from pydantic import BaseModel, Field
from web3._utils.events import EventLogErrorFlags

from shared.blockchain import (
    get_escrow_contract,
    get_w3,
    send_tx,
)
from shared.config import (
    AGENT_ESCROW_ADDRESS,
    HASH_DEADLINE_SECONDS,
    MANAGER_PRIVATE_KEY,
    ORACLE_PRIVATE_KEY,
    eth_to_wei,
)
from shared.models import CreateJobInput


class FundEscrowInput(BaseModel):
    worker_address: str = Field(..., description="Specialist's wallet address")
    eth_amount: float = Field(..., gt=0, description="ETH to lock in escrow")
    task_id: str = Field(..., description="Off-chain task identifier")


class FundEscrowTool(BaseTool):
    name: str = "fund_escrow"
    description: str = (
        "Lock ETH in the AgentEscrow smart contract to fund a new job. "
        "Sends native ETH with the createJob call. "
        "Returns the on-chain job ID."
    )
    args_schema: Type[BaseModel] = FundEscrowInput

    # oracle address – in prototype, the oracle FastAPI server's wallet
    oracle_address: str = Field(default="")

    def _run(self, worker_address: str, eth_amount: float = 0, usdc_amount: float = 0, task_id: str = "") -> str:
        """Run the escrow funding. Accepts eth_amount or legacy usdc_amount."""
        amount = eth_amount or usdc_amount  # backwards compat
        try:
            validated = CreateJobInput(
                worker_address=worker_address,
                usdc_amount=amount,
                task_id=task_id,
            )
            w3 = get_w3()
            escrow = get_escrow_contract(w3)
            hash_deadline = int(time.time()) + HASH_DEADLINE_SECONDS
            amount_wei = eth_to_wei(amount)

            if self.oracle_address:
                oracle_addr = self.oracle_address
            elif ORACLE_PRIVATE_KEY:
                oracle_addr = w3.eth.account.from_key(ORACLE_PRIVATE_KEY).address
            else:
                oracle_addr = w3.eth.account.from_key(MANAGER_PRIVATE_KEY).address

            tx_hash = send_tx(
                w3,
                escrow.functions.createJob(
                    w3.to_checksum_address(validated.worker_address),
                    amount_wei,
                    hash_deadline,
                    w3.to_checksum_address(oracle_addr),
                ),
                MANAGER_PRIVATE_KEY,
                value=amount_wei,
            )

            receipt = w3.eth.get_transaction_receipt(tx_hash)
            try:
                logs = escrow.events.JobCreated().process_receipt(
                    receipt,
                    errors=EventLogErrorFlags.Discard,
                )
                job_id = logs[0]["args"]["jobId"] if logs else "unknown"
            except Exception:
                job_id = escrow.functions.nextJobId().call() - 1

            return (
                f"Escrow funded. job_id={job_id}, amount={amount} ETH, "
                f"tx={tx_hash}"
            )

        except Exception as e:
            return f"FundEscrow failed: {e}"
