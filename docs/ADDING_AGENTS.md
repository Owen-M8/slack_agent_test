# Adding New Agents

This guide explains how to create new specialist agents and wire them into the platform. The system is designed to make this straightforward — in most cases you only need a Python file and a YAML entry.

## Quick Path (Config-Only Agent)

If your agent just needs a custom system prompt and no special logic, you don't need to write any Python:

```yaml
# src/config/agents.yaml
agents:
  - name: translator
    description: "Translates text between languages"
    enabled: true
    tools: []
    system_prompt_override: |
      You are a translation specialist. When given text, translate it to the 
      requested language. If no target language is specified, ask which language 
      the user wants. Always provide the translation directly without explanation 
      unless asked.
```

Restart the bot and the supervisor will start routing translation requests to this agent automatically.

## Full Path (Custom Agent Class)

For agents that need custom logic (multi-step processing, tool orchestration, state management), create a Python class:

### 1. Create the Agent File

```python
# src/agents/analyst_agent.py

from typing import Any
from src.agents.base import BaseAgent


class AnalystAgent(BaseAgent):
    name = "analyst"
    description = "Analyzes data, breaks down problems, and provides structured insights."
    system_prompt = """You are an analytical specialist. Your approach:
    
    1. Break the problem into components
    2. Analyze each component
    3. Synthesize findings into a clear conclusion
    
    Always show your reasoning. Use numbered steps for complex analysis.
    Format for Slack: use *bold* for key findings, bullet points for lists."""

    async def process(self, message: str, context: dict[str, Any] | None = None) -> str:
        """
        Custom processing — this example adds a structured analysis framework.
        Override this method for any agent that needs more than a single LLM call.
        """
        context = context or {}

        # Example: inject a structured prompt wrapper
        structured_message = (
            f"Analyze the following request using a structured framework:\n\n"
            f"REQUEST: {message}\n\n"
            f"Provide your analysis with: "
            f"(1) Key components, (2) Analysis of each, (3) Synthesis/conclusion."
        )

        return await super().process(structured_message, context)
```

### 2. Register the Class

Add your class to the agent class map in `src/graph.py`:

```python
from src.agents.analyst_agent import AnalystAgent

AGENT_CLASS_MAP: dict[str, type[BaseAgent]] = {
    "research": ResearchAgent,
    "writer": WriterAgent,
    "coder": CoderAgent,
    "analyst": AnalystAgent,  # ← add this
}
```

### 3. Add Config Entry

```yaml
# src/config/agents.yaml
agents:
  # ... existing agents ...
  - name: analyst
    description: "Analyzes data, breaks down problems, and provides structured insights."
    enabled: true
    tools: [calculate]
```

### 4. Set Permissions

```yaml
# src/config/permissions.yaml
overrides:
  # ... existing overrides ...
  analyst:
    requires_approval: false
    max_response_length: 3000
```

### 5. Restart

```bash
python -m src.main
```

## How the Supervisor Learns to Route

The supervisor doesn't need explicit routing rules. It reads the `description` field from each enabled agent's config and uses an LLM call to decide which agent best matches each incoming message.

This means your agent's `description` is critical for good routing:

**Good description** (specific, action-oriented):
```yaml
description: "Translates text between languages. Good for: language translation, localization, multilingual communication."
```

**Bad description** (vague, overlapping):
```yaml
description: "Helps with text tasks."  # Too vague — will compete with writer
```

Tips for writing descriptions:
- Be specific about what this agent does that others don't
- Include "Good for:" examples to help the supervisor match
- Mention the domain (e.g., "financial data", "code", "languages")
- Avoid overlap with existing agents' descriptions

## Adding Tools to an Agent

1. Create a tool in `src/tools/builtin.py` or a new file:

```python
from langchain_core.tools import tool

@tool
def word_count(text: str) -> str:
    """Count the number of words in the provided text."""
    count = len(text.split())
    return f"Word count: {count}"
```

2. Register it in `src/graph.py` (in `build_graph()`):

```python
from src.tools.my_tools import word_count
tool_registry.register(word_count)
```

3. Assign it to your agent in `agents.yaml`:

```yaml
- name: writer
  tools: [word_count]
```

## Testing Your Agent

### Dry-run mode (no Slack needed):
```bash
python -m src.main --dry-run
```

### Unit test:
```python
# tests/test_my_agent.py
import pytest
from unittest.mock import MagicMock, patch

@patch("src.agents.base.get_chat_model")
@pytest.mark.asyncio
async def test_analyst_routes_correctly(mock_model):
    mock_response = MagicMock()
    mock_response.content = "Analysis result"
    mock_model.return_value.ainvoke = AsyncMock(return_value=mock_response)
    
    from src.agents.analyst_agent import AnalystAgent
    agent = AnalystAgent()
    result = await agent.process("Break down the pros and cons of Python vs Rust")
    assert isinstance(result, str)
    assert len(result) > 0
```

## Architecture Considerations

When deciding whether to add a new agent vs. expanding an existing one:

**Add a new agent when:**
- The task requires a fundamentally different system prompt / persona
- You want separate permissions or rate limits
- The tool set is distinct from existing agents
- You want to audit/track this type of work separately

**Expand an existing agent when:**
- The task is a natural extension of what the agent already does
- You just need to add a tool (not change the approach)
- The permission model is the same
