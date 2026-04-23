// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import "forge-std/Script.sol";
import "../contracts/AgentRegistry.sol";
import "../contracts/AgentEscrow.sol";
import "../contracts/MockUSDC.sol";

contract DeployScript is Script {
    uint256 internal constant DEFAULT_ANVIL_KEY =
        uint256(0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80);
    address internal constant BASE_SEPOLIA_USDC =
        address(0x036CbD53842c5426634e7929541eC2318f3dCF7e);

    function run() external returns (address registryAddress, address escrowAddress, address usdcAddress) {
        bool isLocal = block.chainid == 31337 || block.chainid == 1337;

        // Never silently use the default Anvil private key on public testnets.
        uint256 deployerKey = vm.envOr("DEPLOYER_PRIVATE_KEY", uint256(0));
        if (deployerKey == 0) {
            require(isLocal, "DEPLOYER_PRIVATE_KEY is required on non-local chain");
            deployerKey = DEFAULT_ANVIL_KEY;
        }

        bool deployMockUsdc = vm.envOr("DEPLOY_MOCK_USDC", false);
        address envUsdcAddress = vm.envOr("USDC_TOKEN_ADDRESS", address(0));

        vm.startBroadcast(deployerKey);

        if (deployMockUsdc) {
            MockUSDC mockUsdc = new MockUSDC();
            usdcAddress = address(mockUsdc);
        } else if (envUsdcAddress != address(0)) {
            usdcAddress = envUsdcAddress;
        } else {
            require(!isLocal, "Set USDC_TOKEN_ADDRESS or DEPLOY_MOCK_USDC=1 for local deployments");
            usdcAddress = BASE_SEPOLIA_USDC;
        }

        AgentRegistry registry = new AgentRegistry();
        AgentEscrow escrow = new AgentEscrow(usdcAddress);

        vm.stopBroadcast();

        registryAddress = address(registry);
        escrowAddress = address(escrow);

        _writeDeploymentJson(vm.addr(deployerKey), registryAddress, escrowAddress, usdcAddress);

        console.log("Network chain ID:", block.chainid);
        console.log("Deployer:", vm.addr(deployerKey));
        console.log("AgentRegistry deployed to:", registryAddress);
        console.log("AgentEscrow   deployed to:", escrowAddress);
        console.log("USDC used by escrow:", usdcAddress);
        console.log("");
        console.log("Add to .env:");
        console.log("  AGENT_REGISTRY_ADDRESS=%s", vm.toString(registryAddress));
        console.log("  AGENT_ESCROW_ADDRESS=%s", vm.toString(escrowAddress));
        console.log("  USDC_TOKEN_ADDRESS=%s", vm.toString(usdcAddress));
    }

    function _writeDeploymentJson(
        address deployer,
        address registryAddress,
        address escrowAddress,
        address usdcAddress
    ) internal {
        string memory objectKey = "deployment";
        string memory path = string.concat(
            vm.projectRoot(),
            "/deployments/",
            vm.toString(block.chainid),
            ".json"
        );

        vm.serializeUint(objectKey, "chainId", block.chainid);
        vm.serializeAddress(objectKey, "deployer", deployer);
        vm.serializeAddress(objectKey, "agentRegistry", registryAddress);
        vm.serializeAddress(objectKey, "agentEscrow", escrowAddress);
        string memory finalJson = vm.serializeAddress(objectKey, "usdcToken", usdcAddress);
        vm.writeJson(finalJson, path);
    }
}
