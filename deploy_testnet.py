"""Deploy contracts to a public test network and update local deployment config.

Usage:
    python deploy_testnet.py --network base-sepolia

This script:
1) validates required environment variables
2) runs `forge build`
3) runs `forge script script/Deploy.s.sol:DeployScript --broadcast`
4) verifies deployed contract bytecode exists on-chain
5) updates `.env` with fresh deployed addresses
6) writes deployment metadata to deployments/<network>-<chain-id>.json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from eth_account import Account
from web3 import Web3

ROOT_DIR = Path(__file__).resolve().parent
ENV_PATH = ROOT_DIR / ".env"
DEPLOYMENTS_DIR = ROOT_DIR / "deployments"
BASE_SEPOLIA_CHAIN_ID = 84532
BASE_SEPOLIA_USDC = "0x036CbD53842c5426634e7929541eC2318f3dCF7e"
ADDRESS_REGEX = r"0x[a-fA-F0-9]{40}"


@dataclass(frozen=True)
class DeploymentAddresses:
    registry: str
    escrow: str
    usdc: str


def parse_deployed_addresses(output: str) -> DeploymentAddresses:
    """Extract addresses printed by `script/Deploy.s.sol` from forge output."""
    registry_match = re.search(r"AgentRegistry\s+deployed to:\s*({})".format(ADDRESS_REGEX), output)
    escrow_match = re.search(r"AgentEscrow\s+deployed to:\s*({})".format(ADDRESS_REGEX), output)
    usdc_match = re.search(r"USDC used by escrow:\s*({})".format(ADDRESS_REGEX), output)

    if not (registry_match and escrow_match and usdc_match):
        raise ValueError(
            "Could not parse deployed addresses from forge output. "
            "Ensure Deploy.s.sol logs deployment addresses."
        )

    return DeploymentAddresses(
        registry=Web3.to_checksum_address(registry_match.group(1)),
        escrow=Web3.to_checksum_address(escrow_match.group(1)),
        usdc=Web3.to_checksum_address(usdc_match.group(1)),
    )


def upsert_env_values(existing_text: str, updates: dict[str, str]) -> str:
    """Update or append key=value lines while preserving comments and ordering."""
    lines = existing_text.splitlines()
    replaced_keys: set[str] = set()
    out_lines: list[str] = []

    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in line:
            out_lines.append(line)
            continue

        key, _value = line.split("=", 1)
        key = key.strip()

        if key in updates:
            out_lines.append(f"{key}={updates[key]}")
            replaced_keys.add(key)
        else:
            out_lines.append(line)

    for key, value in updates.items():
        if key not in replaced_keys:
            out_lines.append(f"{key}={value}")

    return "\n".join(out_lines).rstrip() + "\n"


def _run_command(command: list[str], env: dict[str, str]) -> str:
    print("Running:", " ".join(command))
    proc = subprocess.run(
        command,
        cwd=ROOT_DIR,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    if proc.stdout:
        print(proc.stdout)
    if proc.stderr:
        print(proc.stderr, file=sys.stderr)

    if proc.returncode != 0:
        raise RuntimeError(f"Command failed ({proc.returncode}): {' '.join(command)}")

    return f"{proc.stdout}\n{proc.stderr}"


def _require_env_var(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise ValueError(f"Missing required environment variable: {name}")
    return value


def _resolve_usdc_address(user_usdc: str | None, chain_id: int) -> str:
    if user_usdc:
        if not Web3.is_address(user_usdc):
            raise ValueError("--usdc-token-address is not a valid EVM address")
        return Web3.to_checksum_address(user_usdc)

    env_usdc = os.getenv("USDC_TOKEN_ADDRESS", "").strip()
    if env_usdc:
        if not Web3.is_address(env_usdc):
            raise ValueError("USDC_TOKEN_ADDRESS in environment is not a valid EVM address")
        return Web3.to_checksum_address(env_usdc)

    if chain_id == BASE_SEPOLIA_CHAIN_ID:
        return Web3.to_checksum_address(BASE_SEPOLIA_USDC)

    raise ValueError(
        "USDC token address is required for this network. "
        "Set USDC_TOKEN_ADDRESS or pass --usdc-token-address."
    )


def _verify_deployed_code(w3: Web3, address: str, name: str) -> None:
    code = w3.eth.get_code(Web3.to_checksum_address(address))
    if code in (b"", b"0x"):
        raise RuntimeError(f"No bytecode found at deployed {name} address: {address}")


def _update_env_file(updates: dict[str, str]) -> None:
    current = ENV_PATH.read_text() if ENV_PATH.exists() else ""
    updated = upsert_env_values(current, updates)
    ENV_PATH.write_text(updated)


def _write_deployment_manifest(
    network: str,
    chain_id: int,
    deployer_address: str,
    rpc_url: str,
    addresses: DeploymentAddresses,
) -> Path:
    DEPLOYMENTS_DIR.mkdir(parents=True, exist_ok=True)
    path = DEPLOYMENTS_DIR / f"{network}-{chain_id}.json"

    payload = {
        "network": network,
        "chainId": chain_id,
        "deployer": deployer_address,
        "rpcUrl": rpc_url,
        "agentRegistry": addresses.registry,
        "agentEscrow": addresses.escrow,
        "usdcToken": addresses.usdc,
        "deployedAtUtc": datetime.now(timezone.utc).isoformat(),
    }

    path.write_text(json.dumps(payload, indent=2) + "\n")
    return path


def _build_cli() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Deploy Agent Bazaar contracts to a test network")
    parser.add_argument("--network", default="base-sepolia", help="Network label used in manifest filename")
    parser.add_argument(
        "--rpc-url",
        default=os.getenv("ALCHEMY_HTTPS_URL", "").strip(),
        help="HTTPS RPC URL for target network (defaults to ALCHEMY_HTTPS_URL)",
    )
    parser.add_argument(
        "--usdc-token-address",
        default=None,
        help="USDC token address for escrow settlement",
    )
    parser.add_argument(
        "--skip-build",
        action="store_true",
        help="Skip forge build step",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run forge script simulation without broadcasting",
    )
    parser.add_argument(
        "--no-update-env",
        action="store_true",
        help="Do not write AGENT_REGISTRY_ADDRESS/AGENT_ESCROW_ADDRESS back to .env",
    )
    return parser


def main() -> int:
    args = _build_cli().parse_args()

    if not args.rpc_url:
        raise ValueError("RPC URL is required. Set --rpc-url or ALCHEMY_HTTPS_URL.")

    deployer_key = _require_env_var("DEPLOYER_PRIVATE_KEY")

    w3 = Web3(Web3.HTTPProvider(args.rpc_url))
    if not w3.is_connected():
        raise RuntimeError(f"Failed to connect to RPC URL: {args.rpc_url}")

    chain_id = w3.eth.chain_id
    if chain_id in (31337, 1337):
        raise RuntimeError(
            "Connected RPC appears to be local Anvil. Use deploy_local.py for local deployment "
            "or point --rpc-url to a public testnet."
        )

    usdc_token = _resolve_usdc_address(args.usdc_token_address, chain_id)
    deployer_address = Account.from_key(deployer_key).address

    cmd_env = os.environ.copy()
    cmd_env["DEPLOYER_PRIVATE_KEY"] = deployer_key
    cmd_env["USDC_TOKEN_ADDRESS"] = usdc_token

    if not args.skip_build:
        _run_command(["forge", "build"], cmd_env)

    forge_cmd = [
        "forge",
        "script",
        "script/Deploy.s.sol:DeployScript",
        "--rpc-url",
        args.rpc_url,
    ]

    if not args.dry_run:
        forge_cmd.append("--broadcast")

    deployment_output = _run_command(forge_cmd, cmd_env)
    addresses = parse_deployed_addresses(deployment_output)

    if not args.dry_run:
        _verify_deployed_code(w3, addresses.registry, "AgentRegistry")
        _verify_deployed_code(w3, addresses.escrow, "AgentEscrow")

    if not args.no_update_env:
        _update_env_file(
            {
                "ALCHEMY_HTTPS_URL": args.rpc_url,
                "AGENT_REGISTRY_ADDRESS": addresses.registry,
                "AGENT_ESCROW_ADDRESS": addresses.escrow,
                "USDC_TOKEN_ADDRESS": addresses.usdc,
            }
        )
        print(f"Updated env file: {ENV_PATH}")

    manifest_path = _write_deployment_manifest(
        network=args.network,
        chain_id=chain_id,
        deployer_address=deployer_address,
        rpc_url=args.rpc_url,
        addresses=addresses,
    )

    print("Deployment completed successfully.")
    print(f"Network chain ID: {chain_id}")
    print(f"Deployer: {deployer_address}")
    print(f"AgentRegistry: {addresses.registry}")
    print(f"AgentEscrow: {addresses.escrow}")
    print(f"USDC token: {addresses.usdc}")
    print(f"Manifest: {manifest_path}")

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Deployment failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
