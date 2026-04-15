"""Tests for Pydantic payload models."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from shared.models import (
    CounterOffer,
    CreateJobInput,
    DeliveryPayload,
    DisputeRequest,
    DisputeVerdict,
    JobIdInput,
    NegotiationOutcome,
    NegotiationResponse,
    SubmitHashInput,
    TaskQuote,
    TaskRequest,
)


class TestTaskRequest:
    def test_valid(self):
        req = TaskRequest(
            task="web_research",
            topic="quantum computing",
            max_budget=0.05,
            manager_address="0x1234567890abcdef1234567890abcdef12345678",
        )
        assert req.task == "web_research"
        assert req.max_budget == 0.05

    def test_budget_must_be_positive(self):
        with pytest.raises(ValidationError):
            TaskRequest(
                task="web_research",
                topic="test",
                max_budget=-1,
                manager_address="0xabc",
            )


class TestTaskQuote:
    def test_valid(self):
        q = TaskQuote(price=0.04, wallet_address="0xABC", task_id="9876")
        assert q.price == 0.04
        assert q.task_id == "9876"


class TestCounterOffer:
    def test_valid(self):
        co = CounterOffer(counter_offer=0.03, task_id="9876")
        assert co.counter_offer == 0.03


class TestNegotiationResponse:
    def test_accepted(self):
        nr = NegotiationResponse(
            status=NegotiationOutcome.ACCEPTED,
            agreed_price=0.035,
            task_id="9876",
        )
        assert nr.status == NegotiationOutcome.ACCEPTED

    def test_rejected(self):
        nr = NegotiationResponse(
            status=NegotiationOutcome.REJECTED,
            task_id="9876",
        )
        assert nr.agreed_price is None


class TestCreateJobInput:
    def test_valid(self):
        inp = CreateJobInput(
            worker_address="0xABC",
            usdc_amount=0.04,
            task_id="test-1",
        )
        assert inp.usdc_amount == 0.04

    def test_amount_must_be_positive(self):
        with pytest.raises(ValidationError):
            CreateJobInput(worker_address="0x1", usdc_amount=0, task_id="t")


class TestSubmitHashInput:
    def test_valid_hash(self):
        h = "a" * 64
        inp = SubmitHashInput(job_id=1, data_hash=h)
        assert inp.data_hash == h

    def test_hash_too_short(self):
        with pytest.raises(ValidationError):
            SubmitHashInput(job_id=1, data_hash="abc")


class TestDeliveryPayload:
    def test_roundtrip(self):
        dp = DeliveryPayload(
            task_id="t1", job_id=42, result_text="Hello world"
        )
        data = dp.model_dump()
        restored = DeliveryPayload(**data)
        assert restored.result_text == "Hello world"


class TestDisputeModels:
    def test_dispute_request(self):
        dr = DisputeRequest(
            job_id=1,
            original_task="web research on AI",
            delivered_text="Some text here",
        )
        assert dr.job_id == 1

    def test_verdict_range(self):
        v = DisputeVerdict(job_id=1, verdict=1, reasoning="Good work")
        assert v.verdict == 1

        with pytest.raises(ValidationError):
            DisputeVerdict(job_id=1, verdict=2)
