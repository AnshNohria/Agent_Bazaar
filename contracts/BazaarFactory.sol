// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import "./AgentRegistry.sol";
import "./AgentEscrow.sol";

/**
 * @title BazaarFactory
 * @notice Single-deploy entry point for the entire Agent Bazaar protocol.
 *
 *         Deploy this contract with a USDC token address. It creates
 *         AgentRegistry and AgentEscrow in its constructor, so callers
 *         only need to know the Factory address — the sub-contract
 *         addresses are readable via `registry()` and `escrow()`.
 */
contract BazaarFactory {

    AgentRegistry public immutable registry;
    AgentEscrow   public immutable escrow;
    address       public immutable deployer;

    event BazaarDeployed(
        address indexed registry,
        address indexed escrow,
        address indexed deployer
    );

    constructor() {
        deployer = msg.sender;

        registry = new AgentRegistry();
        escrow   = new AgentEscrow();

        emit BazaarDeployed(
            address(registry),
            address(escrow),
            msg.sender
        );
    }

    /// @notice Convenience view — all protocol addresses in one call.
    function getProtocolAddresses()
        external
        view
        returns (
            address registryAddr,
            address escrowAddr
        )
    {
        return (address(registry), address(escrow));
    }
}
