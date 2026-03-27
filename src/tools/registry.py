"""
Tool registry — registers available tools and scopes them per-agent.

Each tool is a LangChain-compatible tool (decorated with @tool).
The registry maps tool names to tool instances and enforces which
agents can access which tools based on agents.yaml config.
"""

from __future__ import annotations

import logging
from typing import Any

from langchain_core.tools import BaseTool

logger = logging.getLogger(__name__)


class ToolRegistry:
    """
    Central registry for all available tools.

    Usage:
        registry = ToolRegistry()
        registry.register(my_tool)
        agent_tools = registry.get_tools_for_agent(["web_search", "calculate"])
    """

    def __init__(self):
        self._tools: dict[str, BaseTool] = {}

    def register(self, tool: BaseTool) -> None:
        """Register a tool by its name."""
        self._tools[tool.name] = tool
        logger.debug("Registered tool: %s", tool.name)

    def register_many(self, tools: list[BaseTool]) -> None:
        """Register multiple tools at once."""
        for tool in tools:
            self.register(tool)

    def get(self, name: str) -> BaseTool | None:
        """Get a tool by name."""
        return self._tools.get(name)

    def get_tools_for_agent(self, tool_names: list[str]) -> list[BaseTool]:
        """
        Return only the tools that an agent is configured to use.
        Unknown tool names are logged and skipped.
        """
        tools = []
        for name in tool_names:
            tool = self._tools.get(name)
            if tool:
                tools.append(tool)
            else:
                logger.warning("Agent requested unknown tool: %s", name)
        return tools

    @property
    def available_tools(self) -> list[str]:
        """List all registered tool names."""
        return list(self._tools.keys())
