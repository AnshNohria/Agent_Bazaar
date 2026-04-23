// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import "@openzeppelin/contracts/access/Ownable.sol";

/**
 * @title AgentRegistry
 * @notice Lightweight on-chain registry where Specialist agents advertise
 *         their HTTP endpoint, capability, and base price so that Manager
 *         agents can discover them without any hardcoded addresses.
 */
contract AgentRegistry is Ownable {

    struct AgentInfo {
        address agent;
        string  endpoint;     // e.g. "http://127.0.0.1:8001"
        string  capability;   // e.g. "web_research"
        uint256 basePrice;    // USDC amount in 6-decimal integer form
        bool    active;
        string  name;         // Agent-chosen display name
        string  role;         // e.g. manager / specialist / researcher
    }

    AgentInfo[] public agents;

    // agent address → index+1  (0 means not registered)
    mapping(address => uint256) private _agentIndex;

    event AgentRegistered(
        address indexed agent,
        string capability,
        uint256 basePrice,
        string name,
        string role
    );
    event AgentIdentityUpdated(address indexed agent, string name, string role);
    event AgentProfileUpdated(
        address indexed agent,
        string endpoint,
        string capability,
        uint256 basePrice
    );
    event AgentDeregistered(address indexed agent);

    constructor() Ownable(msg.sender) {}

    /**
     * @notice Register with minimal info (backwards-compatible).
     */
    function registerAgent(
        string calldata endpoint,
        string calldata capability,
        uint256 basePrice
    ) external {
        _registerAgent(
            msg.sender,
            endpoint,
            capability,
            basePrice,
            "Unnamed Agent",
            "agent"
        );
    }

    /**
     * @notice Register with explicit identity details.
     *         Any wallet can call this — managers, specialists, researchers, etc.
     */
    function registerAgentWithProfile(
        string calldata endpoint,
        string calldata capability,
        uint256 basePrice,
        string calldata name,
        string calldata role
    ) external {
        _registerAgent(msg.sender, endpoint, capability, basePrice, name, role);
    }

    /**
     * @notice Update your display name and role after registration.
     */
    function updateAgentIdentity(string calldata name, string calldata role) external {
        uint256 idx = _agentIndex[msg.sender];
        require(idx != 0, "Not registered");
        require(bytes(name).length > 0, "Name required");
        require(bytes(role).length > 0, "Role required");

        AgentInfo storage info = agents[idx - 1];
        info.name = name;
        info.role = role;

        emit AgentIdentityUpdated(msg.sender, name, role);
    }

    /**
     * @notice Update your full service profile — endpoint, capability, and price.
     *         Lets any agent change what they offer and at what price, at any time.
     */
    function updateAgentProfile(
        string calldata endpoint,
        string calldata capability,
        uint256 basePrice
    ) external {
        uint256 idx = _agentIndex[msg.sender];
        require(idx != 0, "Not registered");

        AgentInfo storage info = agents[idx - 1];
        info.endpoint   = endpoint;
        info.capability = capability;
        info.basePrice  = basePrice;

        emit AgentProfileUpdated(msg.sender, endpoint, capability, basePrice);
    }

    /**
     * @notice Return one registered agent by wallet address.
     */
    function getAgentByAddress(address agent) external view returns (AgentInfo memory) {
        uint256 idx = _agentIndex[agent];
        require(idx != 0, "Not registered");
        return agents[idx - 1];
    }

    /**
     * @notice Return ALL active agents regardless of capability.
     */
    function findAllAgents() external view returns (AgentInfo[] memory) {
        uint256 count;
        for (uint256 i = 0; i < agents.length; i++) {
            if (agents[i].active) count++;
        }
        AgentInfo[] memory result = new AgentInfo[](count);
        uint256 j;
        for (uint256 i = 0; i < agents.length; i++) {
            if (agents[i].active) result[j++] = agents[i];
        }
        return result;
    }

    function _registerAgent(
        address agent,
        string memory endpoint,
        string memory capability,
        uint256 basePrice,
        string memory name,
        string memory role
    ) internal {
        require(_agentIndex[agent] == 0, "Already registered");
        require(bytes(name).length > 0, "Name required");
        require(bytes(role).length > 0, "Role required");

        agents.push(AgentInfo({
            agent: agent,
            endpoint: endpoint,
            capability: capability,
            basePrice: basePrice,
            active: true,
            name: name,
            role: role
        }));

        _agentIndex[agent] = agents.length; // 1-based
        emit AgentRegistered(agent, capability, basePrice, name, role);
    }

    /**
     * @notice Deregister (soft-delete) – only the agent itself or the owner.
     */
    function deregisterAgent() external {
        uint256 idx = _agentIndex[msg.sender];
        require(idx != 0, "Not registered");
        agents[idx - 1].active = false;
        _agentIndex[msg.sender] = 0;
        emit AgentDeregistered(msg.sender);
    }

    /**
     * @notice Return all active agents that advertise *capability*.
     */
    function findAgents(string calldata capability)
        external
        view
        returns (AgentInfo[] memory)
    {
        uint256 count;
        for (uint256 i = 0; i < agents.length; i++) {
            if (agents[i].active && _strEq(agents[i].capability, capability)) {
                count++;
            }
        }

        AgentInfo[] memory result = new AgentInfo[](count);
        uint256 j;
        for (uint256 i = 0; i < agents.length; i++) {
            if (agents[i].active && _strEq(agents[i].capability, capability)) {
                result[j++] = agents[i];
            }
        }
        return result;
    }

    function agentCount() external view returns (uint256) {
        return agents.length;
    }

    function _strEq(string memory a, string memory b) private pure returns (bool) {
        return keccak256(bytes(a)) == keccak256(bytes(b));
    }
}
