"""Unit tests for manager deadline watcher logic."""

from __future__ import annotations

import asyncio
import time

import pytest

import manager.run as manager_run


class _Call:
    def __init__(self, value):
        self._value = value

    def call(self):
        return self._value


class _Functions:
    def __init__(self, job_tuple):
        self._job_tuple = job_tuple

    def getJob(self, _job_id):
        return _Call(self._job_tuple)


class _Escrow:
    def __init__(self, job_tuple):
        self.functions = _Functions(job_tuple)


@pytest.mark.asyncio
async def test_watcher_refunds_when_hash_deadline_expired(monkeypatch: pytest.MonkeyPatch):
    now = int(time.time())
    # status=0 (Created), hashDeadline in the past
    expired_created_job = (0, "", "", 0, b"", 0, now - 10, 0, "")

    calls: list[int] = []

    class _FakeRefundTool:
        def _run(self, job_id: int) -> str:
            calls.append(job_id)
            return f"Refund completed for {job_id}"

    monkeypatch.setattr(manager_run, "get_w3", lambda: object())
    monkeypatch.setattr(manager_run, "get_escrow_contract", lambda _w3: _Escrow(expired_created_job))
    monkeypatch.setattr(manager_run, "RefundTool", _FakeRefundTool)

    stop = asyncio.Event()
    await manager_run._watch_deadlines(job_id=7, stop=stop, poll_interval=0)

    assert calls == [7]
    assert stop.is_set()


@pytest.mark.asyncio
async def test_watcher_refunds_when_delivery_deadline_expired(monkeypatch: pytest.MonkeyPatch):
    now = int(time.time())
    # status=1 (HashSubmitted), deliveryDeadline in the past
    expired_delivery_job = (0, "", "", 0, b"", 1, now + 100, now - 1, "")

    calls: list[int] = []

    class _FakeRefundTool:
        def _run(self, job_id: int) -> str:
            calls.append(job_id)
            return f"Refund completed for {job_id}"

    monkeypatch.setattr(manager_run, "get_w3", lambda: object())
    monkeypatch.setattr(manager_run, "get_escrow_contract", lambda _w3: _Escrow(expired_delivery_job))
    monkeypatch.setattr(manager_run, "RefundTool", _FakeRefundTool)

    stop = asyncio.Event()
    await manager_run._watch_deadlines(job_id=9, stop=stop, poll_interval=0)

    assert calls == [9]
    assert stop.is_set()


@pytest.mark.asyncio
async def test_watcher_stops_for_terminal_state_without_refund(monkeypatch: pytest.MonkeyPatch):
    now = int(time.time())
    # status=2 (Approved), should stop without attempting a refund
    approved_job = (0, "", "", 0, b"", 2, now + 100, now + 100, "")

    calls: list[int] = []

    class _FakeRefundTool:
        def _run(self, job_id: int) -> str:
            calls.append(job_id)
            return f"Refund completed for {job_id}"

    monkeypatch.setattr(manager_run, "get_w3", lambda: object())
    monkeypatch.setattr(manager_run, "get_escrow_contract", lambda _w3: _Escrow(approved_job))
    monkeypatch.setattr(manager_run, "RefundTool", _FakeRefundTool)

    stop = asyncio.Event()
    await manager_run._watch_deadlines(job_id=13, stop=stop, poll_interval=0)

    assert calls == []
    assert not stop.is_set()
