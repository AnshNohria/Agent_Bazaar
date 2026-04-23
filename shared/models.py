"""Pydantic models for every payload exchanged between agents."""

from __future__ import annotations

from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


# ── Enums ────────────────────────────────────────────────────

class JobStatus(str, Enum):
    CREATED = "created"
    HASH_SUBMITTED = "hash_submitted"
    DELIVERED = "delivered"
    APPROVED = "approved"
    DISPUTED = "disputed"
    REFUNDED = "refunded"


class NegotiationOutcome(str, Enum):
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    COUNTER_OFFER = "counter_offer"


# ── Off-chain payloads (Manager ↔ Specialist HTTP) ──────────

class TaskRequest(BaseModel):
    """State 0: Manager → Specialist task request."""
    task: str = Field(..., description="Capability name, e.g. 'web_research'")
    topic: str = Field(..., description="Subject of the task")
    max_budget: float = Field(..., gt=0, description="Max USDC the Manager will pay")
    manager_address: str = Field(..., description="Manager's on-chain wallet address")


class TaskQuote(BaseModel):
    """State 1: Specialist → Manager 402 response."""
    price: float = Field(..., gt=0, description="Quoted USDC price")
    wallet_address: str = Field(..., description="Specialist's wallet address")
    task_id: str = Field(..., description="Unique task identifier")
    reasoning: Optional[str] = Field(None, description="LLM justification for the quoted price")


class CounterOffer(BaseModel):
    """State 1.5: Manager → Specialist single counter-offer."""
    counter_offer: float = Field(..., gt=0)
    task_id: str
    reasoning: Optional[str] = Field(None, description="LLM justification for the counter-offer")


class NegotiationResponse(BaseModel):
    """State 1.5: Specialist → Manager negotiation reply."""
    status: NegotiationOutcome
    agreed_price: Optional[float] = None
    task_id: str
    reasoning: Optional[str] = Field(None, description="LLM justification for accept/reject")


class DeliveryPayload(BaseModel):
    """State 4B: Specialist → Manager off-chain delivery."""
    task_id: str
    job_id: int
    result_text: str


class DeliveryAck(BaseModel):
    """Manager → Specialist delivery acknowledgement."""
    task_id: str
    job_id: int
    hash_match: bool
    approved: bool
    reason: Optional[str] = None


# ── On-chain tool inputs (Pydantic validation before tx) ────

class CreateJobInput(BaseModel):
    """Validated input for FundEscrowTool (createJob)."""
    worker_address: str
    usdc_amount: float = Field(..., gt=0)
    task_id: str


class SubmitHashInput(BaseModel):
    """Validated input for submitWorkHash."""
    job_id: int
    data_hash: str = Field(..., min_length=64, max_length=66)


class JobIdInput(BaseModel):
    """Generic single-job-id input for approve / dispute / refund."""
    job_id: int


# ── Oracle / dispute ────────────────────────────────────────

class DisputeRequest(BaseModel):
    """Payload sent to the Oracle Judge fallback server."""
    job_id: int
    original_task: str
    delivered_text: str


class DisputeVerdict(BaseModel):
    """Oracle Judge response."""
    job_id: int
    verdict: int = Field(..., ge=0, le=1, description="1 = pass, 0 = fail")
    reasoning: Optional[str] = None


# ── Agent Registry ───────────────────────────────────────────

class AgentRegistryEntry(BaseModel):
    """A single entry returned from the on-chain AgentRegistry."""
    agent_address: str
    endpoint: str
    capability: str
    base_price: float
    name: Optional[str] = None
    role: Optional[str] = None
