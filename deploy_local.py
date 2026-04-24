"""Deploy contracts to a local Anvil node and set up test wallets.

Usage:
    1. Start Anvil:  anvil
    2. Run this:     python deploy_local.py

This script:
  - Deploys BazaarFactory (which creates AgentRegistry + AgentEscrow)
  - Registers sample agents on the AgentRegistry with base ETH prices
  - Writes BAZAAR_FACTORY_ADDRESS (plus derived addresses) to .env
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
    "0x47e179ec197488593b187f80a00eb0da91f1b9d0b13f8733639f19c30a34926a",  # [4] researcher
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


def register_agent(
    w3,
    registry_addr,
    registry_abi,
    agent_key,
    endpoint,
    capability,
    base_price,
    name="Agent",
    role="agent",
):
    """Register any agent on the AgentRegistry."""
    account = Account.from_key(agent_key)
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
    signed = w3.eth.account.sign_transaction(tx, agent_key)
    tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
    w3.eth.wait_for_transaction_receipt(tx_hash)


def drain_account_to_zero(w3: Web3, from_key: str, to_addr: str) -> str:
    """Drain an EOA to ~0 ETH by transferring out balance minus transfer gas."""
    account = Account.from_key(from_key)
    from_addr = account.address

    gas_limit = 21_000
    gas_price = w3.eth.gas_price
    balance = w3.eth.get_balance(from_addr)
    transferable = balance - (gas_limit * gas_price)

    if transferable <= 0:
        return ""

    tx = {
        "from": from_addr,
        "to": Web3.to_checksum_address(to_addr),
        "nonce": w3.eth.get_transaction_count(from_addr),
        "gas": gas_limit,
        "gasPrice": gas_price,
        "value": transferable,
        "chainId": w3.eth.chain_id,
    }
    signed = w3.eth.account.sign_transaction(tx, from_key)
    tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
    w3.eth.wait_for_transaction_receipt(tx_hash)
    return tx_hash.hex()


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
    researcher_key = ANVIL_KEYS[4]

    deployer_addr = Account.from_key(deployer_key).address
    manager_addr = Account.from_key(manager_key).address
    specialist_addr = Account.from_key(specialist_key).address
    oracle_addr = Account.from_key(oracle_key).address
    researcher_addr = Account.from_key(researcher_key).address

    print(f"Deployer:    {deployer_addr}")
    print(f"Manager:     {manager_addr}")
    print(f"Specialist:  {specialist_addr}")
    print(f"Oracle:      {oracle_addr}")
    print(f"Researcher:  {researcher_addr}")
    print()

    # ── Deploy BazaarFactory (creates Registry + Escrow) ─────
    print("Deploying BazaarFactory...")
    factory_artifact = load_artifact("BazaarFactory")
    factory_addr = deploy_contract(w3, factory_artifact, deployer_key)
    print(f"  BazaarFactory:  {factory_addr}")

    # Read derived addresses from factory
    factory = w3.eth.contract(address=factory_addr, abi=factory_artifact["abi"])
    registry_addr = factory.functions.registry().call()
    escrow_addr = factory.functions.escrow().call()
    print(f"  AgentRegistry:  {registry_addr}  (derived from factory)")
    print(f"  AgentEscrow:    {escrow_addr}  (derived from factory)")

    # ── Register agents on-chain ─────────────────────────────
    registry_abi = load_artifact("AgentRegistry")["abi"]

    print("Registering Specialist agent...")
    register_agent(
        w3, registry_addr, registry_abi,
        specialist_key,
        "http://127.0.0.1:8001",
        "web_research",
        30_000_000_000_000_000,  # 0.03 ETH
        "Anvil Specialist",
        "specialist",
    )

    print("Registering Manager agent...")
    register_agent(
        w3, registry_addr, registry_abi,
        manager_key,
        "http://127.0.0.1:8000",
        "coordination",
        50_000_000_000_000_000,  # 0.05 ETH
        "Anvil Manager",
        "manager",
    )

    print("Registering Researcher agent...")
    register_agent(
        w3, registry_addr, registry_abi,
        researcher_key,
        "http://127.0.0.1:8002",
        "web_research",
        25_000_000_000_000_000,  # 0.025 ETH
        "Anvil Researcher",
        "researcher",
    )

    print("Draining Manager ETH balance to 0 for wallet-funding flow...")
    drain_tx = drain_account_to_zero(w3, manager_key, deployer_addr)
    manager_final_balance = w3.eth.get_balance(manager_addr)
    print(f"  drain tx: {drain_tx or 'no-op'}")
    print(f"  manager ETH after drain: {w3.from_wei(manager_final_balance, 'ether')}")

    # ── Write .env ───────────────────────────────────────────
    env_content = f"""# ── Auto-generated by deploy_local.py ──
GROQ_API_KEY={_read_existing_env_value("GROQ_API_KEY")}

ALCHEMY_HTTPS_URL={ANVIL_RPC}
ALCHEMY_WSS_URL=ws://127.0.0.1:8545
ALCHEMY_API_KEY=local

DEPLOYER_PRIVATE_KEY={deployer_key}
MANAGER_PRIVATE_KEY={manager_key}
SPECIALIST_PRIVATE_KEY={specialist_key}

# ── Single factory address (the only address you need) ──
BAZAAR_FACTORY_ADDRESS={factory_addr}

# ── Derived addresses (auto-resolved from factory, kept for tooling) ──
AGENT_REGISTRY_ADDRESS={registry_addr}
AGENT_ESCROW_ADDRESS={escrow_addr}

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
    print(f"  Factory:   {factory_addr}  ← only address you need")
    print(f"  Registry:  {registry_addr}")
    print(f"  Escrow:    {escrow_addr}")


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
