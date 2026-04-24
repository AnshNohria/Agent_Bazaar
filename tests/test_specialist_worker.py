"""Unit tests for specialist worker behavior toggles."""

from __future__ import annotations

from types import SimpleNamespace

from specialist import worker


class _ShouldNotRunLLM:
    def invoke(self, _prompt: str):
        raise AssertionError("LLM should not be called when FORCE_BAD_OUTPUT is enabled")


def test_force_bad_output_bypasses_llm(monkeypatch):
    monkeypatch.setenv("FORCE_BAD_OUTPUT", "1")
    monkeypatch.delenv("FORCE_BAD_OUTPUT_TEXT", raising=False)
    monkeypatch.setattr(worker, "_get_llm", lambda: _ShouldNotRunLLM())

    out = worker.execute_task("web_research", "quantum cryptography")

    assert "GARBAGE OUTPUT MODE ENABLED" in out
    assert "off-topic and low quality" in out


def test_force_bad_output_uses_custom_payload(monkeypatch):
    monkeypatch.setenv("FORCE_BAD_OUTPUT", "1")
    monkeypatch.setenv("FORCE_BAD_OUTPUT_TEXT", "INTENTIONAL_BAD_PAYLOAD")
    monkeypatch.setattr(worker, "_get_llm", lambda: _ShouldNotRunLLM())

    out = worker.execute_task("generic", "anything")

    assert out == "INTENTIONAL_BAD_PAYLOAD"
