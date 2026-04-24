"""Integration tests that exercise the protocol against a live local Anvil node.

These tests are opt-in to avoid breaking normal CI when Anvil is not running.
Run with:
    RUN_ANVIL_TESTS=1 pytest tests/test_integration_anvil_protocol.py -v
"""

from __future__ import annotations

import os
import re
from types import SimpleNamespace

import pytest
from httpx import ASGITransport, AsyncClient
from eth_account import Account
from web3 import Web3

import manager.agent as manager_agent_module
import manager.tools.approve_payment as approve_payment_module
import manager.tools.fund_escrow as fund_escrow_module
import manager.tools.raise_dispute as raise_dispute_module
import manager.tools.refund as refund_module
import oracle.server as oracle_server
import shared.blockchain as blockchain_module
from deploy_local import (
    ANVIL_KEYS,
    ANVIL_RPC,
    deploy_contract,
    load_artifact,
    register_agent,
)
from manager.tools.approve_payment import ApprovePaymentTool
from manager.tools.fund_escrow import FundEscrowTool
from manager.tools.raise_dispute import RaiseDisputeTool
from shared.config import eth_to_wei
from shared.models import DeliveryPayload


if os.getenv("RUN_ANVIL_TESTS") != "1":
    pytest.skip("Set RUN_ANVIL_TESTS=1 to run Anvil integration tests.", allow_module_level=True)


MANAGER_KEY = ANVIL_KEYS[1]
SPECIALIST_KEY = ANVIL_KEYS[2]
ORACLE_KEY = ANVIL_KEYS[3]


def _extract_job_id(tool_output: str) -> int:
    match = re.search(r"job_id=(\d+)", tool_output)
    assert match, f"Could not parse job_id from tool output: {tool_output}"
    return int(match.group(1))


def _transfer_eth(w3: Web3, from_key: str, to_addr: str, amount_eth: float) -> str:
    sender = Account.from_key(from_key)
    tx = {
        "from": sender.address,
        "to": Web3.to_checksum_address(to_addr),
        "nonce": w3.eth.get_transaction_count(sender.address),
        "gas": 21_000,
        "gasPrice": w3.eth.gas_price,
        "value": eth_to_wei(amount_eth),
        "chainId": w3.eth.chain_id,
    }
    signed = w3.eth.account.sign_transaction(tx, from_key)
    tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
    w3.eth.wait_for_transaction_receipt(tx_hash)
    return tx_hash.hex()


class _PassJudge:
    def invoke(self, _prompt: str):
        return SimpleNamespace(content="PASS - delivered work is adequate.")


class _StaticJudge:
    def __init__(self, content: str):
        self._content = content

    def invoke(self, _prompt: str):
        return SimpleNamespace(content=self._content)


@pytest.fixture()
def local_deployment() -> dict[str, str]:
    """Deploy fresh contracts and seed balances on local Anvil."""
    w3 = Web3(Web3.HTTPProvider(ANVIL_RPC))
    if not w3.is_connected():
        pytest.skip(f"Cannot connect to local Anvil at {ANVIL_RPC}")

    deployer_key = ANVIL_KEYS[0]
    manager_addr = Account.from_key(MANAGER_KEY).address
    specialist_addr = Account.from_key(SPECIALIST_KEY).address

    # Local runs may intentionally drain manager to 0 ETH; top up for integration tx execution.
    if w3.eth.get_balance(manager_addr) < eth_to_wei(1):
        _transfer_eth(w3, deployer_key, manager_addr, 5.0)

    registry_artifact = load_artifact("AgentRegistry")
    escrow_artifact = load_artifact("AgentEscrow")

    registry_addr = deploy_contract(w3, registry_artifact, deployer_key)
    escrow_addr = deploy_contract(w3, escrow_artifact, deployer_key)

    register_agent(
        w3,
        registry_addr,
        registry_artifact["abi"],
        SPECIALIST_KEY,
        "http://127.0.0.1:8001",
        "web_research",
        eth_to_wei(0.03),
    )

    return {
        "manager_addr": manager_addr,
        "specialist_addr": specialist_addr,
        "oracle_addr": Account.from_key(ORACLE_KEY).address,
        "registry_addr": registry_addr,
        "escrow_addr": escrow_addr,
    }

import shared.config as config_module


@pytest.fixture()
def patch_runtime(monkeypatch: pytest.MonkeyPatch, local_deployment: dict[str, str]):
    """Patch module-level constants so all tools point at the fresh deployment."""
    # Patch blockchain module
    monkeypatch.setattr(blockchain_module, "ALCHEMY_HTTPS_URL", ANVIL_RPC)
    monkeypatch.setattr(blockchain_module, "AGENT_ESCROW_ADDRESS", local_deployment["escrow_addr"])
    monkeypatch.setattr(blockchain_module, "AGENT_REGISTRY_ADDRESS", local_deployment["registry_addr"])
    monkeypatch.setattr(blockchain_module, "BAZAAR_FACTORY_ADDRESS", "")

    # Patch config module (get_escrow_contract/get_registry_contract re-import from config)
    monkeypatch.setattr(config_module, "ALCHEMY_HTTPS_URL", ANVIL_RPC)
    monkeypatch.setattr(config_module, "AGENT_ESCROW_ADDRESS", local_deployment["escrow_addr"])
    monkeypatch.setattr(config_module, "AGENT_REGISTRY_ADDRESS", local_deployment["registry_addr"])
    monkeypatch.setattr(config_module, "BAZAAR_FACTORY_ADDRESS", "")

    monkeypatch.setattr(fund_escrow_module, "AGENT_ESCROW_ADDRESS", local_deployment["escrow_addr"])
    monkeypatch.setattr(fund_escrow_module, "MANAGER_PRIVATE_KEY", MANAGER_KEY)
    monkeypatch.setattr(fund_escrow_module, "ORACLE_PRIVATE_KEY", ORACLE_KEY)
    monkeypatch.setattr(approve_payment_module, "MANAGER_PRIVATE_KEY", MANAGER_KEY)
    monkeypatch.setattr(raise_dispute_module, "MANAGER_PRIVATE_KEY", MANAGER_KEY)
    monkeypatch.setattr(refund_module, "MANAGER_PRIVATE_KEY", MANAGER_KEY)
    monkeypatch.setattr(manager_agent_module, "MANAGER_PRIVATE_KEY", MANAGER_KEY)

    return local_deployment


def test_end_to_end_happy_path_on_anvil(
    patch_runtime: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
):
    """Discovery -> fund escrow -> commit hash -> verify -> approve and pay."""
    deployment = patch_runtime
    monkeypatch.setattr(manager_agent_module, "_get_llm", lambda: _PassJudge())

    specialists = manager_agent_module.discover_specialists("web_research")
    assert specialists, "Expected at least one specialist in registry"
    assert specialists[0]["agent_address"].lower() == deployment["specialist_addr"].lower()

    fund_result = FundEscrowTool()._run(
        worker_address=deployment["specialist_addr"],
        usdc_amount=0.04,
        task_id="task-happy",
    )
    assert fund_result.startswith("Escrow funded."), fund_result
    job_id = _extract_job_id(fund_result)

    w3 = blockchain_module.get_w3()
    escrow = blockchain_module.get_escrow_contract(w3)

    result_text = "A concise local Anvil research result."
    data_hash = blockchain_module.sha256_hash(result_text)
    blockchain_module.send_tx(
        w3,
        escrow.functions.submitWorkHash(job_id, bytes.fromhex(data_hash[2:])),
        SPECIALIST_KEY,
    )

    approved, reason = manager_agent_module.verify_delivery(
        DeliveryPayload(task_id="task-happy", job_id=job_id, result_text=result_text)
    )
    assert approved, reason

    worker_before = w3.eth.get_balance(Web3.to_checksum_address(deployment["specialist_addr"]))
    pay_result = ApprovePaymentTool()._run(job_id=job_id)
    assert pay_result.startswith("Payment approved"), pay_result
    worker_after = w3.eth.get_balance(Web3.to_checksum_address(deployment["specialist_addr"]))

    assert worker_after - worker_before == eth_to_wei(0.04)
    assert escrow.functions.getJob(job_id).call()[5] == 2  # Approved


def test_end_to_end_dispute_resolution_on_anvil(patch_runtime: dict[str, str]):
    """Discovery -> fund -> commit -> dispute -> oracle verdict(manager wins)."""
    deployment = patch_runtime

    fund_result = FundEscrowTool()._run(
        worker_address=deployment["specialist_addr"],
        usdc_amount=0.03,
        task_id="task-dispute",
    )
    assert fund_result.startswith("Escrow funded."), fund_result
    job_id = _extract_job_id(fund_result)

    w3 = blockchain_module.get_w3()
    escrow = blockchain_module.get_escrow_contract(w3)

    data_hash = blockchain_module.sha256_hash("Intentionally poor output")
    blockchain_module.send_tx(
        w3,
        escrow.functions.submitWorkHash(job_id, bytes.fromhex(data_hash[2:])),
        SPECIALIST_KEY,
    )

    dispute_result = RaiseDisputeTool()._run(job_id=job_id)
    assert dispute_result.startswith("Dispute raised"), dispute_result
    assert escrow.functions.getJob(job_id).call()[5] == 3  # Disputed

    manager_before = w3.eth.get_balance(Web3.to_checksum_address(deployment["manager_addr"]))

    blockchain_module.send_tx(
        w3,
        escrow.functions.fulfillDisputeJudgment(job_id, 0),
        ORACLE_KEY,
    )

    manager_after = w3.eth.get_balance(Web3.to_checksum_address(deployment["manager_addr"]))
    assert manager_after - manager_before == eth_to_wei(0.03)
    assert escrow.functions.getJob(job_id).call()[5] == 4  # Refunded


@pytest.mark.asyncio
async def test_end_to_end_dispute_oracle_endpoint_decision_on_anvil(
    patch_runtime: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
):
    """Dispute is raised by manager, then resolved by Oracle /judge endpoint."""
    deployment = patch_runtime
    w3 = blockchain_module.get_w3()
    escrow = blockchain_module.get_escrow_contract(w3)

    monkeypatch.setattr(oracle_server, "_get_judge_llm", lambda: _StaticJudge("0. Work is inadequate."))
    monkeypatch.setattr(oracle_server, "ORACLE_PRIVATE_KEY", ORACLE_KEY)

    fund_result = FundEscrowTool()._run(
        worker_address=deployment["specialist_addr"],
        usdc_amount=0.02,
        task_id="task-dispute-oracle-http",
    )
    assert fund_result.startswith("Escrow funded."), fund_result
    job_id = _extract_job_id(fund_result)

    data_hash = blockchain_module.sha256_hash("Insufficient quality output")
    blockchain_module.send_tx(
        w3,
        escrow.functions.submitWorkHash(job_id, bytes.fromhex(data_hash[2:])),
        SPECIALIST_KEY,
    )

    dispute_result = RaiseDisputeTool()._run(job_id=job_id)
    assert dispute_result.startswith("Dispute raised"), dispute_result
    assert escrow.functions.getJob(job_id).call()[5] == 3  # Disputed

    manager_before = w3.eth.get_balance(Web3.to_checksum_address(deployment["manager_addr"]))

    transport = ASGITransport(app=oracle_server.app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/judge",
            json={
                "job_id": job_id,
                "original_task": "web_research: weak draft",
                "delivered_text": "Insufficient quality output",
            },
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["job_id"] == job_id
    assert payload["verdict"] == 0

    manager_after = w3.eth.get_balance(Web3.to_checksum_address(deployment["manager_addr"]))
    assert manager_after - manager_before == eth_to_wei(0.02)
    assert escrow.functions.getJob(job_id).call()[5] == 4  # Refunded
