"""Tests for shared blockchain utilities (offline / no RPC needed)."""

from __future__ import annotations

from shared.blockchain import sha256_hash
from shared.config import usdc_to_wei, wei_to_usdc


class TestUsdcConversion:
    def test_to_wei(self):
        assert usdc_to_wei(1.0) == 1_000_000
        assert usdc_to_wei(0.05) == 50_000
        assert usdc_to_wei(0) == 0

    def test_to_usdc(self):
        assert wei_to_usdc(1_000_000) == 1.0
        assert wei_to_usdc(50_000) == 0.05

    def test_roundtrip(self):
        for val in [0.01, 0.05, 1.0, 100.0]:
            assert abs(wei_to_usdc(usdc_to_wei(val)) - val) < 1e-9


class TestSha256Hash:
    def test_deterministic(self):
        text = "hello world"
        h1 = sha256_hash(text)
        h2 = sha256_hash(text)
        assert h1 == h2

    def test_prefix(self):
        h = sha256_hash("test")
        assert h.startswith("0x")
        assert len(h) == 66  # 0x + 64 hex chars

    def test_different_inputs(self):
        h1 = sha256_hash("alpha")
        h2 = sha256_hash("beta")
        assert h1 != h2
