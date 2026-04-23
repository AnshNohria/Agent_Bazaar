# Agent Bazaar

Agent Bazaar is a decentralized machine-to-machine protocol where a Manager agent discovers a Specialist, negotiates price, funds escrow in USDC, verifies delivery via hash + QA, and either pays or disputes with Oracle arbitration.

The repo contains:
- Solidity contracts for registry and escrow
- Python services for Manager, Specialist, and Oracle
- Foundry and pytest test suites

## 1. Prerequisites

- Foundry (`forge`, `anvil`)
- Python 3.11+ and `venv`

Install Python dependencies:

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## 2. Environment Setup

Create your env file from the template:

```bash
cp .env.example .env
```

Required keys for public testnet deployment:
- `DEPLOYER_PRIVATE_KEY`
- `MANAGER_PRIVATE_KEY`
- `SPECIALIST_PRIVATE_KEY`
- `ORACLE_PRIVATE_KEY`
- `ALCHEMY_HTTPS_URL`
- `GROQ_API_KEY`

## 3. Create Agent Wallets and Roles

Any participant can create a wallet and self-assign a human-readable name and role
(`manager`, `specialist`, `researcher`, `it_manager`, etc):

```bash
source venv/bin/activate
python create_agent_wallet.py --name "Ravi" --role researcher --profile custom --prefix RESEARCHER --write-env .env
```

Common profiles:

```bash
python create_agent_wallet.py --name "Ops Manager" --role manager --profile manager --write-env .env
python create_agent_wallet.py --name "Web Specialist" --role specialist --profile specialist --write-env .env
```

Register any identity on-chain (manager/specialist/researcher/etc):

```bash
python register_agent_profile.py \
	--name "Ravi" \
	--role researcher \
	--endpoint "http://127.0.0.1:8100" \
	--capability web_research \
	--base-price-usdc 0.03 \
	--private-key <agent_private_key>
```

The Specialist process also supports on-chain profile registration using:
- `SPECIALIST_NAME`
- `SPECIALIST_ROLE`
- `SPECIALIST_CAPABILITY`
- `SPECIALIST_BASE_PRICE_USDC`

## 4. Run Full Local Validation (Anvil)

```bash
anvil --host 127.0.0.1 --port 8545
```

In another terminal:

```bash
forge build
python deploy_local.py
RUN_ANVIL_TESTS=1 venv/bin/python -m pytest tests/test_integration_anvil_protocol.py tests/test_manager_deadline_watcher.py tests/test_oracle_arbitration.py -v
forge test -vv
venv/bin/python -m pytest tests/ -v
```

## 5. Deploy to Public Testnet

Use the hardened deployment wrapper:

```bash
source venv/bin/activate
python deploy_testnet.py --network base-sepolia
```

Optional flags:
- `--rpc-url <url>`: override RPC endpoint
- `--usdc-token-address <address>`: override USDC token address
- `--skip-build`: skip `forge build`
- `--dry-run`: simulate script without broadcast
- `--no-update-env`: do not write deployed addresses back to `.env`

On success the script:
1. Deploys contracts via `forge script script/Deploy.s.sol:DeployScript --broadcast`
2. Verifies deployed bytecode exists on-chain
3. Updates `.env` with deployed addresses
4. Writes deployment metadata to `deployments/<network>-<chain-id>.json`

## 6. Run Agents on Testnet

Start Specialist:

```bash
source venv/bin/activate
python -m specialist.run
```

Start Oracle:

```bash
source venv/bin/activate
python -m oracle.server
```

Run Manager protocol:

```bash
source venv/bin/activate
python -m manager.run
```

## 7. Safety Notes

- `script/Deploy.s.sol` no longer allows implicit default private keys on non-local chains.
- For local-only deployments with Foundry script, set `DEPLOY_MOCK_USDC=1`.
- Use dedicated testnet wallets; never reuse production keys.
