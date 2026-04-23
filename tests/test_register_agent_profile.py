"""Tests for register_agent_profile argument validation."""

from __future__ import annotations

from argparse import Namespace

import pytest

from register_agent_profile import _register_profile


def _args(**overrides):
    base = {
        "name": "Ravi",
        "role": "manager",
        "endpoint": "http://localhost:8000",
        "capability": "coordination",
        "base_price_usdc": 0.01,
        "private_key": "",
        "rpc_url": "http://localhost:8545",
        "registry_address": "0x1111111111111111111111111111111111111111",
        "update_if_registered": False,
    }
    base.update(overrides)
    return Namespace(**base)


def test_register_profile_requires_private_key():
    with pytest.raises(ValueError, match="Missing private key"):
        _register_profile(_args(private_key=""))


def test_register_profile_requires_non_negative_price():
    with pytest.raises(ValueError, match="must be >= 0"):
        _register_profile(
            _args(
                private_key="0x" + "11" * 32,
                base_price_usdc=-0.01,
            )
        )
