"""Tests for flexible agent registration, factory address resolution, and any-agent work.

Run with:
    RUN_ANVIL_TESTS=1 python -m pytest tests/test_flexible_agents.py -v
"""

from __future__ import annotations

import os
import time

import pytest
from eth_account import Account
from web3 import Web3

# Skip unless Anvil is running
pytestmark = pytest.mark.skipif(
    not os.getenv("RUN_ANVIL_TESTS"),
    reason="Set RUN_ANVIL_TESTS=1 to run (requires Anvil + deploy_local.py)",
)


ANVIL_RPC = "http://127.0.0.1:8545"

DEPLOYER_KEY = "0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80"
MANAGER_KEY = "0x59c6995e998f97a5a0044966f0945389dc9e86dae88c7a8412f4603b6b78690d"
SPECIALIST_KEY = "0x5de4111afa1a4b94908f83103eb1f1706367c2e68ca870fc3fb9a804cdab365a"
ORACLE_KEY = "0x7c852118294e51e653712a81e05800f419141751be58f605c371e15141b007a6"
RESEARCHER_KEY = "0x47e179ec197488593b187f80a00eb0da91f1b9d0b13f8733639f19c30a34926a"
# Extra agent for dynamic tests
EXTRA_KEY = "0x8b3a350cf5c34c9194ca85829a2df0ec3153be0318b5e2d3348e872092edffba"


@pytest.fixture(scope="module")
def w3():
    w3 = Web3(Web3.HTTPProvider(ANVIL_RPC))
    assert w3.is_connected(), "Anvil must be running on port 8545"
    return w3


@pytest.fixture(scope="module")
def factory_contract(w3):
    from shared.config import get_factory_abi

    factory_addr = os.getenv("BAZAAR_FACTORY_ADDRESS", "")
    if not factory_addr:
        # Read from .env file directly
        from shared.config import BAZAAR_FACTORY_ADDRESS
        factory_addr = BAZAAR_FACTORY_ADDRESS
    assert factory_addr, "BAZAAR_FACTORY_ADDRESS must be set"
    return w3.eth.contract(
        address=Web3.to_checksum_address(factory_addr),
        abi=get_factory_abi(),
    )


@pytest.fixture(scope="module")
def registry_contract(w3, factory_contract):
    from shared.config import get_registry_abi

    registry_addr = factory_contract.functions.registry().call()
    return w3.eth.contract(
        address=Web3.to_checksum_address(registry_addr),
        abi=get_registry_abi(),
    )


@pytest.fixture(scope="module")
def escrow_contract(w3, factory_contract):
    from shared.config import get_escrow_abi

    escrow_addr = factory_contract.functions.escrow().call()
    return w3.eth.contract(
        address=Web3.to_checksum_address(escrow_addr),
        abi=get_escrow_abi(),
    )


@pytest.fixture(scope="module")
def usdc_contract(w3, factory_contract):
    from shared.blockchain import ERC20_ABI

    usdc_addr = factory_contract.functions.usdc().call()
    return w3.eth.contract(
        address=Web3.to_checksum_address(usdc_addr),
        abi=ERC20_ABI,
    )


def _send_tx(w3, tx_func, private_key):
    account = Account.from_key(private_key)
    tx = tx_func.build_transaction({
        "from": account.address,
        "nonce": w3.eth.get_transaction_count(account.address),
        "gas": 500_000,
        "gasPrice": w3.eth.gas_price,
    })
    signed = w3.eth.account.sign_transaction(tx, private_key)
    tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash)
    assert receipt["status"] == 1, f"Transaction reverted: {tx_hash.hex()}"
    return receipt


# ═══════════════════════════════════════════════════════════════
#  FACTORY ADDRESS RESOLUTION
# ═══════════════════════════════════════════════════════════════

class TestFactoryAddressResolution:
    def test_factory_returns_all_addresses(self, factory_contract):
        registry, escrow, usdc = factory_contract.functions.getProtocolAddresses().call()
        assert registry != "0x" + "00" * 20
        assert escrow != "0x" + "00" * 20
        assert usdc != "0x" + "00" * 20

    def test_factory_deployer_is_correct(self, factory_contract):
        deployer = factory_contract.functions.deployer().call()
        expected = Account.from_key(DEPLOYER_KEY).address
        assert deployer == expected

    def test_resolve_addresses_from_factory(self, w3, factory_contract):
        """Verify the Python config resolver works."""
        from shared import config

        # Temporarily clear addresses to test resolution
        orig_registry = config.AGENT_REGISTRY_ADDRESS
        orig_escrow = config.AGENT_ESCROW_ADDRESS

        config.AGENT_REGISTRY_ADDRESS = ""
        config.AGENT_ESCROW_ADDRESS = ""

        config.resolve_addresses_from_factory()

        assert config.AGENT_REGISTRY_ADDRESS != ""
        assert config.AGENT_ESCROW_ADDRESS != ""

        # Restore
        config.AGENT_REGISTRY_ADDRESS = orig_registry
        config.AGENT_ESCROW_ADDRESS = orig_escrow


# ═══════════════════════════════════════════════════════════════
#  ANY AGENT CAN REGISTER (any role, any price)
# ═══════════════════════════════════════════════════════════════

class TestFlexibleRegistration:
    def test_agents_already_registered(self, registry_contract):
        """deploy_local.py should have registered 3 agents."""
        count = registry_contract.functions.agentCount().call()
        assert count >= 3

    def test_new_agent_registers_with_custom_role_and_price(
        self, w3, registry_contract
    ):
        """A brand-new agent registers as 'data_analyst' at 0.10 USDC."""
        agent_addr = Account.from_key(EXTRA_KEY).address

        # Check if already registered (from prior test run)
        try:
            info = registry_contract.functions.getAgentByAddress(agent_addr).call()
            if info[4]:  # active
                pytest.skip("Agent already registered from prior run")
        except Exception:
            pass  # not registered

        _send_tx(
            w3,
            registry_contract.functions.registerAgentWithProfile(
                "http://127.0.0.1:9000",
                "data_analysis",
                100_000,  # 0.10 USDC
                "TestAnalyst",
                "data_analyst",
            ),
            EXTRA_KEY,
        )

        info = registry_contract.functions.getAgentByAddress(agent_addr).call()
        assert info[5] == "TestAnalyst"        # name
        assert info[6] == "data_analyst"       # role
        assert info[3] == 100_000              # basePrice
        assert info[2] == "data_analysis"      # capability
        assert info[4] is True                 # active

    def test_findAllAgents_returns_all_active(self, registry_contract):
        """findAllAgents should return agents regardless of capability."""
        all_agents = registry_contract.functions.findAllAgents().call()
        # We registered at least 3 in deploy_local + 1 in test above
        assert len(all_agents) >= 3


# ═══════════════════════════════════════════════════════════════
#  AGENT CAN UPDATE PROFILE (price, capability, endpoint)
# ═══════════════════════════════════════════════════════════════

class TestProfileUpdates:
    def test_agent_updates_price(self, w3, registry_contract):
        """Specialist updates their base price."""
        specialist_addr = Account.from_key(SPECIALIST_KEY).address

        # Get current price
        info_before = registry_contract.functions.getAgentByAddress(specialist_addr).call()
        old_price = info_before[3]

        new_price = old_price + 10_000  # bump

        _send_tx(
            w3,
            registry_contract.functions.updateAgentProfile(
                info_before[1],  # keep endpoint
                info_before[2],  # keep capability
                new_price,
            ),
            SPECIALIST_KEY,
        )

        info_after = registry_contract.functions.getAgentByAddress(specialist_addr).call()
        assert info_after[3] == new_price

        # Restore original price
        _send_tx(
            w3,
            registry_contract.functions.updateAgentProfile(
                info_before[1],
                info_before[2],
                old_price,
            ),
            SPECIALIST_KEY,
        )

    def test_agent_updates_capability(self, w3, registry_contract):
        """Manager agent switches capability."""
        manager_addr = Account.from_key(MANAGER_KEY).address
        info_before = registry_contract.functions.getAgentByAddress(manager_addr).call()

        _send_tx(
            w3,
            registry_contract.functions.updateAgentProfile(
                info_before[1],
                "project_management",
                info_before[3],
            ),
            MANAGER_KEY,
        )

        info_after = registry_contract.functions.getAgentByAddress(manager_addr).call()
        assert info_after[2] == "project_management"

        # Restore
        _send_tx(
            w3,
            registry_contract.functions.updateAgentProfile(
                info_before[1],
                info_before[2],
                info_before[3],
            ),
            MANAGER_KEY,
        )


# ═══════════════════════════════════════════════════════════════
#  ANY AGENT CAN HIRE AND WORK
# ═══════════════════════════════════════════════════════════════

class TestBidirectionalWork:
    def test_researcher_hires_specialist(
        self, w3, escrow_contract, usdc_contract
    ):
        """Researcher creates a job and hires Specialist."""
        researcher_addr = Account.from_key(RESEARCHER_KEY).address
        specialist_addr = Account.from_key(SPECIALIST_KEY).address
        oracle_addr = Account.from_key(ORACLE_KEY).address

        amount = 30_000  # 0.03 USDC

        # Approve USDC
        _send_tx(
            w3,
            usdc_contract.functions.approve(
                escrow_contract.address, amount
            ),
            RESEARCHER_KEY,
        )

        # Create job
        receipt = _send_tx(
            w3,
            escrow_contract.functions.createJob(
                specialist_addr,
                amount,
                int(time.time()) + 7200,
                oracle_addr,
            ),
            RESEARCHER_KEY,
        )

        # Parse job ID from logs
        logs = escrow_contract.events.JobCreated().process_receipt(receipt)
        assert len(logs) > 0
        job_id = logs[0]["args"]["jobId"]

        job = escrow_contract.functions.getJob(job_id).call()
        assert job[1] == researcher_addr  # manager field = researcher
        assert job[2] == specialist_addr  # worker field = specialist

    def test_specialist_hires_researcher(
        self, w3, escrow_contract, usdc_contract
    ):
        """Specialist creates a job with Researcher as worker — reverse!"""
        specialist_addr = Account.from_key(SPECIALIST_KEY).address
        researcher_addr = Account.from_key(RESEARCHER_KEY).address
        oracle_addr = Account.from_key(ORACLE_KEY).address

        amount = 20_000  # 0.02 USDC

        # Approve + Create
        _send_tx(
            w3,
            usdc_contract.functions.approve(
                escrow_contract.address, amount
            ),
            SPECIALIST_KEY,
        )

        receipt = _send_tx(
            w3,
            escrow_contract.functions.createJob(
                researcher_addr,
                amount,
                int(time.time()) + 7200,
                oracle_addr,
            ),
            SPECIALIST_KEY,
        )

        logs = escrow_contract.events.JobCreated().process_receipt(receipt)
        job_id = logs[0]["args"]["jobId"]

        job = escrow_contract.functions.getJob(job_id).call()
        assert job[1] == specialist_addr   # manager = specialist
        assert job[2] == researcher_addr   # worker = researcher

    def test_full_protocol_any_agent(
        self, w3, escrow_contract, usdc_contract
    ):
        """Researcher hires Manager, full protocol: create→hash→approve."""
        researcher_addr = Account.from_key(RESEARCHER_KEY).address
        manager_addr = Account.from_key(MANAGER_KEY).address
        oracle_addr = Account.from_key(ORACLE_KEY).address

        amount = 25_000

        # Fund researcher if needed
        _send_tx(
            w3,
            usdc_contract.functions.approve(escrow_contract.address, amount),
            RESEARCHER_KEY,
        )

        receipt = _send_tx(
            w3,
            escrow_contract.functions.createJob(
                manager_addr, amount, int(time.time()) + 7200, oracle_addr
            ),
            RESEARCHER_KEY,
        )

        logs = escrow_contract.events.JobCreated().process_receipt(receipt)
        job_id = logs[0]["args"]["jobId"]

        # Manager (as worker) submits hash
        data_hash = Web3.keccak(text="manager's work output")
        _send_tx(
            w3,
            escrow_contract.functions.submitWorkHash(job_id, data_hash),
            MANAGER_KEY,
        )

        job = escrow_contract.functions.getJob(job_id).call()
        assert job[5] == 1  # HashSubmitted

        # Researcher (as hirer) approves
        manager_balance_before = usdc_contract.functions.balanceOf(manager_addr).call()

        _send_tx(
            w3,
            escrow_contract.functions.approveAndPay(job_id),
            RESEARCHER_KEY,
        )

        job = escrow_contract.functions.getJob(job_id).call()
        assert job[5] == 2  # Approved

        manager_balance_after = usdc_contract.functions.balanceOf(manager_addr).call()
        assert manager_balance_after == manager_balance_before + amount


# ═══════════════════════════════════════════════════════════════
#  PRICING FLEXIBILITY
# ═══════════════════════════════════════════════════════════════

class TestFlexiblePricing:
    def test_agent_sets_any_price(self, w3, registry_contract, escrow_contract, usdc_contract):
        """Agent registers at a custom price, updates it, and a job is created at that price."""
        specialist_addr = Account.from_key(SPECIALIST_KEY).address
        researcher_addr = Account.from_key(RESEARCHER_KEY).address
        oracle_addr = Account.from_key(ORACLE_KEY).address

        # Update specialist price to 0.07 USDC (70,000)
        info = registry_contract.functions.getAgentByAddress(specialist_addr).call()
        _send_tx(
            w3,
            registry_contract.functions.updateAgentProfile(
                info[1], info[2], 70_000
            ),
            SPECIALIST_KEY,
        )

        # Verify on-chain price
        updated = registry_contract.functions.getAgentByAddress(specialist_addr).call()
        assert updated[3] == 70_000

        # Create job at the specialist's advertised price
        _send_tx(
            w3,
            usdc_contract.functions.approve(escrow_contract.address, 70_000),
            RESEARCHER_KEY,
        )

        receipt = _send_tx(
            w3,
            escrow_contract.functions.createJob(
                specialist_addr, 70_000, int(time.time()) + 7200, oracle_addr
            ),
            RESEARCHER_KEY,
        )

        logs = escrow_contract.events.JobCreated().process_receipt(receipt)
        job_id = logs[0]["args"]["jobId"]
        job = escrow_contract.functions.getJob(job_id).call()
        assert job[3] == 70_000

        # Restore price
        _send_tx(
            w3,
            registry_contract.functions.updateAgentProfile(
                info[1], info[2], info[3]
            ),
            SPECIALIST_KEY,
        )
