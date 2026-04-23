"""Web3 helpers: contract instances, event listeners, tx utilities."""

from __future__ import annotations

import asyncio
import hashlib
import logging
from typing import Any, Callable

from web3 import Web3
from web3.middleware import ExtraDataToPOAMiddleware
from eth_account import Account

from shared.config import (
    ALCHEMY_HTTPS_URL,
    ALCHEMY_WSS_URL,
    AGENT_ESCROW_ADDRESS,
    AGENT_REGISTRY_ADDRESS,
    BAZAAR_FACTORY_ADDRESS,
    get_escrow_abi,
    get_factory_abi,
    get_registry_abi,
    resolve_addresses_from_factory,
    eth_to_wei,
)

logger = logging.getLogger(__name__)



def get_w3() -> Web3:
    """Return a Web3 instance connected to Base Sepolia via HTTPS."""
    w3 = Web3(Web3.HTTPProvider(ALCHEMY_HTTPS_URL))
    w3.middleware_onion.inject(ExtraDataToPOAMiddleware, layer=0)
    return w3


def get_account(private_key: str) -> Account:
    return Account.from_key(private_key)


def get_escrow_contract(w3: Web3 | None = None):
    resolve_addresses_from_factory()
    from shared.config import AGENT_ESCROW_ADDRESS as addr
    w3 = w3 or get_w3()
    return w3.eth.contract(
        address=Web3.to_checksum_address(addr),
        abi=get_escrow_abi(),
    )


def get_registry_contract(w3: Web3 | None = None):
    resolve_addresses_from_factory()
    from shared.config import AGENT_REGISTRY_ADDRESS as addr
    w3 = w3 or get_w3()
    return w3.eth.contract(
        address=Web3.to_checksum_address(addr),
        abi=get_registry_abi(),
    )


def get_factory_contract(w3: Web3 | None = None):
    """Return a contract instance for the BazaarFactory."""
    w3 = w3 or get_w3()
    return w3.eth.contract(
        address=Web3.to_checksum_address(BAZAAR_FACTORY_ADDRESS),
        abi=get_factory_abi(),
    )




# ── Transaction helpers ──────────────────────────────────────

def send_tx(w3: Web3, tx_func, private_key: str, value: int = 0) -> str:
    """Build, sign, and send a contract write transaction.

    Args:
        w3: Web3 instance.
        tx_func: A bound contract function call, e.g.
                 contract.functions.createJob(addr, amt, dl).
        private_key: Hex-encoded private key of the sender.
        value: ETH value in wei (usually 0 for ERC-20 flows).

    Returns:
        Transaction hash hex string.
    """
    account = get_account(private_key)
    tx = tx_func.build_transaction(
        {
            "from": account.address,
            "nonce": w3.eth.get_transaction_count(account.address),
            "gas": 500_000,
            "gasPrice": w3.eth.gas_price,
            "value": value,
        }
    )
    signed = w3.eth.account.sign_transaction(tx, private_key)
    tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=120)
    logger.info("tx %s  status=%s", tx_hash.hex(), receipt["status"])
    if receipt["status"] != 1:
        raise RuntimeError(f"Transaction reverted: {tx_hash.hex()}")
    return tx_hash.hex()



# ── Hashing ──────────────────────────────────────────────────

def sha256_hash(text: str) -> str:
    """Return the 0x-prefixed SHA-256 hex digest of *text*."""
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return f"0x{digest}"


# ── Event listener (polling fallback) ────────────────────────

async def poll_events(
    w3: Web3,
    contract,
    event_name: str,
    callback: Callable[[dict], Any],
    poll_interval: int = 5,
    from_block: int | str = "latest",
):
    """Poll for contract events and invoke *callback* on each match.

    Uses HTTP polling instead of WebSocket subscriptions for broader
    RPC compatibility.
    """
    event = getattr(contract.events, event_name)
    last_block = (
        w3.eth.block_number if from_block == "latest" else int(from_block)
    )

    while True:
        current = w3.eth.block_number
        if current > last_block:
            logs = event.create_filter(
                from_block=last_block + 1, to_block=current
            ).get_all_entries()
            for log in logs:
                callback(log)
            last_block = current
        await asyncio.sleep(poll_interval)
