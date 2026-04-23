"""Specialist entry-point.

Starts two concurrent processes:
  1. FastAPI server (handles incoming task requests & negotiation)
  2. Blockchain listener (watches for JobCreated, executes, delivers)

Optionally registers on the AgentRegistry at startup.
"""

from __future__ import annotations

import asyncio
import logging
import sys
import threading

import uvicorn

from shared.blockchain import get_registry_contract, get_w3, send_tx
from shared.config import (
    AGENT_REGISTRY_ADDRESS,
    SPECIALIST_BASE_PRICE_USDC,
    SPECIALIST_CAPABILITY,
    SPECIALIST_HOST,
    SPECIALIST_NAME,
    SPECIALIST_PORT,
    SPECIALIST_PRIVATE_KEY,
    SPECIALIST_ROLE,
    usdc_to_wei,
)
from specialist.listener import listen_and_execute
from specialist.server import app

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")
logger = logging.getLogger("specialist")

def _specialist_address() -> str:
    from eth_account import Account
    return Account.from_key(SPECIALIST_PRIVATE_KEY).address


def register_on_chain():
    """Register this Specialist on the AgentRegistry."""
    if not AGENT_REGISTRY_ADDRESS:
        logger.warning("AGENT_REGISTRY_ADDRESS not set — skipping registration.")
        return

    w3 = get_w3()
    registry = get_registry_contract(w3)
    endpoint = f"http://{SPECIALIST_HOST}:{SPECIALIST_PORT}"
    capability = SPECIALIST_CAPABILITY
    base_price = usdc_to_wei(SPECIALIST_BASE_PRICE_USDC)

    try:
        tx = send_tx(
            w3,
            registry.functions.registerAgentWithProfile(
                endpoint,
                capability,
                base_price,
                SPECIALIST_NAME,
                SPECIALIST_ROLE,
            ),
            SPECIALIST_PRIVATE_KEY,
        )
        logger.info(
            "Registered on AgentRegistry as '%s' (%s): tx=%s",
            SPECIALIST_NAME,
            SPECIALIST_ROLE,
            tx,
        )
    except Exception as e:
        logger.warning(
            "Profile registration failed (%s) - retrying legacy registerAgent", e
        )
        try:
            tx = send_tx(
                w3,
                registry.functions.registerAgent(endpoint, capability, base_price),
                SPECIALIST_PRIVATE_KEY,
            )
            logger.info("Registered on AgentRegistry (legacy ABI): tx=%s", tx)
        except Exception as legacy_error:
            logger.warning("Registration failed (may already be registered): %s", legacy_error)


def start_server():
    """Run the FastAPI server in a thread."""
    uvicorn.run(app, host=SPECIALIST_HOST, port=SPECIALIST_PORT, log_level="info")


async def main():
    register_on_chain()

    server_thread = threading.Thread(target=start_server, daemon=True)
    server_thread.start()
    logger.info("FastAPI server started on %s:%s", SPECIALIST_HOST, SPECIALIST_PORT)

    await listen_and_execute()


if __name__ == "__main__":
    asyncio.run(main())
