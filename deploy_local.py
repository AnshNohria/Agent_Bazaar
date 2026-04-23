"""Deploy contracts to a local Anvil node and set up test wallets.

Usage:
    1. Start Anvil:  anvil
    2. Run this:     python deploy_local.py

This script:
  - Deploys a MockUSDC token
  - Deploys AgentRegistry and AgentEscrow
  - Funds the Manager and Specialist wallets with ETH and USDC
  - Registers the Specialist on the AgentRegistry
  - Writes all addresses to .env
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from web3 import Web3
from eth_account import Account

ROOT = Path(__file__).parent

# Anvil default accounts (pre-funded with 10000 ETH each)
ANVIL_KEYS = [
    "0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80",  # [0] deployer
    "0x59c6995e998f97a5a0044966f0945389dc9e86dae88c7a8412f4603b6b78690d",  # [1] manager
    "0x5de4111afa1a4b94908f83103eb1f1706367c2e68ca870fc3fb9a804cdab365a",  # [2] specialist
    "0x7c852118294e51e653712a81e05800f419141751be58f605c371e15141b007a6",  # [3] oracle
]

ANVIL_RPC = "http://127.0.0.1:8545"


def load_artifact(name: str) -> dict:
    """Load compiled contract from Foundry out/ directory."""
    path = ROOT / "out" / f"{name}.sol" / f"{name}.json"
    with open(path) as f:
        return json.load(f)


def deploy_contract(w3: Web3, artifact: dict, deployer_key: str, *args) -> str:
    """Deploy a contract and return its address."""
    account = Account.from_key(deployer_key)
    contract = w3.eth.contract(abi=artifact["abi"], bytecode=artifact["bytecode"]["object"])
    tx = contract.constructor(*args).build_transaction({
        "from": account.address,
        "nonce": w3.eth.get_transaction_count(account.address),
        "gas": 5_000_000,
        "gasPrice": w3.eth.gas_price,
    })
    signed = w3.eth.account.sign_transaction(tx, deployer_key)
    tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash)
    return receipt["contractAddress"]


def mint_and_transfer(w3, usdc_addr, usdc_abi, from_key, to_addr, amount):
    """Transfer USDC from deployer to target."""
    account = Account.from_key(from_key)
    usdc = w3.eth.contract(address=usdc_addr, abi=usdc_abi)
    tx = usdc.functions.transfer(to_addr, amount).build_transaction({
        "from": account.address,
        "nonce": w3.eth.get_transaction_count(account.address),
        "gas": 100_000,
        "gasPrice": w3.eth.gas_price,
    })
    signed = w3.eth.account.sign_transaction(tx, from_key)
    tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
    w3.eth.wait_for_transaction_receipt(tx_hash)


def register_specialist(
    w3,
    registry_addr,
    registry_abi,
    specialist_key,
    endpoint,
    capability,
    base_price,
    name="Local Specialist",
    role="specialist",
):
    """Register the specialist on the AgentRegistry."""
    account = Account.from_key(specialist_key)
    registry = w3.eth.contract(address=registry_addr, abi=registry_abi)

    try:
        register_fn = registry.functions.registerAgentWithProfile(
            endpoint, capability, base_price, name, role
        )
    except Exception:
        register_fn = registry.functions.registerAgent(endpoint, capability, base_price)

    tx = register_fn.build_transaction({
        "from": account.address,
        "nonce": w3.eth.get_transaction_count(account.address),
        "gas": 300_000,
        "gasPrice": w3.eth.gas_price,
    })
    signed = w3.eth.account.sign_transaction(tx, specialist_key)
    tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
    w3.eth.wait_for_transaction_receipt(tx_hash)


def main():
    w3 = Web3(Web3.HTTPProvider(ANVIL_RPC))
    if not w3.is_connected():
        print("ERROR: Cannot connect to Anvil at", ANVIL_RPC)
        print("Start it with:  anvil")
        sys.exit(1)

    deployer_key = ANVIL_KEYS[0]
    manager_key = ANVIL_KEYS[1]
    specialist_key = ANVIL_KEYS[2]
    oracle_key = ANVIL_KEYS[3]

    deployer_addr = Account.from_key(deployer_key).address
    manager_addr = Account.from_key(manager_key).address
    specialist_addr = Account.from_key(specialist_key).address
    oracle_addr = Account.from_key(oracle_key).address

    print(f"Deployer:   {deployer_addr}")
    print(f"Manager:    {manager_addr}")
    print(f"Specialist: {specialist_addr}")
    print(f"Oracle:     {oracle_addr}")
    print()

    # ── Deploy MockUSDC ──────────────────────────────────────
    print("Deploying MockUSDC...")
    usdc_artifact = load_artifact("MockUSDC")
    usdc_addr = deploy_contract(w3, usdc_artifact, deployer_key)
    print(f"  MockUSDC:       {usdc_addr}")

    # ── Deploy AgentRegistry ─────────────────────────────────
    print("Deploying AgentRegistry...")
    registry_artifact = load_artifact("AgentRegistry")
    registry_addr = deploy_contract(w3, registry_artifact, deployer_key)
    print(f"  AgentRegistry:  {registry_addr}")

    # ── Deploy AgentEscrow ───────────────────────────────────
    print("Deploying AgentEscrow...")
    escrow_artifact = load_artifact("AgentEscrow")
    escrow_addr = deploy_contract(w3, escrow_artifact, deployer_key, usdc_addr)
    print(f"  AgentEscrow:    {escrow_addr}")

    # ── Fund wallets with USDC ───────────────────────────────
    usdc_abi = usdc_artifact["abi"]
    usdc_amount = 100 * 10**6  # 100 USDC

    print(f"\nFunding Manager with {usdc_amount // 10**6} USDC...")
    mint_and_transfer(w3, usdc_addr, usdc_abi, deployer_key, manager_addr, usdc_amount)

    print(f"Funding Specialist with {usdc_amount // 10**6} USDC...")
    mint_and_transfer(w3, usdc_addr, usdc_abi, deployer_key, specialist_addr, usdc_amount)

    # ── Register Specialist on-chain ─────────────────────────
    print("Registering Specialist on AgentRegistry...")
    register_specialist(
        w3, registry_addr, registry_artifact["abi"],
        specialist_key,
        "http://127.0.0.1:8001",
        "web_research",
        30_000,
        "Anvil Specialist",
        "specialist",
    )

    # ── Write .env ───────────────────────────────────────────
    env_content = f"""# ── Auto-generated by deploy_local.py ──
GROQ_API_KEY={_read_existing_env_value("GROQ_API_KEY")}

ALCHEMY_HTTPS_URL={ANVIL_RPC}
ALCHEMY_WSS_URL=ws://127.0.0.1:8545
ALCHEMY_API_KEY=local

DEPLOYER_PRIVATE_KEY={deployer_key}
MANAGER_PRIVATE_KEY={manager_key}
SPECIALIST_PRIVATE_KEY={specialist_key}

AGENT_REGISTRY_ADDRESS={registry_addr}
AGENT_ESCROW_ADDRESS={escrow_addr}
USDC_TOKEN_ADDRESS={usdc_addr}

SPECIALIST_HOST=127.0.0.1
SPECIALIST_PORT=8001

ORACLE_HOST=127.0.0.1
ORACLE_PORT=8002

ORACLE_PRIVATE_KEY={oracle_key}
"""
    env_path = ROOT / ".env"
    env_path.write_text(env_content)
    print(f"\n.env written to {env_path}")
    print("\n✓ Local deployment complete!")
    print(f"  Registry:  {registry_addr}")
    print(f"  Escrow:    {escrow_addr}")
    print(f"  MockUSDC:  {usdc_addr}")


def _read_existing_env_value(key: str) -> str:
    """Read a value from existing .env if present."""
    env_path = ROOT / ".env"
    if env_path.exists():
        for line in env_path.read_text().splitlines():
            if line.startswith(f"{key}="):
                return line.split("=", 1)[1].strip()
    return ""


if __name__ == "__main__":
    main()
