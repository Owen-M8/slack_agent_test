"""
Supervisor — inspects incoming messages and routes to the right specialist agent.

This is the "brain" of the multi-agent system. It uses an LLM call to decide
which specialist should handle each request, based on the agent descriptions
loaded from agents.yaml.

The supervisor never answers questions directly — it only routes.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from src.agents.base import get_chat_model

logger = logging.getLogger(__name__)


class Supervisor:
    """
    Routes user messages to the appropriate specialist agent.

    The routing decision is made by an LLM that sees the agent descriptions
    and picks the best match. This makes routing extensible — add a new agent
    to the config and the supervisor learns to route to it automatically.
    """

    def __init__(self, agent_configs: list[dict[str, Any]]):
        """
        Args:
            agent_configs: List of agent dicts from agents.yaml (only enabled ones).
        """
        self.agent_configs = agent_configs
        self.model = get_chat_model()
        self._system_prompt = self._build_system_prompt()

    def _build_system_prompt(self) -> str:
        agent_descriptions = "\n".join(
            f"- **{cfg['name']}**: {cfg['description']}"
            for cfg in self.agent_configs
        )

        return f"""You are a routing supervisor for a multi-agent system.
Your ONLY job is to decide which specialist agent should handle the user's message.

Available agents:
{agent_descriptions}

Rules:
1. Pick exactly ONE agent that best matches the user's intent.
2. If no agent is a clear fit, pick the one closest to the request.
3. If the message is a greeting or casual chat, route to "research" as a fallback.
4. Respond with ONLY a JSON object in this exact format:

{{"agent": "agent_name", "reason": "brief explanation of why this agent"}}

Do not include any other text, markdown, or explanation outside the JSON."""

    async def route(self, user_message: str) -> dict[str, str]:
        """
        Decide which agent should handle the message.

        Returns:
            dict with 'agent' (name) and 'reason' (explanation).
        """
        messages = [
            SystemMessage(content=self._system_prompt),
            HumanMessage(content=user_message),
        ]

        response = await self.model.ainvoke(messages)
        content = response.content if isinstance(response.content, str) else str(response.content)

        # Parse the JSON response
        try:
            # Strip markdown code fences if the model wraps the response
            cleaned = content.strip()
            if cleaned.startswith("```"):
                cleaned = cleaned.split("\n", 1)[1]  # remove first line
                cleaned = cleaned.rsplit("```", 1)[0]  # remove last fence
                cleaned = cleaned.strip()

            decision = json.loads(cleaned)

            # Validate the agent name exists
            valid_names = {cfg["name"] for cfg in self.agent_configs}
            if decision.get("agent") not in valid_names:
                logger.warning(
                    "Supervisor routed to unknown agent '%s', falling back to research",
                    decision.get("agent"),
                )
                decision = {
                    "agent": "research",
                    "reason": f"Fallback — supervisor suggested unknown agent '{decision.get('agent')}'",
                }

            return decision

        except (json.JSONDecodeError, KeyError) as e:
            logger.error("Supervisor routing failed to parse: %s\nRaw: %s", e, content)
            return {
                "agent": "research",
                "reason": f"Fallback — supervisor response was not valid JSON: {e}",
            }
