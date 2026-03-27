"""
Graph construction — wires the supervisor and specialist agents into a
LangGraph StateGraph with conditional routing and human-in-the-loop support.

Flow:
    START → supervisor_node → route_decision → agent_node → END
                                   ↓
                           (if approval needed)
                                   ↓
                            approval_gate → agent_node → END
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml
from langgraph.graph import END, StateGraph

from src.agents.base import BaseAgent
from src.agents.coder_agent import CoderAgent
from src.agents.research_agent import ResearchAgent
from src.agents.writer_agent import WriterAgent
from src.permissions import PermissionDenied, PermissionManager, RateLimitExceeded
from src.state import AgentAction, GraphState
from src.supervisor import Supervisor
from src.tools.builtin import BUILTIN_TOOLS
from src.tools.registry import ToolRegistry

logger = logging.getLogger(__name__)

# Map of agent names to their classes (for custom agents)
AGENT_CLASS_MAP: dict[str, type[BaseAgent]] = {
    "research": ResearchAgent,
    "writer": WriterAgent,
    "coder": CoderAgent,
}

_CONFIG_DIR = Path(__file__).parent / "config"


def load_agent_configs() -> list[dict[str, Any]]:
    """Load and filter enabled agents from agents.yaml."""
    config_path = _CONFIG_DIR / "agents.yaml"
    with open(config_path) as f:
        config = yaml.safe_load(f)

    all_agents = config.get("agents", [])
    enabled = [a for a in all_agents if a.get("enabled", False)]

    logger.info(
        "Loaded %d agents (%d enabled): %s",
        len(all_agents),
        len(enabled),
        [a["name"] for a in enabled],
    )
    return enabled


def build_agent_instances(
    agent_configs: list[dict[str, Any]],
    tool_registry: ToolRegistry,
    permission_manager: PermissionManager,
) -> dict[str, BaseAgent]:
    """
    Instantiate agent objects from config, binding the right tools to each.
    """
    agents: dict[str, BaseAgent] = {}

    for cfg in agent_configs:
        name = cfg["name"]
        agent_cls = AGENT_CLASS_MAP.get(name, BaseAgent)

        # Resolve tools for this agent
        tool_names = cfg.get("tools", [])
        tools = tool_registry.get_tools_for_agent(tool_names)

        # Get max response length from permissions
        max_len = permission_manager.get_max_response_length(name)

        agent = agent_cls(
            model_name=cfg.get("model"),
            tools=tools,
            max_response_length=max_len,
        )

        # Apply system prompt override if configured
        if cfg.get("system_prompt_override"):
            agent.system_prompt = cfg["system_prompt_override"]

        agents[name] = agent
        logger.debug("Built agent: %s (%s) with tools %s", name, agent_cls.__name__, tool_names)

    return agents


def build_graph() -> tuple[StateGraph, dict[str, Any]]:
    """
    Construct and compile the full supervisor graph.

    Returns:
        Tuple of (compiled_graph, metadata_dict).
        metadata_dict contains references to the supervisor, agents, etc.
        for introspection and testing.
    """
    # 1. Load configs
    agent_configs = load_agent_configs()
    if not agent_configs:
        raise RuntimeError("No enabled agents found in agents.yaml")

    # 2. Set up tools and permissions
    tool_registry = ToolRegistry()
    tool_registry.register_many(BUILTIN_TOOLS)

    permission_manager = PermissionManager()

    # 3. Build agent instances
    agents = build_agent_instances(agent_configs, tool_registry, permission_manager)

    # 4. Build supervisor
    supervisor = Supervisor(agent_configs)

    # ─── Define graph nodes ─────────────────────────────────────────

    async def supervisor_node(state: GraphState) -> dict:
        """Route the user's message to a specialist agent."""
        decision = await supervisor.route(state.user_input)
        logger.info(
            "Supervisor routing: '%s' → %s (reason: %s)",
            state.user_input[:80],
            decision["agent"],
            decision["reason"],
        )
        return {
            "next_agent": decision["agent"],
            "current_agent": "supervisor",
            "audit_log": [
                AgentAction(
                    agent_name="supervisor",
                    input_summary=state.user_input[:200],
                    output_summary=f"Route to {decision['agent']}",
                    routing_reason=decision["reason"],
                    timestamp=datetime.now(timezone.utc).isoformat(),
                )
            ],
        }

    async def agent_node(state: GraphState) -> dict:
        """Execute the selected specialist agent."""
        agent_name = state.next_agent
        agent = agents.get(agent_name)

        if not agent:
            error_msg = f"Agent '{agent_name}' not found. Available: {list(agents.keys())}"
            logger.error(error_msg)
            return {"final_response": error_msg}

        # Check permissions
        try:
            permission_manager.check(agent_name, "can_send_messages")
            permission_manager.check_rate_limit(agent_name)
        except (PermissionDenied, RateLimitExceeded) as e:
            logger.warning("Permission/rate check failed: %s", e)
            return {
                "final_response": f"⚠️ {e}",
                "audit_log": [
                    AgentAction(
                        agent_name=agent_name,
                        input_summary=state.user_input[:200],
                        output_summary=f"DENIED: {e}",
                        routing_reason="Permission check failed",
                        approved=False,
                        timestamp=datetime.now(timezone.utc).isoformat(),
                    )
                ],
            }

        # Check if approval is needed
        if permission_manager.requires_approval(agent_name) and not state.approval_pending:
            return {
                "approval_pending": True,
                "final_response": (
                    f"🔒 Agent *{agent_name}* wants to respond but requires approval.\n"
                    f"Reason: {state.audit_log[-1].routing_reason if state.audit_log else 'N/A'}\n"
                    f"React with ✅ to approve or ❌ to deny."
                ),
                "current_agent": agent_name,
            }

        # Execute the agent
        context = {
            "channel_name": state.metadata.get("channel_name"),
            "user_name": state.metadata.get("user_name"),
            "thread_ts": state.metadata.get("thread_ts"),
        }

        try:
            response = await agent.process(state.user_input, context)
        except Exception as e:
            logger.exception("Agent '%s' failed: %s", agent_name, e)
            response = f"Sorry, I encountered an error while processing that: {e}"

        return {
            "final_response": response,
            "current_agent": agent_name,
            "turn_count": state.turn_count + 1,
            "approval_pending": False,
            "audit_log": [
                AgentAction(
                    agent_name=agent_name,
                    input_summary=state.user_input[:200],
                    output_summary=response[:200],
                    routing_reason="Executed successfully",
                    approved=True,
                    timestamp=datetime.now(timezone.utc).isoformat(),
                )
            ],
        }

    # ─── Define routing logic ───────────────────────────────────────

    def route_decision(state: GraphState) -> str:
        """Conditional edge: decide whether to proceed to agent or stop."""
        if state.turn_count >= state.max_turns:
            logger.warning("Max turns (%d) exceeded, stopping", state.max_turns)
            return END
        return "agent_node"

    # ─── Assemble the graph ─────────────────────────────────────────

    graph = StateGraph(GraphState)

    # Add nodes
    graph.add_node("supervisor_node", supervisor_node)
    graph.add_node("agent_node", agent_node)

    # Add edges
    graph.set_entry_point("supervisor_node")
    graph.add_conditional_edges("supervisor_node", route_decision)
    graph.add_edge("agent_node", END)

    compiled = graph.compile()

    metadata = {
        "agents": agents,
        "supervisor": supervisor,
        "permission_manager": permission_manager,
        "tool_registry": tool_registry,
        "agent_configs": agent_configs,
    }

    return compiled, metadata
