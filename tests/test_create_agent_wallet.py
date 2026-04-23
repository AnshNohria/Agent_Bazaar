"""Tests for agent wallet onboarding helpers."""

from __future__ import annotations

import pytest

from create_agent_wallet import build_env_snippet, resolve_env_prefix


def test_resolve_env_prefix_standard_profiles():
    assert resolve_env_prefix("manager", "ignored") == "MANAGER"
    assert resolve_env_prefix("specialist", "ignored") == "SPECIALIST"
    assert resolve_env_prefix("oracle", "ignored") == "ORACLE"


def test_resolve_env_prefix_custom():
    assert resolve_env_prefix("custom", "researcher") == "RESEARCHER"


@pytest.mark.parametrize("bad_prefix", ["", "1BAD", "bad-hyphen", "bad space"])
def test_resolve_env_prefix_custom_invalid(bad_prefix: str):
    with pytest.raises(ValueError):
        resolve_env_prefix("custom", bad_prefix)


def test_build_env_snippet_contains_identity_fields():
    snippet = build_env_snippet(
        prefix="RESEARCHER",
        private_key="0xabc",
        address="0x1111111111111111111111111111111111111111",
        name="Ravi",
        role="it_manager",
    )

    assert "RESEARCHER_PRIVATE_KEY=0xabc" in snippet
    assert "RESEARCHER_ADDRESS=0x1111111111111111111111111111111111111111" in snippet
    assert "RESEARCHER_NAME=Ravi" in snippet
    assert "RESEARCHER_ROLE=it_manager" in snippet
