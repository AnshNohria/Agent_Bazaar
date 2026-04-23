// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import "forge-std/Test.sol";
import "../contracts/AgentRegistry.sol";

contract AgentRegistryTest is Test {
    AgentRegistry registry;

    address specialist1 = address(0x10);
    address specialist2 = address(0x20);

    function setUp() public {
        registry = new AgentRegistry();
    }

    function test_registerAgent() public {
        vm.prank(specialist1);
        registry.registerAgent("http://localhost:8001", "web_research", 30_000);

        assertEq(registry.agentCount(), 1);

        AgentRegistry.AgentInfo memory info = registry.getAgentByAddress(specialist1);
        assertEq(info.name, "Unnamed Agent");
        assertEq(info.role, "specialist");
    }

    function test_registerAgentWithProfile() public {
        vm.prank(specialist1);
        registry.registerAgentWithProfile(
            "http://localhost:8001",
            "web_research",
            30_000,
            "Ravi",
            "researcher"
        );

        AgentRegistry.AgentInfo memory info = registry.getAgentByAddress(specialist1);
        assertEq(info.name, "Ravi");
        assertEq(info.role, "researcher");
    }

    function test_updateAgentIdentity() public {
        vm.startPrank(specialist1);
        registry.registerAgent("http://localhost:8001", "web_research", 30_000);
        registry.updateAgentIdentity("IT Manager", "manager");
        vm.stopPrank();

        AgentRegistry.AgentInfo memory info = registry.getAgentByAddress(specialist1);
        assertEq(info.name, "IT Manager");
        assertEq(info.role, "manager");
    }

    function test_profile_requires_name_and_role() public {
        vm.startPrank(specialist1);

        vm.expectRevert("Name required");
        registry.registerAgentWithProfile(
            "http://localhost:8001",
            "web_research",
            30_000,
            "",
            "specialist"
        );

        vm.expectRevert("Role required");
        registry.registerAgentWithProfile(
            "http://localhost:8001",
            "web_research",
            30_000,
            "Alice",
            ""
        );

        vm.stopPrank();
    }

    function test_findAgents_by_capability() public {
        vm.prank(specialist1);
        registry.registerAgent("http://localhost:8001", "web_research", 30_000);

        vm.prank(specialist2);
        registry.registerAgent("http://localhost:8002", "code_review", 50_000);

        AgentRegistry.AgentInfo[] memory results = registry.findAgents("web_research");
        assertEq(results.length, 1);
        assertEq(results[0].agent, specialist1);

        results = registry.findAgents("code_review");
        assertEq(results.length, 1);
        assertEq(results[0].agent, specialist2);
    }

    function test_findAgents_returns_empty_for_unknown() public view {
        AgentRegistry.AgentInfo[] memory results = registry.findAgents("nonexistent");
        assertEq(results.length, 0);
    }

    function test_deregisterAgent() public {
        vm.prank(specialist1);
        registry.registerAgent("http://localhost:8001", "web_research", 30_000);

        vm.prank(specialist1);
        registry.deregisterAgent();

        AgentRegistry.AgentInfo[] memory results = registry.findAgents("web_research");
        assertEq(results.length, 0);
    }

    function test_cannot_register_twice() public {
        vm.startPrank(specialist1);
        registry.registerAgent("http://localhost:8001", "web_research", 30_000);

        vm.expectRevert("Already registered");
        registry.registerAgent("http://localhost:8002", "web_research", 40_000);
        vm.stopPrank();
    }
}
