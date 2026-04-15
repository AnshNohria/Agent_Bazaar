// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import "forge-std/Test.sol";
import "../contracts/AgentEscrow.sol";
import "@openzeppelin/contracts/token/ERC20/ERC20.sol";

/// @dev Minimal ERC-20 for testing (replaces real USDC on a local fork).
contract MockUSDC is ERC20 {
    constructor() ERC20("Mock USDC", "USDC") {
        _mint(msg.sender, 1_000_000 * 1e6);
    }
    function decimals() public pure override returns (uint8) { return 6; }
}

contract AgentEscrowTest is Test {
    AgentEscrow escrow;
    MockUSDC    usdc;

    address manager   = address(0x1);
    address worker    = address(0x2);
    address oracle    = address(0x3);

    uint256 constant AMOUNT = 40_000; // 0.04 USDC in 6-decimal form

    function setUp() public {
        usdc   = new MockUSDC();
        escrow = new AgentEscrow(address(usdc));

        // Fund the manager with USDC
        usdc.transfer(manager, 1_000_000);
    }

    // ── createJob ───────────────────────────────────────────

    function test_createJob() public {
        vm.startPrank(manager);
        usdc.approve(address(escrow), AMOUNT);
        uint256 jobId = escrow.createJob(worker, AMOUNT, block.timestamp + 2 hours, oracle);
        vm.stopPrank();

        assertEq(jobId, 0);
        AgentEscrow.Job memory job = escrow.getJob(0);
        assertEq(job.manager, manager);
        assertEq(job.worker, worker);
        assertEq(job.amount, AMOUNT);
        assertEq(uint(job.status), uint(AgentEscrow.Status.Created));
    }

    function test_createJob_reverts_on_zero_amount() public {
        vm.startPrank(manager);
        usdc.approve(address(escrow), AMOUNT);
        vm.expectRevert("Amount must be > 0");
        escrow.createJob(worker, 0, block.timestamp + 2 hours, oracle);
        vm.stopPrank();
    }

    // ── submitWorkHash ──────────────────────────────────────

    function test_submitWorkHash() public {
        // create job
        vm.startPrank(manager);
        usdc.approve(address(escrow), AMOUNT);
        escrow.createJob(worker, AMOUNT, block.timestamp + 2 hours, oracle);
        vm.stopPrank();

        // worker submits hash
        bytes32 hash = keccak256("hello world");
        vm.prank(worker);
        escrow.submitWorkHash(0, hash);

        assertEq(escrow.getCommitHash(0), hash);
        AgentEscrow.Job memory job = escrow.getJob(0);
        assertEq(uint(job.status), uint(AgentEscrow.Status.HashSubmitted));
        assertGt(job.deliveryDeadline, block.timestamp);
    }

    function test_submitWorkHash_reverts_after_deadline() public {
        vm.startPrank(manager);
        usdc.approve(address(escrow), AMOUNT);
        escrow.createJob(worker, AMOUNT, block.timestamp + 2 hours, oracle);
        vm.stopPrank();

        vm.warp(block.timestamp + 3 hours);
        bytes32 hash = keccak256("late");
        vm.prank(worker);
        vm.expectRevert("Hash deadline passed");
        escrow.submitWorkHash(0, hash);
    }

    // ── approveAndPay ───────────────────────────────────────

    function test_approveAndPay() public {
        // setup: create + submit hash
        vm.startPrank(manager);
        usdc.approve(address(escrow), AMOUNT);
        escrow.createJob(worker, AMOUNT, block.timestamp + 2 hours, oracle);
        vm.stopPrank();

        vm.prank(worker);
        escrow.submitWorkHash(0, keccak256("result"));

        // manager approves
        uint256 workerBefore = usdc.balanceOf(worker);
        vm.prank(manager);
        escrow.approveAndPay(0);

        assertEq(usdc.balanceOf(worker), workerBefore + AMOUNT);
        assertEq(uint(escrow.getJob(0).status), uint(AgentEscrow.Status.Approved));
    }

    // ── refundManager (hash deadline) ───────────────────────

    function test_refund_after_hash_deadline() public {
        vm.startPrank(manager);
        usdc.approve(address(escrow), AMOUNT);
        escrow.createJob(worker, AMOUNT, block.timestamp + 2 hours, oracle);
        vm.stopPrank();

        vm.warp(block.timestamp + 3 hours);

        uint256 managerBefore = usdc.balanceOf(manager);
        vm.prank(manager);
        escrow.refundManager(0);

        assertEq(usdc.balanceOf(manager), managerBefore + AMOUNT);
        assertEq(uint(escrow.getJob(0).status), uint(AgentEscrow.Status.Refunded));
    }

    // ── refundManager (delivery deadline) ───────────────────

    function test_refund_after_delivery_deadline() public {
        vm.startPrank(manager);
        usdc.approve(address(escrow), AMOUNT);
        escrow.createJob(worker, AMOUNT, block.timestamp + 2 hours, oracle);
        vm.stopPrank();

        vm.prank(worker);
        escrow.submitWorkHash(0, keccak256("data"));

        vm.warp(block.timestamp + 2 hours);

        uint256 managerBefore = usdc.balanceOf(manager);
        vm.prank(manager);
        escrow.refundManager(0);
        assertEq(usdc.balanceOf(manager), managerBefore + AMOUNT);
    }

    // ── raiseDispute + fulfillDisputeJudgment ───────────────

    function test_dispute_worker_wins() public {
        vm.startPrank(manager);
        usdc.approve(address(escrow), AMOUNT);
        escrow.createJob(worker, AMOUNT, block.timestamp + 2 hours, oracle);
        vm.stopPrank();

        vm.prank(worker);
        escrow.submitWorkHash(0, keccak256("good work"));

        vm.prank(manager);
        escrow.raiseDispute(0);
        assertEq(uint(escrow.getJob(0).status), uint(AgentEscrow.Status.Disputed));

        // oracle rules in worker's favour
        uint256 workerBefore = usdc.balanceOf(worker);
        vm.prank(oracle);
        escrow.fulfillDisputeJudgment(0, 1);

        assertEq(usdc.balanceOf(worker), workerBefore + AMOUNT);
        assertEq(uint(escrow.getJob(0).status), uint(AgentEscrow.Status.Approved));
    }

    function test_dispute_manager_wins() public {
        vm.startPrank(manager);
        usdc.approve(address(escrow), AMOUNT);
        escrow.createJob(worker, AMOUNT, block.timestamp + 2 hours, oracle);
        vm.stopPrank();

        vm.prank(worker);
        escrow.submitWorkHash(0, keccak256("bad work"));

        vm.prank(manager);
        escrow.raiseDispute(0);

        // oracle rules in manager's favour
        uint256 managerBefore = usdc.balanceOf(manager);
        vm.prank(oracle);
        escrow.fulfillDisputeJudgment(0, 0);

        assertEq(usdc.balanceOf(manager), managerBefore + AMOUNT);
        assertEq(uint(escrow.getJob(0).status), uint(AgentEscrow.Status.Refunded));
    }
}
