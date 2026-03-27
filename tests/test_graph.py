"""
Tests for graph construction, supervisor routing, and permissions.

Run with: pytest tests/ -v
"""

import pytest
import yaml
from pathlib import Path
from unittest.mock import AsyncMock, patch, MagicMock

from src.permissions import PermissionManager, PermissionDenied, RateLimitExceeded
from src.tools.registry import ToolRegistry
from src.tools.builtin import BUILTIN_TOOLS, echo, calculate
from src.state import GraphState, AgentAction


# ─── Tool Registry Tests ────────────────────────────────────────────


class TestToolRegistry:
    def test_register_and_retrieve(self):
        registry = ToolRegistry()
        registry.register(echo)
        assert registry.get("echo") is echo

    def test_get_unknown_tool(self):
        registry = ToolRegistry()
        assert registry.get("nonexistent") is None

    def test_register_many(self):
        registry = ToolRegistry()
        registry.register_many(BUILTIN_TOOLS)
        assert len(registry.available_tools) == len(BUILTIN_TOOLS)

    def test_get_tools_for_agent(self):
        registry = ToolRegistry()
        registry.register_many(BUILTIN_TOOLS)
        tools = registry.get_tools_for_agent(["echo", "calculate"])
        assert len(tools) == 2
        names = {t.name for t in tools}
        assert names == {"echo", "calculate"}

    def test_get_tools_skips_unknown(self):
        registry = ToolRegistry()
        registry.register(echo)
        tools = registry.get_tools_for_agent(["echo", "nonexistent"])
        assert len(tools) == 1


# ─── Permission Manager Tests ───────────────────────────────────────


class TestPermissionManager:
    @pytest.fixture
    def pm(self, tmp_path):
        config = {
            "defaults": {
                "can_send_messages": True,
                "can_execute_code": False,
                "requires_approval": True,
                "rate_limit_per_minute": 5,
                "max_response_length": 2000,
            },
            "overrides": {
                "research": {
                    "requires_approval": False,
                },
                "coder": {
                    "can_execute_code": False,
                },
            },
        }
        config_path = tmp_path / "permissions.yaml"
        config_path.write_text(yaml.dump(config))
        return PermissionManager(config_path=config_path)

    def test_default_permission(self, pm):
        assert pm.get_permission("research", "can_send_messages") is True

    def test_override_permission(self, pm):
        assert pm.get_permission("research", "requires_approval") is False

    def test_check_allowed(self, pm):
        assert pm.check("research", "can_send_messages") is True

    def test_check_denied(self, pm):
        with pytest.raises(PermissionDenied):
            pm.check("coder", "can_execute_code")

    def test_requires_approval(self, pm):
        assert pm.requires_approval("coder") is True
        assert pm.requires_approval("research") is False

    def test_rate_limit(self, pm):
        for _ in range(5):
            pm.check_rate_limit("research")
        with pytest.raises(RateLimitExceeded):
            pm.check_rate_limit("research")

    def test_permissions_summary(self, pm):
        summary = pm.get_agent_permissions_summary("research")
        assert summary["can_send_messages"] is True
        assert summary["requires_approval"] is False


# ─── Built-in Tools Tests ───────────────────────────────────────────


class TestBuiltinTools:
    def test_echo(self):
        result = echo.invoke("hello")
        assert result == "Echo: hello"

    def test_calculate_basic(self):
        result = calculate.invoke("2 + 3 * 4")
        assert result == "14"

    def test_calculate_rejects_dangerous(self):
        result = calculate.invoke("__import__('os').system('ls')")
        assert "Error" in result or "invalid" in result.lower()


# ─── State Tests ────────────────────────────────────────────────────


class TestGraphState:
    def test_default_state(self):
        state = GraphState()
        assert state.current_agent == "supervisor"
        assert state.turn_count == 0
        assert state.messages == []
        assert state.audit_log == []

    def test_agent_action_defaults(self):
        action = AgentAction(
            agent_name="test",
            input_summary="input",
            output_summary="output",
            routing_reason="because",
        )
        assert action.approved is True


# ─── Config Loading Tests ───────────────────────────────────────────


class TestConfigLoading:
    def test_agents_yaml_exists(self):
        config_path = Path(__file__).parent.parent / "src" / "config" / "agents.yaml"
        assert config_path.exists(), "agents.yaml not found"

    def test_agents_yaml_valid(self):
        config_path = Path(__file__).parent.parent / "src" / "config" / "agents.yaml"
        with open(config_path) as f:
            config = yaml.safe_load(f)
        assert "agents" in config
        assert len(config["agents"]) > 0

    def test_permissions_yaml_exists(self):
        config_path = Path(__file__).parent.parent / "src" / "config" / "permissions.yaml"
        assert config_path.exists(), "permissions.yaml not found"

    def test_permissions_yaml_valid(self):
        config_path = Path(__file__).parent.parent / "src" / "config" / "permissions.yaml"
        with open(config_path) as f:
            config = yaml.safe_load(f)
        assert "defaults" in config
        assert "overrides" in config


# ─── Graph Build Tests ──────────────────────────────────────────────


class TestGraphBuild:
    @patch("src.agents.base.get_chat_model")
    @patch("src.supervisor.get_chat_model")
    def test_graph_builds_without_error(self, mock_supervisor_model, mock_agent_model):
        """Verify the graph compiles without needing real API keys."""
        mock_supervisor_model.return_value = MagicMock()
        mock_agent_model.return_value = MagicMock()
        from src.graph import build_graph
        graph, metadata = build_graph()
        assert graph is not None
        assert "agents" in metadata
        assert "supervisor" in metadata
        assert len(metadata["agents"]) > 0