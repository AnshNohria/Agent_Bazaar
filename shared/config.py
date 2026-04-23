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
SPECIALIST_BASE_PRICE_ETH: float = _env_float("SPECIALIST_BASE_PRICE_ETH", 0.03)

# ── Contract addresses (populated after deployment) ──────────
# The BAZAAR_FACTORY_ADDRESS is the single address you need.
# Registry & Escrow are auto-derived from the factory on first use.
BAZAAR_FACTORY_ADDRESS: str = os.getenv("BAZAAR_FACTORY_ADDRESS", "")
AGENT_REGISTRY_ADDRESS: str = os.getenv("AGENT_REGISTRY_ADDRESS", "")
AGENT_ESCROW_ADDRESS: str = os.getenv("AGENT_ESCROW_ADDRESS", "")

# ── Specialist server ────────────────────────────────────────
SPECIALIST_HOST: str = os.getenv("SPECIALIST_HOST", "127.0.0.1")
SPECIALIST_PORT: int = int(os.getenv("SPECIALIST_PORT", "8001"))

# ── Oracle fallback server ───────────────────────────────────
ORACLE_HOST: str = os.getenv("ORACLE_HOST", "127.0.0.1")
ORACLE_PORT: int = int(os.getenv("ORACLE_PORT", "8002"))

# ── Protocol constants ───────────────────────────────────────
HASH_DEADLINE_SECONDS: int = 2 * 60 * 60       # 2 hours
DELIVERY_DEADLINE_SECONDS: int = 1 * 60 * 60   # 1 hour
ETH_DECIMALS: int = 18                          # Native ETH uses 18 decimals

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


def get_factory_abi() -> list:
    return _load_abi("BazaarFactory")


def eth_to_wei(amount: float) -> int:
    """Convert a human-readable ETH amount to its on-chain wei form."""
    return int(amount * (10 ** ETH_DECIMALS))


def wei_to_eth(amount: int) -> float:
    """Convert an on-chain wei integer back to human-readable ETH."""
    return amount / (10 ** ETH_DECIMALS)


def resolve_addresses_from_factory() -> None:
    """If BAZAAR_FACTORY_ADDRESS is set but Registry/Escrow are not,
    read them from the factory contract on-chain."""
    global AGENT_REGISTRY_ADDRESS, AGENT_ESCROW_ADDRESS

    if not BAZAAR_FACTORY_ADDRESS:
        return
    if AGENT_REGISTRY_ADDRESS and AGENT_ESCROW_ADDRESS:
        return  # already populated

    from web3 import Web3

    w3 = Web3(Web3.HTTPProvider(ALCHEMY_HTTPS_URL))
    factory = w3.eth.contract(
        address=Web3.to_checksum_address(BAZAAR_FACTORY_ADDRESS),
        abi=get_factory_abi(),
    )
    registry_addr, escrow_addr = factory.functions.getProtocolAddresses().call()
    AGENT_REGISTRY_ADDRESS = registry_addr
    AGENT_ESCROW_ADDRESS = escrow_addr
