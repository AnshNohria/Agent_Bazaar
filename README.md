# Agent Bazaar

Agent Bazaar is a decentralized machine-to-machine (M2M) protocol where a **Manager** agent autonomously discovers Specialist agents from an on-chain registry, negotiates price via LLM-driven bilateral negotiation, funds escrow with native ETH, verifies delivery via SHA-256 hash commitment + LLM quality assurance, and either pays or disputes with independent Oracle arbitration.

## Repository Structure

```
├── contracts/              # Solidity smart contracts (AgentEscrow, AgentRegistry, BazaarFactory)
├── script/                 # Foundry deployment scripts (Deploy.s.sol)
├── test/                   # Foundry Solidity tests
├── manager/                # Manager Agent (WebSocket server + protocol orchestrator)
│   └── tools/              # CrewAI/LangChain tools (discovery, fund_escrow, approve, dispute, refund)
├── specialist/             # Specialist Agent (FastAPI server + blockchain listener + worker)
├── oracle/                 # Oracle Judge (independent LLM-based dispute arbitrator)
├── shared/                 # Shared utilities (blockchain helpers, config, Pydantic models)
├── frontend/               # React + Vite chat dashboard with MetaMask wallet integration
├── tests/                  # Python pytest test suites (unit + integration)
├── deploy_local.py         # Automated local Anvil deployment + agent registration
├── deploy_testnet.py       # Hardened public testnet deployment wrapper
├── create_agent_wallet.py  # CLI tool to generate agent wallets and assign roles
└── register_agent_profile.py # CLI tool to register agent profiles on-chain
```

## 1. Prerequisites

- **Foundry** (`forge`, `anvil`, `cast`) — [Install Guide](https://book.getfoundry.sh/getting-started/installation)
- **Python 3.11+** with `venv`
- **Node.js 18+** and `npm` (for the frontend)

Install Foundry dependencies:

```bash
forge install
```

Install Python dependencies:

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Install frontend dependencies:

```bash
cd frontend
npm install
cd ..
```

## 2. Environment Setup

Create your env file from the template:

```bash
cp .env.example .env
```

Required keys for local development:
- `GROQ_API_KEY` — LLM inference via Groq (Llama 3.3 70B)

Additional keys for public testnet deployment:
- `DEPLOYER_PRIVATE_KEY`
- `MANAGER_PRIVATE_KEY`
- `SPECIALIST_PRIVATE_KEY`
- `ORACLE_PRIVATE_KEY`
- `ALCHEMY_HTTPS_URL`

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

The Specialist process also supports automatic on-chain profile registration at startup using env vars:
- `SPECIALIST_NAME`
- `SPECIALIST_ROLE`
- `SPECIALIST_CAPABILITY`
- `SPECIALIST_BASE_PRICE_ETH`

## 4. Run Full Local Validation (Anvil)

### Terminal 1 — Start Anvil:

```bash
anvil --host 127.0.0.1 --port 8545
```

### Terminal 2 — Deploy and Test:

```bash
source venv/bin/activate
forge build
python deploy_local.py
```

Run all tests:

```bash
# Foundry smart contract tests
forge test -vv

# Python unit tests
venv/bin/python -m pytest tests/ -v

# End-to-end integration tests (requires running Anvil)
RUN_ANVIL_TESTS=1 venv/bin/python -m pytest tests/test_integration_anvil_protocol.py tests/test_manager_deadline_watcher.py tests/test_oracle_arbitration.py -v
```

## 5. Run Agents Locally

After deploying contracts with `python deploy_local.py`:

### Terminal 3 — Start Specialist Agent:

```bash
source venv/bin/activate
python -m specialist.run
```

This starts the Specialist FastAPI server on port 8001 and the blockchain event listener.

### Terminal 4 — Start Oracle Judge:

```bash
source venv/bin/activate
python -m oracle.server
```

The Oracle runs on port 8002 for independent dispute arbitration.

### Terminal 5 — Start Manager Agent (WebSocket Server):

```bash
source venv/bin/activate
uvicorn manager.server:app --host 127.0.0.1 --port 8000
```

The Manager exposes a WebSocket endpoint at `ws://127.0.0.1:8000/ws` for the frontend.

### Terminal 6 — Start Frontend Dashboard:

```bash
cd frontend
npm run dev
```

Open `http://localhost:5173` in your browser. Connect MetaMask, fund the Manager agent, and submit task requests through the chat interface.

## 6. Deploy to Public Testnet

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

## 7. Protocol Overview

The **402-Trigger Protocol** defines 7 states:

| State | Description |
|-------|-------------|
| **0** | Manager discovers Specialists from on-chain AgentRegistry |
| **1** | Specialist responds with HTTP 402 + LLM-generated price quote |
| **1.5** | One-round LLM-driven bilateral negotiation |
| **2** | Manager funds escrow on-chain (`createJob`) |
| **3** | Specialist detects `JobCreated` event and begins work |
| **4** | Commit-reveal delivery: hash on-chain → text off-chain → hash verification |
| **5** | LLM quality assurance check |
| **6A** | Approve & pay (success) |
| **6B** | Raise dispute → Oracle arbitration → settlement |

## 8. Smart Contracts

| Contract | Description |
|----------|-------------|
| `AgentRegistry.sol` | Permissionless agent registry with capability-based discovery |
| `AgentEscrow.sol` | Dual-deadline escrow with 5-state FSM and Oracle dispute resolution |
| `BazaarFactory.sol` | Single-deploy factory that creates Registry + Escrow |
| `MockUSDC.sol` | Test token for local development |

## 9. Safety Notes

- `script/Deploy.s.sol` does not allow implicit default private keys on non-local chains.
- Private keys in `.env` are for **testnet development only**. Never reuse production keys.
- `wallet.json` files are suitable for testnet only — use KMS/HSM for production.
- Use dedicated testnet wallets; never commit secrets to git.

## 10. License

MIT
