// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import "forge-std/Test.sol";
import "../contracts/BazaarFactory.sol";

contract BazaarFactoryTest is Test {
    BazaarFactory factory;

    function setUp() public {
        factory = new BazaarFactory();
    }

    function test_initializes_agents() public {
        address registry = address(factory.registry());
        address escrow = address(factory.escrow());

        assertTrue(registry != address(0), "Registry not deployed");
        assertTrue(escrow != address(0), "Escrow not deployed");
        assertEq(factory.deployer(), address(this));
    }

    function test_protocol_addresses_helper() public {
        (address r, address e) = factory.getProtocolAddresses();
        assertEq(r, address(factory.registry()));
        assertEq(e, address(factory.escrow()));
    }
}
