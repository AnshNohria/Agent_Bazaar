"""Unit tests for deploy_testnet helpers."""

from __future__ import annotations

import pytest

from deploy_testnet import parse_deployed_addresses, upsert_env_values


def test_parse_deployed_addresses_success():
    output = """
Network chain ID: 84532
AgentRegistry deployed to: 0x1111111111111111111111111111111111111111
AgentEscrow   deployed to: 0x2222222222222222222222222222222222222222
USDC used by escrow: 0x3333333333333333333333333333333333333333
"""

    parsed = parse_deployed_addresses(output)

    assert parsed.registry == "0x1111111111111111111111111111111111111111"
    assert parsed.escrow == "0x2222222222222222222222222222222222222222"
    assert parsed.usdc == "0x3333333333333333333333333333333333333333"


def test_parse_deployed_addresses_raises_when_missing_fields():
    output = "AgentRegistry deployed to: 0x1111111111111111111111111111111111111111"

    with pytest.raises(ValueError):
        parse_deployed_addresses(output)


def test_upsert_env_values_updates_existing_and_appends_missing():
    existing = """# comment
ALCHEMY_HTTPS_URL=https://old.example
AGENT_REGISTRY_ADDRESS=0xoldregistry
"""
    updates = {
        "AGENT_REGISTRY_ADDRESS": "0x0000000000000000000000000000000000000001",
        "AGENT_ESCROW_ADDRESS": "0x0000000000000000000000000000000000000002",
    }

    updated = upsert_env_values(existing, updates)

    assert "AGENT_REGISTRY_ADDRESS=0x0000000000000000000000000000000000000001" in updated
    assert "AGENT_ESCROW_ADDRESS=0x0000000000000000000000000000000000000002" in updated
    assert "ALCHEMY_HTTPS_URL=https://old.example" in updated
