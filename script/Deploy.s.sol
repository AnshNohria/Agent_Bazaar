// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import "forge-std/Script.sol";
import "../contracts/BazaarFactory.sol";
import "../contracts/AgentRegistry.sol";
import "../contracts/AgentEscrow.sol";

contract DeployScript is Script {
    uint256 internal constant DEFAULT_ANVIL_KEY =
        uint256(0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80);

    function run()
        external
        returns (
            address factoryAddress,
            address registryAddress,
            address escrowAddress
        )
    {
        bool isLocal = block.chainid == 31337 || block.chainid == 1337;

        // Never silently use the default Anvil private key on public testnets.
        uint256 deployerKey = vm.envOr("DEPLOYER_PRIVATE_KEY", uint256(0));
        if (deployerKey == 0) {
            require(isLocal, "DEPLOYER_PRIVATE_KEY is required on non-local chain");
            deployerKey = DEFAULT_ANVIL_KEY;
        }

        vm.startBroadcast(deployerKey);

        // ── Deploy BazaarFactory (single transaction) ───────────
        BazaarFactory factory = new BazaarFactory();

        vm.stopBroadcast();

        factoryAddress   = address(factory);
        registryAddress  = address(factory.registry());
        escrowAddress    = address(factory.escrow());

        _writeDeploymentJson(vm.addr(deployerKey), factoryAddress, registryAddress, escrowAddress);

        console.log("Network chain ID:", block.chainid);
        console.log("Deployer:", vm.addr(deployerKey));
        console.log("BazaarFactory deployed to:", factoryAddress);
        console.log("AgentRegistry deployed to:", registryAddress);
        console.log("AgentEscrow   deployed to:", escrowAddress);
        console.log("");
        console.log("Only ONE address needed -- set in .env:");
        console.log("  BAZAAR_FACTORY_ADDRESS=%s", vm.toString(factoryAddress));
        console.log("");
        console.log("Legacy individual addresses (auto-derived from factory):");
        console.log("  AGENT_REGISTRY_ADDRESS=%s", vm.toString(registryAddress));
        console.log("  AGENT_ESCROW_ADDRESS=%s", vm.toString(escrowAddress));
    }

    function _writeDeploymentJson(
        address deployer,
        address factoryAddress,
        address registryAddress,
        address escrowAddress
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
        vm.serializeAddress(objectKey, "bazaarFactory", factoryAddress);
        vm.serializeAddress(objectKey, "agentRegistry", registryAddress);
        string memory finalJson = vm.serializeAddress(objectKey, "agentEscrow", escrowAddress);
        vm.writeJson(finalJson, path);
    }
}
