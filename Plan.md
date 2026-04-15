Brief Description of the Project
Overview: Agent-Bazaar explores a decentralized, machine-to-machine (M2M) economy. Currently, AI workflows are bottlenecked because agents rely on humans to manage API subscriptions, legal agreements, and payments. This project proposes a framework where AI agents can autonomously discover, hire, and financially compensate each other for specialized micro-tasks—such as a primary agent paying a subordinate agent to produce a research report or summarize domain-specific search results—without any human intervention.
Expected Solution: We will build a functional prototype featuring a Manager Agent and a Specialist Agent. Utilizing a high-throughput blockchain testnet (Base Sepolia) to handle low-cost micro-transactions, the Manager will autonomously discover available Specialists from an on-chain registry, then negotiate a service fee via a one-round counter-offer protocol. The Manager will then secure testnet USDC in a custom smart contract escrow, automatically releasing the payment only after the Specialist delivers the requested data and passes an automated verification check. This delivers a working proof-of-concept for trustless, agent-driven resource allocation.
---
Phase 1: The Core System Architecture
The system is divided into two distinct environments that interact asynchronously.
1. The Off-Chain Environment (The "Brains" & Communication)
The Network: A simple peer-to-peer or local HTTP/WebSocket network where agents exchange plain-text messages and JSON payloads. This costs zero gas and allows for high-speed negotiation.
Manager Agent: A Python process (using CrewAI). It holds the master objective, a testnet wallet (via CDP AgentKit), and a budget. It queries the on-chain AgentRegistry to discover available Specialists before initiating any task.
Specialist Agent (Worker): A separate Python process. It has access to proprietary tools (e.g., a web search tool, a RAG pipeline) and its own testnet wallet. It registers itself on the AgentRegistry at startup and exposes a FastAPI HTTP server to listen for incoming task requests.
2. The On-Chain Environment (The "Trust Layer")
The Network: Base Sepolia Testnet.
The AgentRegistry Contract: A lightweight Solidity contract where Specialist Agents register their HTTP endpoint, capabilities, and base price. The Manager queries this registry to discover who to hire — making the system genuinely decentralized and removing any hardcoded Specialist addresses.
The Escrow Smart Contract (`AgentEscrow.sol`): A Solidity contract deployed on Base Sepolia. It acts as the immutable state machine and holds the testnet USDC. All payments are settled exclusively in testnet USDC to keep the escrow logic simple and avoid dual-token complexity.
---
Phase 2: The 402-Trigger Protocol (Step-by-Step State Machine)
Here is the exact sequence of events, designed to prevent deadlocks and fraud.
State 0: Discovery & The Request. The Manager queries the `AgentRegistry` contract to find a Specialist that advertises the required capability (e.g., `"web_research"`). It then sends an HTTP POST request to that Specialist's registered FastAPI endpoint, detailing the task (e.g., `{"task": "web_research", "topic": "quantum_entanglement", "max_budget": 0.05}`). To protect the Specialist from being spammed by anonymous requesters, the Manager must include its own on-chain wallet address in the request header. The Specialist does a lightweight check via Web3.py to confirm the address has sufficient funds before investing any compute.
State 1: The 402 Rejection. The Specialist evaluates the task. If it can fulfil it, it responds with HTTP Status `402 Payment Required`. The payload includes its quoted price: `{"price": 0.04, "wallet_address": "0xABC...", "task_id": "9876"}`.
State 1.5: One-Round Negotiation. The Manager's LLM evaluates the quoted price against its budget.
If the price is within budget: The Manager proceeds directly to State 2.
If the price exceeds the budget: The Manager sends a single counter-offer: `{"counter_offer": 0.03, "task_id": "9876"}`. The Specialist then either accepts (proceeds to State 2) or rejects with a final `{"status": "rejected"}`, terminating this negotiation cleanly. There is no further back-and-forth — one counter-offer round only, to keep the protocol simple and prevent infinite loops.
State 2: Escrow Funding. The Manager accepts the agreed price. Using CDP AgentKit (via a custom `FundEscrowTool`), it calls the `createJob` function on the Escrow Smart Contract, locking the agreed USDC amount. The transaction records the Specialist's address, the `task_id`, and a `hashDeadline` (e.g., 2 hours from now).
State 3: Event Listening. The Specialist monitors the blockchain via Web3.py (using a WebSocket subscription to the Alchemy RPC endpoint). Once it detects the `JobCreated` event for `task_id: 9876`, it begins the actual work.
State 4: The Delivery (Commit & Reveal). This is the critical two-step security mechanism to protect both parties.
Step A — Commit (on-chain): The Specialist computes `SHA-256(result_text)` using Python's built-in `hashlib` and submits this hash to the Smart Contract via `submitWorkHash(jobId, hash)`. This on-chain action starts a `deliveryDeadline` timer (e.g., 1 hour), creating accountability for the Specialist to follow through with the actual delivery.
Step B — Reveal (off-chain): The Specialist sends the actual text payload to the Manager via HTTP POST (using `httpx`).
Step C — Hash Verification (Manager-side): Upon receiving the payload, the Manager immediately computes `SHA-256(received_text)` using `hashlib` and compares it against the `commitHash` stored on-chain (read via Web3.py). If the hashes do not match, the Manager rejects the delivery immediately and calls `raiseDispute()` — the Specialist cannot claim they delivered what they committed to if the hashes differ. Only if the hashes match does the Manager proceed to State 5.
State 5: LLM Verification (Internal First-Pass Judge). With the hash confirmed, the Manager passes the received text to its internal LLM (the "QualityAssuranceAgent" role in CrewAI, backed by `gpt-4o-mini`). This judge evaluates whether the content actually fulfils the original task criteria. This is the first and primary line of quality verification. The Oracle Judge (described in Phase 3) is only invoked if this internal judge rejects the work and a formal dispute is raised — it is not used for routine verification.
State 6: Resolution.
Path A (Success): The internal judge approves the data. The Manager calls `approveAndPay(jobId)` on the contract via a custom `ApprovePaymentTool`. The agreed USDC moves to the Specialist's wallet.
Path B (Dispute): The internal judge rejects the data. The Manager calls `raiseDispute(jobId)` on the contract via a custom `RaiseDisputeTool`. The escrow is paused and control is handed to the Oracle Judge. (See Phase 3, Plot Hole 3 for full resolution flow.)
---
Phase 3: Plugging the Plot Holes (Adversarial Resilience)
When building autonomous financial systems, you must assume agents will fail, hallucinate, or act maliciously.
Plot Hole 1: The "Ghosting" Worker (Pre-Hash)
Scenario: Manager deposits funds into escrow, but the Specialist crashes before ever submitting a `commitHash`. The funds are stuck forever.
Solution: The `createJob` call sets a `hashDeadline` on-chain (e.g., 2 hours). If no `commitHash` is submitted before this deadline, the Manager can call `refundManager(jobId)` to reclaim the full amount. The Specialist cannot block this refund.
Plot Hole 2: The "Ghosting" Worker (Post-Hash)
Scenario: The Specialist submits the `commitHash` on-chain (which stops Plot Hole 1's refund clock), but then crashes and never actually delivers the text payload off-chain. The Manager is left waiting indefinitely.
Solution: Submitting the `commitHash` starts a second, independent `deliveryDeadline` timer (e.g., 1 hour). If the Manager does not receive and acknowledge the off-chain delivery before this deadline, a second `refundManager(jobId)` path becomes callable. The Specialist cannot use the hash submission as a way to hold funds hostage.
Plot Hole 3: The "Thief" Manager
Scenario: Specialist delivers a perfect text report. The Manager reads the data, claims it was terrible, and calls `raiseDispute()` to get its money back — effectively getting the work for free.
Solution (The Oracle Judge): This is precisely why the Specialist logs the `commitHash` on-chain before delivering. Once the hash is committed, the Manager cannot unilaterally cancel. When `raiseDispute()` is called, the contract pauses the escrow and triggers the Oracle Judge flow:
The Trigger: The smart contract emits a `DisputeRaised` event and pauses the escrow funds.
The API Call: The contract calls a Chainlink Functions JavaScript DON script that sends an HTTP request to an independent LLM (e.g., Anthropic's Claude — deliberately different from the Manager's own LLM to prevent bias).
The Blind Prompt: The Oracle sends a strict, system-level prompt: "You are an impartial judge. The original request was X. The delivered text is Y. Does Y fulfill the requirements of X? Respond ONLY with a 1 (Pass) or a 0 (Fail)." Since our payloads are plain-text responses (research reports, search summaries), they are compact enough to be passed directly in this prompt.
The Settlement: The Oracle returns the verdict to the `fulfillDisputeJudgment(jobId, uint8 verdict)` callback on the contract. If `1`, `approveAndPay` executes automatically and the Specialist is paid. If `0`, `refundManager` executes automatically and the Manager is refunded. Neither party can interfere.
> ⚠️ **Chainlink Complexity Note:** Chainlink Functions requires a funded LINK subscription on Base Sepolia (obtainable from the Chainlink faucet) and the DON script must be written in JavaScript, not Python. This is the most involved piece of setup in the entire project. If time is constrained during the prototype phase, an acceptable fallback is a trusted centralized arbitrator — a separate Python/FastAPI server that both parties agree to at job creation time and whose address is stored in the contract. This sacrifices trustlessness but preserves the rest of the protocol intact.
Plot Hole 4: Hallucinated API Calls
Scenario: An LLM agent hallucinates the wrong smart contract address or tries to send a token it doesn't own, causing the Python script to crash.
Solution: Wrap every CDP AgentKit transaction call in strict `try/except` blocks with typed parameter validation (use Pydantic models to validate all inputs before they reach the tool). If an on-chain transaction fails, the agent's system prompt must instruct it to log the failure and cleanly terminate the specific negotiation, rather than entering an infinite retry loop.
---
Phase 4: Component Breakdown & Tech Stack
1. The Solidity Contracts
`AgentRegistry.sol` — A simple registry with two functions:
`registerAgent(string calldata endpoint, string calldata capability, uint256 basePrice)` — Called by a Specialist at startup to advertise itself.
`findAgents(string calldata capability)` — Called by the Manager to get a list of Specialists for a given capability.
`AgentEscrow.sol` — The core trust layer. Requires six functions:
`createJob(address worker, uint256 amount, uint256 hashDeadline)` — Locks USDC and starts the pre-hash timer.
`submitWorkHash(uint256 jobId, bytes32 dataHash)` — Records the commit hash and starts the post-hash delivery timer.
`approveAndPay(uint256 jobId)` — Releases USDC to the Specialist. Callable by the Manager (Path A) or by the Chainlink callback (dispute Path A).
`refundManager(uint256 jobId)` — Returns USDC to the Manager. Callable if either deadline has passed without fulfilment, or by the Chainlink callback (dispute Path B).
`raiseDispute(uint256 jobId)` — Pauses the escrow and triggers the Chainlink Functions call. Only callable by the Manager after a `commitHash` has been submitted.
`fulfillDisputeJudgment(uint256 jobId, uint8 verdict)` — The Chainlink oracle callback. Automatically routes to `approveAndPay` or `refundManager` based on the verdict.
Both contracts use OpenZeppelin base contracts (`Ownable`, `ReentrancyGuard`) and the OpenZeppelin `IERC20` interface to interact with the testnet USDC token safely.
2. The Agent Logic (Python)
Framework: CrewAI, which natively supports agent delegation. Define two roles: a `ManagerAgent` that handles discovery, negotiation, and funding, and a `QualityAssuranceAgent` role that strictly handles the hash verification and LLM judgment of the Specialist's delivered text.
LLM Provider: OpenAI `gpt-4o-mini` — fast and cheap enough for high-frequency prototype testing. API key loaded via `python-dotenv`.
Input Validation: Pydantic models to validate all data exchanged between agents and all inputs passed to LangChain tools before any on-chain call is made.
3. The Specialist HTTP Server
Framework: FastAPI — exposes the Specialist's endpoints (`POST /task`, `POST /counter-offer`) and handles incoming Manager requests asynchronously.
Server: Uvicorn as the ASGI server to run FastAPI.
4. The Financial Integration (CDP AgentKit)
Initialize the AgentKit wrapper inside your Python script. It will generate a local `wallet.json` file containing the private key for the testnet wallet.
> ⚠️ **Security Note:** `wallet.json` is suitable for testnet development only. In any production or mainnet context, private keys must be managed via a KMS (Key Management Service) or HSM — never stored in a plaintext local file.
Write the following custom LangChain Tools that the Manager's CrewAI agent can invoke:
`FundEscrowTool` — calls `createJob` on `AgentEscrow.sol`
`ApprovePaymentTool` — calls `approveAndPay`
`RaiseDisputeTool` — calls `raiseDispute`
`RefundTool` — calls `refundManager` when a deadline has expired
5. Blockchain Interaction (Web3.py)
Used directly (separate from CDP AgentKit) for all read operations and event listening: querying `AgentRegistry`, reading the `commitHash` from `AgentEscrow`, and subscribing to `JobCreated` / `FundsDeposited` events via WebSocket.
RPC Provider: Alchemy (Base Sepolia endpoint). Free tier is sufficient for prototype traffic. The WebSocket URL is used for event subscriptions; the HTTPS URL is used for standard read calls.
---
Phase 5: Full Tech Stack Reference
This section lists every tool, library, and language used in the project — intended as a single source of truth for environment setup.
Languages
Language	Version	Purpose
Python	3.11+	All agent logic, HTTP servers, blockchain event listeners
Solidity	^0.8.20	Smart contracts (`AgentEscrow.sol`, `AgentRegistry.sol`)
JavaScript	ES2020 (Node 18+)	Hardhat config/deployment scripts; Chainlink Functions DON script
Smart Contract Development
Tool	Purpose
Hardhat	Compile, test, and deploy Solidity contracts. Chosen over Foundry for its broader plugin ecosystem and straightforward Chainlink plugin support.
`@nomicfoundation/hardhat-toolbox`	Hardhat plugin bundle (ethers.js, chai, hardhat-network-helpers)
OpenZeppelin Contracts (`@openzeppelin/contracts`)	`Ownable`, `ReentrancyGuard`, `IERC20` — battle-tested security primitives. Do not rewrite these from scratch.
`@chainlink/contracts`	Chainlink Functions client base contract for `fulfillDisputeJudgment` callback
dotenv (Node)	Load `.env` variables (RPC URL, deployer private key) into Hardhat config
Python Packages (pip)
Package	Purpose
`crewai`	Multi-agent orchestration; Manager and QA Judge roles
`langchain`	Underlying tool/chain abstraction used by CrewAI and CDP AgentKit
`cdp-agentkit-core`	CDP wallet management and pre-built LangChain tool wrappers for Base
`web3` (Web3.py)	Direct RPC calls for reads and WebSocket event subscriptions
`fastapi`	HTTP server framework for the Specialist agent's endpoints
`uvicorn`	ASGI server to run FastAPI
`httpx`	Async HTTP client for Manager → Specialist off-chain communication
`openai`	OpenAI API client (`gpt-4o-mini` for agent LLM and QA judge)
`pydantic`	Input validation models for all inter-agent payloads and tool parameters
`python-dotenv`	Load API keys, RPC URLs, and contract addresses from `.env`
`pytest`	Python unit and integration testing
`pytest-asyncio`	Async test support for FastAPI endpoint tests
`hashlib`	Built-in (no install needed) — SHA-256 for commit-reveal hashing
External Services & APIs
Service	Purpose	Notes
Alchemy	Base Sepolia RPC provider (HTTPS + WebSocket)	Free tier sufficient; set `ALCHEMY_API_KEY` in `.env`
OpenAI API	Powers Manager LLM and internal QA Judge	Set `OPENAI_API_KEY` in `.env`
Anthropic API	Powers the Oracle Judge (called via Chainlink Functions DON script)	Set `ANTHROPIC_API_KEY` as a Chainlink Functions secret
Chainlink Functions (Base Sepolia)	Decentralized oracle that calls the Anthropic judge and returns verdict on-chain	Requires a funded LINK subscription; LINK obtainable from Chainlink faucet
Base Sepolia Faucet	Free testnet ETH for gas	Use Coinbase or Alchemy faucet
Circle Testnet USDC Faucet	Free testnet USDC for escrow payments	Required before any end-to-end test
Dev Tooling
Tool	Purpose
Node.js 18+ / npm	Required runtime for Hardhat
Python `venv`	Isolated Python environment; one per agent process is recommended
`.env` file	Single file at project root for all secrets; never commit to git
`.gitignore`	Must include `wallet.json`, `.env`, `node_modules/`, `__pycache__/`
Metamask (optional)	Manual inspection of testnet wallets and transactions during debugging
---
Tech Stack Evaluation Notes
These notes document why each major tool was chosen and flag any known tradeoffs or risks.
CDP AgentKit — ✅ Correct Choice
Its value in this project is narrow but real: it handles wallet key generation and provides pre-built LangChain Tool wrappers that plug directly into CrewAI. This saves writing boilerplate Web3 transaction-signing code. It is not used for event listening or read calls (Web3.py handles those). It is not overkill — it is the right tool for its specific job on Base.
CrewAI — ✅ Correct Choice (with awareness)
CrewAI's role/delegation model maps naturally to the Manager + QA Judge pattern. The tradeoff is that CrewAI is primarily designed for sequential task pipelines, not stateful transaction flows. The stateful escrow logic lives in the Python tool code and the smart contract — CrewAI just decides when to call which tool. As long as that boundary is respected, CrewAI is a clean fit.
Chainlink Functions — ⚠️ Right Architecture, High Setup Cost
This is the only genuinely risky tech choice. It is the correct architectural solution (trustless, decentralised dispute resolution) but it requires: writing a JavaScript DON script, managing a LINK token subscription, and dealing with Chainlink's callback/fulfillment pattern in Solidity. If prototype time is short, use the centralized arbitrator fallback described in Plot Hole 3. Do not abandon Chainlink Functions as the target architecture — just treat the fallback as a temporary scaffold.
Hardhat over Foundry — ✅ Correct for this project
Foundry is faster and uses Solidity-native tests, but Hardhat has better Chainlink plugin support and more documentation for Base Sepolia deployments. Given that Chainlink Functions is already the highest-risk setup task, staying in the more documented ecosystem reduces friction.
OpenZeppelin — ✅ Non-negotiable
Never write custom `ReentrancyGuard` or token transfer logic for an escrow contract. OpenZeppelin's audited primitives are mandatory here.
Base Sepolia — ✅ Strongest choice available
Low gas fees, native CDP AgentKit support, Chainlink oracle coverage, and a reliable testnet faucet. No counterpoints.
Token: USDC only — ✅ Correct simplification
Dual-token (USDC + ETH) escrow logic doubles contract complexity for no prototype benefit. Testnet USDC from the Circle faucet is sufficient.