"""Centralised configuration loaded from .env at project root."""

from __future__ import annotations

import os
import json
from pathlib import Path
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name, str(default))
    try:
        return float(raw)
    except (TypeError, ValueError):
        return default

# ── LLM ──────────────────────────────────────────────────────
GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL: str = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

# ── Blockchain ───────────────────────────────────────────────
ALCHEMY_API_KEY: str = os.getenv("ALCHEMY_API_KEY", "")
ALCHEMY_HTTPS_URL: str = os.getenv(
    "ALCHEMY_HTTPS_URL",
    f"https://base-sepolia.g.alchemy.com/v2/{ALCHEMY_API_KEY}",
)
ALCHEMY_WSS_URL: str = os.getenv(
    "ALCHEMY_WSS_URL",
    f"wss://base-sepolia.g.alchemy.com/v2/{ALCHEMY_API_KEY}",
)

# ── Wallets ──────────────────────────────────────────────────
DEPLOYER_PRIVATE_KEY: str = os.getenv("DEPLOYER_PRIVATE_KEY", "")
MANAGER_PRIVATE_KEY: str = os.getenv("MANAGER_PRIVATE_KEY", "")
SPECIALIST_PRIVATE_KEY: str = os.getenv("SPECIALIST_PRIVATE_KEY", "")
ORACLE_PRIVATE_KEY: str = os.getenv("ORACLE_PRIVATE_KEY", "")

# ── Agent identity/profile defaults ──────────────────────────
MANAGER_NAME: str = os.getenv("MANAGER_NAME", "Manager Agent")
MANAGER_ROLE: str = os.getenv("MANAGER_ROLE", "manager")
SPECIALIST_NAME: str = os.getenv("SPECIALIST_NAME", "Specialist Agent")
SPECIALIST_ROLE: str = os.getenv("SPECIALIST_ROLE", "specialist")
SPECIALIST_CAPABILITY: str = os.getenv("SPECIALIST_CAPABILITY", "web_research")
SPECIALIST_BASE_PRICE_USDC: float = _env_float("SPECIALIST_BASE_PRICE_USDC", 0.03)

# ── Contract addresses (populated after deployment) ──────────
AGENT_REGISTRY_ADDRESS: str = os.getenv("AGENT_REGISTRY_ADDRESS", "")
AGENT_ESCROW_ADDRESS: str = os.getenv("AGENT_ESCROW_ADDRESS", "")

# Base Sepolia testnet USDC (Circle faucet)
USDC_TOKEN_ADDRESS: str = os.getenv(
    "USDC_TOKEN_ADDRESS",
    "0x036CbD53842c5426634e7929541eC2318f3dCF7e",
)

# ── Specialist server ────────────────────────────────────────
SPECIALIST_HOST: str = os.getenv("SPECIALIST_HOST", "127.0.0.1")
SPECIALIST_PORT: int = int(os.getenv("SPECIALIST_PORT", "8001"))

# ── Oracle fallback server ───────────────────────────────────
ORACLE_HOST: str = os.getenv("ORACLE_HOST", "127.0.0.1")
ORACLE_PORT: int = int(os.getenv("ORACLE_PORT", "8002"))

# ── Protocol constants ───────────────────────────────────────
HASH_DEADLINE_SECONDS: int = 2 * 60 * 60       # 2 hours
DELIVERY_DEADLINE_SECONDS: int = 1 * 60 * 60   # 1 hour
USDC_DECIMALS: int = 6                          # USDC uses 6 decimals

# ── ABI loaders ──────────────────────────────────────────────
_ABI_DIR = ROOT_DIR / "out"


def _load_abi(contract_name: str) -> list:
    """Load compiled ABI from Foundry's out/ directory."""
    abi_path = _ABI_DIR / f"{contract_name}.sol" / f"{contract_name}.json"
    if not abi_path.exists():
        return []
    with open(abi_path) as f:
        return json.load(f).get("abi", [])


def get_registry_abi() -> list:
    return _load_abi("AgentRegistry")


def get_escrow_abi() -> list:
    return _load_abi("AgentEscrow")


def usdc_to_wei(amount: float) -> int:
    """Convert a human-readable USDC amount to its on-chain integer form."""
    return int(amount * (10 ** USDC_DECIMALS))


def wei_to_usdc(amount: int) -> float:
    """Convert an on-chain USDC integer back to human-readable form."""
    return amount / (10 ** USDC_DECIMALS)
