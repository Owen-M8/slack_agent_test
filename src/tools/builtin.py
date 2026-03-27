"""
Built-in tools available to agents.

These are intentionally minimal and safe — no external API calls,
no file system access, no code execution. Expand as you grant permissions.
"""

from langchain_core.tools import tool


@tool
def echo(text: str) -> str:
    """Echo back the input text. Useful for testing tool invocation."""
    return f"Echo: {text}"


@tool
def calculate(expression: str) -> str:
    """
    Evaluate a simple math expression safely.
    Only supports basic arithmetic: +, -, *, /, **, (), and numbers.
    """
    # Whitelist safe characters only
    allowed = set("0123456789+-*/.() ")
    if not all(c in allowed for c in expression):
        return "Error: Expression contains invalid characters. Only numbers and +-*/() allowed."
    try:
        result = eval(expression, {"__builtins__": {}}, {})  # noqa: S307
        return str(result)
    except Exception as e:
        return f"Error: {e}"


@tool
def get_current_time() -> str:
    """Get the current UTC time."""
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat()


@tool
def format_as_list(items: str) -> str:
    """
    Format a comma-separated string as a numbered list.
    Input: 'item1, item2, item3'
    Output: '1. item1\\n2. item2\\n3. item3'
    """
    parts = [item.strip() for item in items.split(",") if item.strip()]
    return "\n".join(f"{i+1}. {item}" for i, item in enumerate(parts))


# Collect all built-in tools for easy registration
BUILTIN_TOOLS = [echo, calculate, get_current_time, format_as_list]
