"""Create a new agent wallet and identity metadata for the marketplace.

Examples:
    python create_agent_wallet.py --name "Alice" --role manager --profile manager
    python create_agent_wallet.py --name "ResearchBot" --role researcher --profile custom --prefix RESEARCHER --write-env .env
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from eth_account import Account

PROFILE_PREFIX = {
    "manager": "MANAGER",
    "specialist": "SPECIALIST",
    "oracle": "ORACLE",
}


def resolve_env_prefix(profile: str, custom_prefix: str) -> str:
    """Resolve env-var prefix based on profile or explicit custom prefix."""
    if profile != "custom":
        return PROFILE_PREFIX[profile]

    prefix = custom_prefix.strip().upper()
    if not re.fullmatch(r"[A-Z][A-Z0-9_]*", prefix):
        raise ValueError("Custom prefix must match [A-Z][A-Z0-9_]*")
    return prefix


def build_env_snippet(prefix: str, private_key: str, address: str, name: str, role: str) -> str:
    """Build env lines that can be copied to .env."""
    lines = [
        f"{prefix}_PRIVATE_KEY={private_key}",
        f"{prefix}_ADDRESS={address}",
        f"{prefix}_NAME={name}",
        f"{prefix}_ROLE={role}",
    ]
    return "\n".join(lines) + "\n"


def _append_to_env(path: Path, snippet: str) -> None:
    existing = path.read_text() if path.exists() else ""
    if existing and not existing.endswith("\n"):
        existing += "\n"
    path.write_text(existing + snippet)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Create a wallet + identity for an agent")
    parser.add_argument("--name", required=True, help="Display name for this agent")
    parser.add_argument("--role", default="specialist", help="Role label (manager/specialist/researcher/etc)")
    parser.add_argument(
        "--profile",
        choices=["manager", "specialist", "oracle", "custom"],
        default="custom",
        help="Standard env mapping profile",
    )
    parser.add_argument(
        "--prefix",
        default="AGENT",
        help="Env prefix for --profile custom (e.g. RESEARCHER)",
    )
    parser.add_argument(
        "--write-env",
        default="",
        help="Optional path to append generated env snippet",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print output as JSON",
    )
    return parser


def main() -> int:
    args = _build_parser().parse_args()

    prefix = resolve_env_prefix(args.profile, args.prefix)
    account = Account.create()
    private_key = account.key.hex()
    address = account.address

    payload = {
        "address": address,
        "private_key": private_key,
        "name": args.name,
        "role": args.role,
        "env_prefix": prefix,
    }

    snippet = build_env_snippet(
        prefix=prefix,
        private_key=private_key,
        address=address,
        name=args.name,
        role=args.role,
    )

    if args.write_env:
        _append_to_env(Path(args.write_env), snippet)

    if args.json:
        print(json.dumps({**payload, "env_snippet": snippet}, indent=2))
    else:
        print("Wallet created.")
        print(f"Address: {address}")
        print(f"Name: {args.name}")
        print(f"Role: {args.role}")
        print("Private key (store securely):")
        print(private_key)
        print("\nAdd this to .env:")
        print(snippet.rstrip())
        print("\nNext: fund this wallet with testnet ETH/USDC before transacting.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
