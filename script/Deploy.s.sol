// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import "forge-std/Script.sol";
import "../contracts/AgentRegistry.sol";
import "../contracts/AgentEscrow.sol";

contract DeployScript is Script {
    function run() external {
        // For Anvil, use the first default private key.
        // For Base Sepolia, set DEPLOYER_PRIVATE_KEY in .env.
        uint256 deployerKey = vm.envOr(
            "DEPLOYER_PRIVATE_KEY",
            uint256(0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80)
        );

        // USDC address: Anvil mock will be deployed separately;
        // on Base Sepolia use the real Circle testnet USDC.
        address usdcAddress = vm.envOr(
            "USDC_TOKEN_ADDRESS",
            address(0x036CbD53842c5426634e7929541eC2318f3dCF7e)
        );

        vm.startBroadcast(deployerKey);

        AgentRegistry registry = new AgentRegistry();
        AgentEscrow   escrow   = new AgentEscrow(usdcAddress);

        vm.stopBroadcast();

        console.log("AgentRegistry deployed to:", address(registry));
        console.log("AgentEscrow   deployed to:", address(escrow));
        console.log("");
        console.log("Add to .env:");
        console.log("  AGENT_REGISTRY_ADDRESS=%s", vm.toString(address(registry)));
        console.log("  AGENT_ESCROW_ADDRESS=%s",   vm.toString(address(escrow)));
    }
}
