"""
Permission checking and governance layer.

Sits between the supervisor's routing decision and actual agent execution.
Enforces the permission matrix from config/permissions.yaml.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Any

import yaml

logger = logging.getLogger(__name__)

_CONFIG_PATH = Path(__file__).parent / "config" / "permissions.yaml"


class PermissionDenied(Exception):
    """Raised when an agent attempts an action it's not allowed to perform."""

    def __init__(self, agent_name: str, permission: str):
        self.agent_name = agent_name
        self.permission = permission
        super().__init__(f"Agent '{agent_name}' denied permission: {permission}")


class RateLimitExceeded(Exception):
    """Raised when an agent exceeds its rate limit."""
    pass


class PermissionManager:
    """
    Loads the permission matrix and checks agent actions against it.

    Usage:
        pm = PermissionManager()
        pm.check(agent_name="research", permission="can_read_threads")  # OK
        pm.check(agent_name="coder", permission="can_execute_code")     # raises PermissionDenied
    """

    def __init__(self, config_path: Path | None = None):
        self._config_path = config_path or _CONFIG_PATH
        self._config: dict[str, Any] = {}
        self._invocation_log: dict[str, list[float]] = {}  # agent -> timestamps
        self.reload()

    def reload(self) -> None:
        """Reload permissions from YAML. Call after editing the config file."""
        with open(self._config_path) as f:
            self._config = yaml.safe_load(f)
        logger.info("Permissions loaded from %s", self._config_path)

    @property
    def defaults(self) -> dict[str, Any]:
        return self._config.get("defaults", {})

    @property
    def overrides(self) -> dict[str, dict[str, Any]]:
        return self._config.get("overrides", {})

    def get_permission(self, agent_name: str, permission: str) -> Any:
        """Get the effective value of a permission for an agent."""
        agent_overrides = self.overrides.get(agent_name, {})
        if permission in agent_overrides:
            return agent_overrides[permission]
        return self.defaults.get(permission, False)

    def check(self, agent_name: str, permission: str) -> bool:
        """
        Check if an agent has a specific permission.
        Raises PermissionDenied if not.
        Returns True if allowed.
        """
        value = self.get_permission(agent_name, permission)
        if not value:
            raise PermissionDenied(agent_name, permission)
        return True

    def check_rate_limit(self, agent_name: str) -> bool:
        """
        Check if the agent has exceeded its per-minute rate limit.
        Raises RateLimitExceeded if so. Records the invocation if allowed.
        """
        limit = self.get_permission(agent_name, "rate_limit_per_minute")
        if not limit:
            return True

        now = time.time()
        window_start = now - 60

        # Clean old entries and check count
        timestamps = self._invocation_log.get(agent_name, [])
        timestamps = [t for t in timestamps if t > window_start]

        if len(timestamps) >= limit:
            raise RateLimitExceeded(
                f"Agent '{agent_name}' exceeded rate limit of {limit}/min"
            )

        timestamps.append(now)
        self._invocation_log[agent_name] = timestamps
        return True

    def requires_approval(self, agent_name: str) -> bool:
        """Check if this agent requires human-in-the-loop approval."""
        return bool(self.get_permission(agent_name, "requires_approval"))

    def get_max_response_length(self, agent_name: str) -> int:
        """Get the max response length for this agent."""
        return int(self.get_permission(agent_name, "max_response_length") or 2000)

    def get_agent_permissions_summary(self, agent_name: str) -> dict[str, Any]:
        """Get a readable summary of all permissions for an agent."""
        summary = {}
        for key in self.defaults:
            summary[key] = self.get_permission(agent_name, key)
        return summary
