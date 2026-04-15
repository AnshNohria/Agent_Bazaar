"""Tests for the Specialist negotiation endpoints.

LLM calls are mocked for deterministic unit-test behavior.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from httpx import AsyncClient, ASGITransport

from shared.models import NegotiationOutcome


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _mock_llm_accept():
    """Return a mock LLM that produces an 'accept' pricing / negotiation decision."""
    mock = MagicMock()
    mock.invoke.return_value = MagicMock(
        content='{"price": 0.035, "reasoning": "Fair price for research task"}'
    )
    return mock


def _mock_llm_accept_counter():
    """Return a mock LLM that accepts a counter-offer."""
    mock = MagicMock()
    mock.invoke.return_value = MagicMock(
        content='{"decision": "accept", "reasoning": "Counter-offer is above my minimum"}'
    )
    return mock


def _mock_llm_reject_counter():
    """Return a mock LLM that rejects a counter-offer."""
    mock = MagicMock()
    mock.invoke.return_value = MagicMock(
        content='{"decision": "reject", "reasoning": "Counter-offer is too low"}'
    )
    return mock


@pytest.mark.asyncio
@patch("specialist.server._get_llm", return_value=_mock_llm_accept())
async def test_task_returns_402(_mock):
    from specialist.server import app

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/task",
            json={
                "task": "web_research",
                "topic": "AI agents",
                "max_budget": 0.05,
                "manager_address": "0x" + "a" * 40,
            },
            headers={"X-Manager-Address": "0x" + "a" * 40},
        )
    assert resp.status_code == 402
    data = resp.json()
    assert "price" in data
    assert "task_id" in data
    assert "wallet_address" in data
    assert "reasoning" in data


@pytest.mark.asyncio
@patch("specialist.server._get_llm", return_value=_mock_llm_accept_counter())
async def test_counter_offer_accepted(_mock):
    from specialist.server import app, _pending_tasks

    task_id = "test-co-1"
    _pending_tasks[task_id] = {
        "task": "web_research",
        "topic": "test",
        "manager_address": "0x" + "b" * 40,
        "quoted_price": 0.04,
        "reasoning": "Standard rate",
        "agreed": False,
    }

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/counter-offer",
            json={"counter_offer": 0.025, "task_id": task_id},
        )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == NegotiationOutcome.ACCEPTED
    assert data["reasoning"] is not None


@pytest.mark.asyncio
@patch("specialist.server._get_llm", return_value=_mock_llm_reject_counter())
async def test_counter_offer_rejected_by_llm(_mock):
    """LLM decides the counter-offer is unacceptable."""
    from specialist.server import app, _pending_tasks

    task_id = "test-co-reject"
    _pending_tasks[task_id] = {
        "task": "web_research",
        "topic": "test",
        "manager_address": "0x" + "d" * 40,
        "quoted_price": 0.04,
        "reasoning": "Complex task",
        "agreed": False,
    }

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/counter-offer",
            json={"counter_offer": 0.025, "task_id": task_id},
        )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == NegotiationOutcome.REJECTED
    assert data["reasoning"] is not None


@pytest.mark.asyncio
async def test_counter_offer_rejected_below_minimum():
    """Counter-offer below absolute floor is always rejected (even by fallback)."""
    from specialist.server import app, _pending_tasks

    task_id = "test-co-2"
    _pending_tasks[task_id] = {
        "task": "web_research",
        "topic": "test",
        "manager_address": "0x" + "c" * 40,
        "quoted_price": 0.04,
        "reasoning": "Standard rate",
        "agreed": False,
    }

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/counter-offer",
            json={"counter_offer": 0.001, "task_id": task_id},
        )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == NegotiationOutcome.REJECTED


@pytest.mark.asyncio
async def test_health_endpoint():
    from specialist.server import app

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"
