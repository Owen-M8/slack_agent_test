"""
Shared state schema for the multi-agent supervisor graph.

This is the single source of truth for data flowing through the graph.
Every node reads from and writes to this state. LangGraph merges updates
automatically using the annotated reducers.
"""

from __future__ import annotations

import operator
from dataclasses import dataclass, field
from typing import Annotated, Any, Literal

from langchain_core.messages import BaseMessage


@dataclass
class AgentAction:
    """Record of a single agent invocation for the audit log."""
    agent_name: str
    input_summary: str
    output_summary: str
    routing_reason: str
    approved: bool = True
    timestamp: str = ""


@dataclass
class GraphState:
    """
    Shared state passed through every node in the supervisor graph.

    Attributes:
        messages: Conversation history (append-only via operator.add).
        current_agent: Which specialist is currently active (or 'supervisor').
        next_agent: Where the supervisor wants to route next.
        user_input: The original user message that started this turn.
        final_response: The assembled response to send back to Slack.
        metadata: Slack-specific context (channel, user, thread_ts, etc.).
        audit_log: Append-only log of every agent invocation.
        turn_count: How many agent turns have occurred in this request.
        max_turns: Safety valve — abort if exceeded.
        requires_approval: Whether human-in-the-loop is enabled.
        approval_pending: Whether we're waiting for human approval.
    """
    messages: Annotated[list[BaseMessage], operator.add] = field(default_factory=list)
    current_agent: str = "supervisor"
    next_agent: str = ""
    user_input: str = ""
    final_response: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    audit_log: Annotated[list[AgentAction], operator.add] = field(default_factory=list)
    turn_count: int = 0
    max_turns: int = 5
    requires_approval: bool = True
    approval_pending: bool = False
