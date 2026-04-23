"""Register any agent profile on AgentRegistry using a wallet private key.

Examples:
    python register_agent_profile.py \
      --name "Ravi" \
      --role manager \
      --endpoint "http://127.0.0.1:8000" \
      --capability coordination \
      --base-price-usdc 0.02
"""

from __future__ import annotations

import argparse
import os
import sys

from eth_account import Account
from web3 import Web3

from shared.blockchain import send_tx
from shared.config import AGENT_REGISTRY_ADDRESS, ALCHEMY_HTTPS_URL, get_registry_abi, usdc_to_wei


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Register an agent profile on AgentRegistry")
    parser.add_argument("--name", required=True, help="Display name")
    parser.add_argument("--role", required=True, help="Role label (manager/specialist/researcher/etc)")
    parser.add_argument("--endpoint", default="", help="Agent endpoint URL")
    parser.add_argument("--capability", default="general", help="Capability label advertised in registry")
    parser.add_argument("--base-price-usdc", type=float, default=0.0, help="Base price in USDC")
    parser.add_argument(
        "--private-key",
        default=os.getenv("AGENT_PRIVATE_KEY", ""),
        help="Agent private key (defaults to AGENT_PRIVATE_KEY env)",
    )
    parser.add_argument(
        "--rpc-url",
        default=ALCHEMY_HTTPS_URL,
        help="RPC URL (defaults to ALCHEMY_HTTPS_URL)",
    )
    parser.add_argument(
        "--registry-address",
        default=AGENT_REGISTRY_ADDRESS,
        help="AgentRegistry contract address",
    )
    parser.add_argument(
        "--update-if-registered",
        action="store_true",
        help="If already registered, update identity instead of failing",
    )
    return parser


def _register_profile(args: argparse.Namespace) -> str:
    if not args.private_key:
        raise ValueError("Missing private key. Pass --private-key or set AGENT_PRIVATE_KEY")
    if not args.rpc_url:
        raise ValueError("Missing RPC URL. Pass --rpc-url or set ALCHEMY_HTTPS_URL")
    if not args.registry_address:
        raise ValueError("Missing registry address. Pass --registry-address or set AGENT_REGISTRY_ADDRESS")
    if args.base_price_usdc < 0:
        raise ValueError("--base-price-usdc must be >= 0")

    w3 = Web3(Web3.HTTPProvider(args.rpc_url))
    if not w3.is_connected():
        raise RuntimeError(f"Could not connect to RPC: {args.rpc_url}")

    registry = w3.eth.contract(
        address=Web3.to_checksum_address(args.registry_address),
        abi=get_registry_abi(),
    )
    account = Account.from_key(args.private_key)

    try:
        tx_hash = send_tx(
            w3,
            registry.functions.registerAgentWithProfile(
                args.endpoint,
                args.capability,
                usdc_to_wei(args.base_price_usdc),
                args.name,
                args.role,
            ),
            args.private_key,
        )
        return (
            f"Registered {account.address} as '{args.name}' ({args.role}), "
            f"capability='{args.capability}', tx={tx_hash}"
        )
    except Exception as exc:
        if args.update_if_registered and "Already registered" in str(exc):
            tx_hash = send_tx(
                w3,
                registry.functions.updateAgentIdentity(args.name, args.role),
                args.private_key,
            )
            return (
                f"Updated identity for {account.address} to '{args.name}' ({args.role}), "
                f"tx={tx_hash}"
            )
        raise


def main() -> int:
    args = _build_parser().parse_args()
    result = _register_profile(args)
    print(result)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Registration failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
