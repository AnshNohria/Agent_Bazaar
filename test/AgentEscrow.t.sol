// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import "forge-std/Test.sol";
import "../contracts/AgentEscrow.sol";

contract AgentEscrowTest is Test {
    AgentEscrow escrow;

    address manager   = address(0x1);
    address worker    = address(0x2);
    address oracle    = address(0x3);

    uint256 constant AMOUNT = 40_000_000_000_000_000; // 0.04 ETH

    function setUp() public {
        escrow = new AgentEscrow();
        vm.deal(manager, 100 ether); // Fund manager with ETH
    }

    // ── createJob ───────────────────────────────────────────

    function test_createJob() public {
        vm.startPrank(manager);
        uint256 jobId = escrow.createJob{value: AMOUNT}(worker, AMOUNT, block.timestamp + 2 hours, oracle);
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
        vm.expectRevert("Amount must be > 0");
        escrow.createJob{value: 0}(worker, 0, block.timestamp + 2 hours, oracle);
        vm.stopPrank();
    }

    // ── submitWorkHash ──────────────────────────────────────

    function test_submitWorkHash() public {
        vm.startPrank(manager);
        escrow.createJob{value: AMOUNT}(worker, AMOUNT, block.timestamp + 2 hours, oracle);
        vm.stopPrank();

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
        escrow.createJob{value: AMOUNT}(worker, AMOUNT, block.timestamp + 2 hours, oracle);
        vm.stopPrank();

        vm.warp(block.timestamp + 3 hours);
        bytes32 hash = keccak256("late");
        vm.prank(worker);
        vm.expectRevert("Hash deadline passed");
        escrow.submitWorkHash(0, hash);
    }

    // ── approveAndPay ───────────────────────────────────────

    function test_approveAndPay() public {
        vm.startPrank(manager);
        escrow.createJob{value: AMOUNT}(worker, AMOUNT, block.timestamp + 2 hours, oracle);
        vm.stopPrank();

        vm.prank(worker);
        escrow.submitWorkHash(0, keccak256("result"));

        uint256 workerBefore = worker.balance;
        vm.prank(manager);
        escrow.approveAndPay(0);

        assertEq(worker.balance, workerBefore + AMOUNT);
        assertEq(uint(escrow.getJob(0).status), uint(AgentEscrow.Status.Approved));
    }

    // ── refundManager (hash deadline) ───────────────────────

    function test_refund_after_hash_deadline() public {
        vm.startPrank(manager);
        escrow.createJob{value: AMOUNT}(worker, AMOUNT, block.timestamp + 2 hours, oracle);
        vm.stopPrank();

        vm.warp(block.timestamp + 3 hours);

        uint256 managerBefore = manager.balance;
        vm.prank(manager);
        escrow.refundManager(0);

        assertEq(manager.balance, managerBefore + AMOUNT);
        assertEq(uint(escrow.getJob(0).status), uint(AgentEscrow.Status.Refunded));
    }

    // ── refundManager (delivery deadline) ───────────────────

    function test_refund_after_delivery_deadline() public {
        vm.startPrank(manager);
        escrow.createJob{value: AMOUNT}(worker, AMOUNT, block.timestamp + 2 hours, oracle);
        vm.stopPrank();

        vm.prank(worker);
        escrow.submitWorkHash(0, keccak256("data"));

        vm.warp(block.timestamp + 2 hours);

        uint256 managerBefore = manager.balance;
        vm.prank(manager);
        escrow.refundManager(0);
        assertEq(manager.balance, managerBefore + AMOUNT);
    }

    // ── raiseDispute + fulfillDisputeJudgment ───────────────

    function test_dispute_worker_wins() public {
        vm.startPrank(manager);
        escrow.createJob{value: AMOUNT}(worker, AMOUNT, block.timestamp + 2 hours, oracle);
        vm.stopPrank();

        vm.prank(worker);
        escrow.submitWorkHash(0, keccak256("good work"));

        vm.prank(manager);
        escrow.raiseDispute(0);
        assertEq(uint(escrow.getJob(0).status), uint(AgentEscrow.Status.Disputed));

        uint256 workerBefore = worker.balance;
        vm.prank(oracle);
        escrow.fulfillDisputeJudgment(0, 1);

        assertEq(worker.balance, workerBefore + AMOUNT);
        assertEq(uint(escrow.getJob(0).status), uint(AgentEscrow.Status.Approved));
    }

    function test_dispute_manager_wins() public {
        vm.startPrank(manager);
        escrow.createJob{value: AMOUNT}(worker, AMOUNT, block.timestamp + 2 hours, oracle);
        vm.stopPrank();

        vm.prank(worker);
        escrow.submitWorkHash(0, keccak256("bad work"));

        vm.prank(manager);
        escrow.raiseDispute(0);

        uint256 managerBefore = manager.balance;
        vm.prank(oracle);
        escrow.fulfillDisputeJudgment(0, 0);

        assertEq(manager.balance, managerBefore + AMOUNT);
        assertEq(uint(escrow.getJob(0).status), uint(AgentEscrow.Status.Refunded));
    }
}
