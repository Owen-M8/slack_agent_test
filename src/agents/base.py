"""
Base agent class — all specialist agents inherit from this.

Provides:
- Model abstraction (swap between OpenAI / Anthropic via config)
- Tool binding
- Structured output with audit logging
- Response length enforcement
"""

from __future__ import annotations

import logging
import os
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.tools import BaseTool

logger = logging.getLogger(__name__)


def get_chat_model(
    provider: str | None = None,
    model_name: str | None = None,
    **kwargs,
):
    """
    Factory for the chat model. Reads from env if not provided.

    Thin abstraction layer — easy to swap providers without touching agent code.
    """
    provider = provider or os.getenv("MODEL_PROVIDER", "openai")
    model_name = model_name or os.getenv("MODEL_NAME", "gpt-4o")

    if provider == "anthropic":
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(model=model_name, **kwargs)
    else:
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(model=model_name, **kwargs)


class BaseAgent:
    """
    Base class for specialist agents.

    Subclass this to create a new agent. At minimum, override:
        - name: str
        - description: str
        - system_prompt: str

    Optionally override:
        - process(): for custom logic beyond simple LLM calls
    """

    name: str = "base"
    description: str = "A base agent"
    system_prompt: str = "You are a helpful assistant."

    def __init__(
        self,
        model_name: str | None = None,
        provider: str | None = None,
        tools: list[BaseTool] | None = None,
        max_response_length: int = 2000,
    ):
        self.model = get_chat_model(provider=provider, model_name=model_name)
        self.tools = tools or []
        self.max_response_length = max_response_length

        # Bind tools to the model if any are provided
        if self.tools:
            self.model = self.model.bind_tools(self.tools)

    async def process(self, message: str, context: dict[str, Any] | None = None) -> str:
        """
        Process a user message and return a response.

        Override this for agents that need custom logic (e.g., multi-step
        reasoning, tool orchestration, RAG pipelines).

        The default implementation does a single LLM call with the system prompt.
        """
        context = context or {}

        # Build message list
        messages = [
            SystemMessage(content=self._build_system_prompt(context)),
            HumanMessage(content=message),
        ]

        # Include conversation history if provided
        history = context.get("history", [])
        if history:
            messages = [messages[0]] + history + [messages[-1]]

        response = await self.model.ainvoke(messages)

        # Extract text content
        content = response.content if isinstance(response.content, str) else str(response.content)

        # Enforce max response length
        if len(content) > self.max_response_length:
            content = content[: self.max_response_length - 3] + "..."
            logger.warning(
                "Agent '%s' response truncated to %d chars",
                self.name,
                self.max_response_length,
            )

        return content

    def _build_system_prompt(self, context: dict[str, Any]) -> str:
        """
        Build the full system prompt, injecting context as needed.

        Override this for agents that need dynamic system prompts
        (e.g., injecting user preferences, channel context).
        """
        parts = [self.system_prompt]

        # Add metadata context if available
        channel = context.get("channel_name")
        if channel:
            parts.append(f"\nYou are responding in the #{channel} Slack channel.")

        user = context.get("user_name")
        if user:
            parts.append(f"The user's name is {user}.")

        return "\n".join(parts)

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} name='{self.name}' tools={[t.name for t in self.tools]}>"
