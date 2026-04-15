// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import "@openzeppelin/contracts/access/Ownable.sol";
import "@openzeppelin/contracts/utils/ReentrancyGuard.sol";
import "@openzeppelin/contracts/token/ERC20/IERC20.sol";

/**
 * @title AgentEscrow
 * @notice Holds testnet USDC in escrow between a Manager and a Specialist.
 *         Implements the full state machine described in the Agent-Bazaar
 *         protocol: createJob → submitWorkHash → approve/dispute/refund.
 *
 *         Dispute resolution uses a *centralized oracle fallback* – a trusted
 *         arbitrator address stored per-job. In production this would be
 *         replaced by a Chainlink Functions callback.
 */
contract AgentEscrow is Ownable, ReentrancyGuard {

    IERC20 public immutable usdc;

    enum Status {
        Created,            // 0 – USDC locked, waiting for hash
        HashSubmitted,      // 1 – worker committed hash, delivery timer started
        Approved,           // 2 – manager approved, USDC released
        Disputed,           // 3 – dispute raised, awaiting oracle
        Refunded            // 4 – USDC returned to manager
    }

    struct Job {
        uint256 jobId;
        address manager;
        address worker;
        uint256 amount;           // USDC in 6-decimal integer form
        bytes32 commitHash;       // SHA-256 of result text (set in State 1)
        Status  status;
        uint256 hashDeadline;     // unix timestamp – worker must hash before this
        uint256 deliveryDeadline; // unix timestamp – set when hash is submitted
        address oracleJudge;      // centralized arbitrator (fallback for Chainlink)
    }

    uint256 public nextJobId;
    mapping(uint256 => Job) public jobs;

    uint256 public constant DELIVERY_WINDOW = 1 hours;

    // ── Events ──────────────────────────────────────────────
    event JobCreated(
        uint256 indexed jobId,
        address indexed manager,
        address indexed worker,
        uint256 amount,
        uint256 hashDeadline
    );
    event WorkHashSubmitted(uint256 indexed jobId, bytes32 dataHash);
    event JobApproved(uint256 indexed jobId);
    event DisputeRaised(uint256 indexed jobId);
    event DisputeResolved(uint256 indexed jobId, uint8 verdict);
    event JobRefunded(uint256 indexed jobId);

    constructor(address _usdc) Ownable(msg.sender) {
        usdc = IERC20(_usdc);
    }

    // ── Core protocol functions ─────────────────────────────

    /**
     * @notice Lock USDC and create a new job.
     *         Caller must have approved this contract to spend `amount` USDC.
     * @param worker          Specialist wallet address.
     * @param amount          USDC amount (6-decimal integer).
     * @param hashDeadline    Unix timestamp by which the worker must submit a hash.
     * @param oracleJudge     Address of the centralized oracle/arbitrator.
     */
    function createJob(
        address worker,
        uint256 amount,
        uint256 hashDeadline,
        address oracleJudge
    ) external nonReentrant returns (uint256 jobId) {
        require(worker != address(0), "Invalid worker");
        require(amount > 0, "Amount must be > 0");
        require(hashDeadline > block.timestamp, "Deadline in the past");

        bool ok = usdc.transferFrom(msg.sender, address(this), amount);
        require(ok, "USDC transfer failed");

        jobId = nextJobId++;
        jobs[jobId] = Job({
            jobId: jobId,
            manager: msg.sender,
            worker: worker,
            amount: amount,
            commitHash: bytes32(0),
            status: Status.Created,
            hashDeadline: hashDeadline,
            deliveryDeadline: 0,
            oracleJudge: oracleJudge
        });

        emit JobCreated(jobId, msg.sender, worker, amount, hashDeadline);
    }

    /**
     * @notice Worker submits the SHA-256 hash of the result text.
     *         Starts the delivery deadline timer.
     */
    function submitWorkHash(uint256 jobId, bytes32 dataHash) external {
        Job storage job = jobs[jobId];
        require(msg.sender == job.worker, "Only worker");
        require(job.status == Status.Created, "Wrong status");
        require(block.timestamp <= job.hashDeadline, "Hash deadline passed");

        job.commitHash = dataHash;
        job.status = Status.HashSubmitted;
        job.deliveryDeadline = block.timestamp + DELIVERY_WINDOW;

        emit WorkHashSubmitted(jobId, dataHash);
    }

    /**
     * @notice Manager approves the work; USDC is released to the worker.
     */
    function approveAndPay(uint256 jobId) external nonReentrant {
        Job storage job = jobs[jobId];
        require(
            msg.sender == job.manager || msg.sender == job.oracleJudge,
            "Not authorised"
        );
        require(job.status == Status.HashSubmitted || job.status == Status.Disputed, "Wrong status");

        job.status = Status.Approved;
        bool ok = usdc.transfer(job.worker, job.amount);
        require(ok, "USDC transfer failed");

        emit JobApproved(jobId);
    }

    /**
     * @notice Return USDC to the manager. Callable when:
     *         - hash deadline expired and no hash submitted, OR
     *         - delivery deadline expired and manager hasn't approved, OR
     *         - oracle ruled in manager's favour.
     */
    function refundManager(uint256 jobId) external nonReentrant {
        Job storage job = jobs[jobId];
        require(
            msg.sender == job.manager || msg.sender == job.oracleJudge,
            "Not authorised"
        );

        bool hashExpired = job.status == Status.Created
            && block.timestamp > job.hashDeadline;

        bool deliveryExpired = job.status == Status.HashSubmitted
            && block.timestamp > job.deliveryDeadline;

        bool oracleRefund = msg.sender == job.oracleJudge
            && job.status == Status.Disputed;

        require(hashExpired || deliveryExpired || oracleRefund, "Refund conditions not met");

        job.status = Status.Refunded;
        bool ok = usdc.transfer(job.manager, job.amount);
        require(ok, "USDC transfer failed");

        emit JobRefunded(jobId);
    }

    /**
     * @notice Manager raises a dispute after receiving delivery.
     *         Only callable after the worker has submitted a commit hash.
     */
    function raiseDispute(uint256 jobId) external {
        Job storage job = jobs[jobId];
        require(msg.sender == job.manager, "Only manager");
        require(job.status == Status.HashSubmitted, "Wrong status");

        job.status = Status.Disputed;
        emit DisputeRaised(jobId);
    }

    /**
     * @notice Oracle/arbitrator settles a dispute.
     * @param verdict 1 = worker wins (approve+pay), 0 = manager wins (refund).
     */
    function fulfillDisputeJudgment(uint256 jobId, uint8 verdict) external nonReentrant {
        Job storage job = jobs[jobId];
        require(msg.sender == job.oracleJudge, "Only oracle");
        require(job.status == Status.Disputed, "Wrong status");

        emit DisputeResolved(jobId, verdict);

        if (verdict == 1) {
            job.status = Status.Approved;
            bool ok = usdc.transfer(job.worker, job.amount);
            require(ok, "USDC transfer failed");
            emit JobApproved(jobId);
        } else {
            job.status = Status.Refunded;
            bool ok = usdc.transfer(job.manager, job.amount);
            require(ok, "USDC transfer failed");
            emit JobRefunded(jobId);
        }
    }

    // ── View helpers ────────────────────────────────────────

    function getJob(uint256 jobId) external view returns (Job memory) {
        return jobs[jobId];
    }

    function getCommitHash(uint256 jobId) external view returns (bytes32) {
        return jobs[jobId].commitHash;
    }
}
