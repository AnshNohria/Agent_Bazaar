"""Unit tests for oracle arbitration endpoint behavior."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

import oracle.server as oracle_server


class _StaticJudge:
    def __init__(self, content: str):
        self._content = content

    def invoke(self, _prompt: str):
        return SimpleNamespace(content=self._content)


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.asyncio
async def test_oracle_submits_onchain_verdict_when_key_present(monkeypatch: pytest.MonkeyPatch):
    escrow = MagicMock()
    escrow.functions.fulfillDisputeJudgment.return_value = "fulfill_call"
    send_tx_mock = MagicMock(return_value="0xtx")

    monkeypatch.setattr(oracle_server, "_get_judge_llm", lambda: _StaticJudge("1. Work is sufficient."))
    monkeypatch.setattr(oracle_server, "ORACLE_PRIVATE_KEY", "0x" + "11" * 32)
    monkeypatch.setattr(oracle_server, "get_w3", lambda: object())
    monkeypatch.setattr(oracle_server, "get_escrow_contract", lambda _w3: escrow)
    monkeypatch.setattr(oracle_server, "send_tx", send_tx_mock)

    transport = ASGITransport(app=oracle_server.app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/judge",
            json={
                "job_id": 7,
                "original_task": "Summarize a paper",
                "delivered_text": "Here is a coherent summary.",
            },
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["job_id"] == 7
    assert payload["verdict"] == 1
    escrow.functions.fulfillDisputeJudgment.assert_called_once_with(7, 1)
    send_tx_mock.assert_called_once()


@pytest.mark.asyncio
async def test_oracle_returns_verdict_without_onchain_submit_when_no_key(monkeypatch: pytest.MonkeyPatch):
    send_tx_mock = MagicMock(return_value="0xtx")

    monkeypatch.setattr(oracle_server, "_get_judge_llm", lambda: _StaticJudge("0: Work is inadequate."))
    monkeypatch.setattr(oracle_server, "ORACLE_PRIVATE_KEY", "")
    monkeypatch.setattr(oracle_server, "send_tx", send_tx_mock)

    transport = ASGITransport(app=oracle_server.app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/judge",
            json={
                "job_id": 9,
                "original_task": "Research topic",
                "delivered_text": "Off-topic text",
            },
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["job_id"] == 9
    assert payload["verdict"] == 0
    assert send_tx_mock.call_count == 0
