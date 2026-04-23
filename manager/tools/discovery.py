"""DiscoverAgentsTool – queries the on-chain AgentRegistry."""

from __future__ import annotations

import json
from typing import Type

from crewai.tools import BaseTool
from pydantic import BaseModel, Field

from shared.blockchain import get_w3, get_registry_contract
from shared.config import wei_to_usdc
from shared.models import AgentRegistryEntry


class DiscoveryInput(BaseModel):
    capability: str = Field(..., description="Capability to search for, e.g. 'web_research'")


class DiscoverAgentsTool(BaseTool):
    name: str = "discover_agents"
    description: str = (
        "Query the on-chain AgentRegistry for Specialist agents that "
        "advertise a given capability. Returns a JSON list of matching agents "
        "with their endpoint, wallet address, and base price."
    )
    args_schema: Type[BaseModel] = DiscoveryInput

    def _run(self, capability: str) -> str:
        try:
            w3 = get_w3()
            registry = get_registry_contract(w3)
            raw = registry.functions.findAgents(capability).call()

            entries = []
            for agent_tuple in raw:
                name = agent_tuple[5] if len(agent_tuple) > 5 else None
                role = agent_tuple[6] if len(agent_tuple) > 6 else None

                entry = AgentRegistryEntry(
                    agent_address=agent_tuple[0],
                    endpoint=agent_tuple[1],
                    capability=agent_tuple[2],
                    base_price=wei_to_usdc(agent_tuple[3]),
                    name=name,
                    role=role,
                )
                entries.append(entry.model_dump())

            if not entries:
                return f"No agents found for capability '{capability}'."
            return json.dumps(entries, indent=2)

        except Exception as e:
            return f"Error querying registry: {e}"
