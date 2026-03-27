# Slack Multi-Agent Platform (LangGraph)

A modular, multi-agent orchestration system built on **LangGraph** that connects to **Slack** via Socket Mode. Designed as a learning platform for exploring agent architectures — you control the context, the agents, and the permissions.

## Architecture Overview

```
Slack (Socket Mode)
    │
    ▼
┌─────────────────────────────┐
│   Supervisor Agent          │  ← Routes messages to specialist agents
│   (LangGraph StateGraph)    │
├─────────────────────────────┤
│  ┌───────┐ ┌───────┐ ┌───────┐
│  │Research│ │Writer │ │Coder  │  ← Specialist agents (add your own!)
│  │ Agent  │ │ Agent │ │ Agent │
│  └───────┘ └───────┘ └───────┘
├─────────────────────────────┤
│   Tools Layer (MCP-ready)   │  ← Each agent has scoped tools
├─────────────────────────────┤
│   Permissions & Governance  │  ← Human-in-the-loop, audit log
└─────────────────────────────┘
```

### Key Design Decisions

- **No permissions by default** — All agents start read-only. You grant capabilities explicitly.
- **Supervisor pattern** — A single supervisor agent inspects each message and delegates to the right specialist.
- **Hot-swappable agents** — Add/remove agents via `agents.yaml` config without code changes.
- **Human-in-the-loop** — LangGraph checkpoints let you require approval before any agent action.
- **Audit logging** — Every agent invocation is logged with input, output, and routing decision.

## Prerequisites

- Python 3.11+
- A Slack workspace where you have admin rights
- An OpenAI API key (default) or Anthropic API key (configurable)

## Quick Start

### 1. Clone & Install

```bash
git clone https://github.com/YOUR_USERNAME/slack-agent-platform.git
cd slack-agent-platform
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Create Your Slack App

See [docs/SLACK_SETUP.md](docs/SLACK_SETUP.md) for the full walkthrough. The short version:

1. Go to [api.slack.com/apps](https://api.slack.com/apps) → **Create New App** → **From scratch**
2. Name it (e.g., "Agent Platform") and select your workspace
3. Enable **Socket Mode** (Settings → Socket Mode → toggle on) and generate an **App-Level Token** with `connections:write` scope
4. Under **OAuth & Permissions**, add these Bot Token Scopes:
   - `app_mentions:read` — React to @mentions
   - `chat:write` — Send messages
   - `channels:history` — Read channel messages
   - `im:history` — Read DMs
   - `im:write` — Send DMs
5. Under **Event Subscriptions**, enable and subscribe to:
   - `app_mention`
   - `message.im`
6. Install the app to your workspace and copy the **Bot User OAuth Token**

### 3. Configure Environment

```bash
cp .env.example .env
```

Edit `.env` with your tokens:

```
SLACK_BOT_TOKEN=xoxb-your-bot-token
SLACK_APP_TOKEN=xapp-your-app-level-token
OPENAI_API_KEY=sk-your-openai-key
# ANTHROPIC_API_KEY=sk-ant-your-key  # uncomment to use Claude
# MODEL_PROVIDER=anthropic             # default: openai
# MODEL_NAME=claude-sonnet-4-20250514         # default: gpt-4o
```

### 4. Run

```bash
python -m src.main
```

Mention your bot in any channel it's been invited to, or DM it directly.

## Project Structure

```
slack-agent-platform/
├── src/
│   ├── main.py                 # Entry point — Slack socket mode listener
│   ├── graph.py                # LangGraph supervisor graph construction
│   ├── state.py                # Shared agent state schema
│   ├── supervisor.py           # Supervisor routing logic
│   ├── permissions.py          # Permission checking & governance
│   ├── agents/
│   │   ├── base.py             # Base agent class
│   │   ├── research_agent.py   # Web research specialist
│   │   ├── writer_agent.py     # Content writing specialist
│   │   └── coder_agent.py      # Code generation specialist
│   ├── tools/
│   │   ├── registry.py         # Tool registration & scoping
│   │   └── builtin.py          # Built-in tools (search, calculate, etc.)
│   └── config/
│       ├── agents.yaml         # Agent definitions (hot-swappable)
│       └── permissions.yaml    # Permission matrix
├── tests/
│   └── test_graph.py           # Graph construction & routing tests
├── docs/
│   ├── SLACK_SETUP.md          # Detailed Slack app creation guide
│   ├── ADDING_AGENTS.md        # How to create new specialist agents
│   ├── ARCHITECTURE.md         # Deep-dive on design decisions
│   └── GITHUB_SETUP.md         # How to push to your own repo
├── .env.example                # Template for secrets
├── .gitignore
├── requirements.txt
└── README.md
```

## Configuration

### Agents (`src/config/agents.yaml`)

Define which agents are available and what they can do:

```yaml
agents:
  - name: research
    description: "Finds information and summarizes topics"
    enabled: true
    model: gpt-4o  # override per-agent
    tools: [web_search]
    
  - name: writer
    description: "Writes and edits content"
    enabled: true
    tools: []
    
  - name: coder
    description: "Generates and explains code"
    enabled: false  # disabled by default
    tools: [code_execute]
```

### Permissions (`src/config/permissions.yaml`)

Control what agents are allowed to do:

```yaml
defaults:
  can_send_messages: true
  can_read_channels: false
  can_modify_files: false
  requires_approval: true  # human-in-the-loop by default

overrides:
  research:
    can_read_channels: true
  coder:
    can_modify_files: false  # even when enabled, no file writes
```

## Adding a New Agent

See [docs/ADDING_AGENTS.md](docs/ADDING_AGENTS.md) for the full guide. Quick version:

1. Create `src/agents/my_agent.py`:

```python
from src.agents.base import BaseAgent

class MyAgent(BaseAgent):
    name = "my_agent"
    description = "Does something specific"
    system_prompt = "You are a specialist in..."
    
    async def process(self, message: str, context: dict) -> str:
        return await self.call_model(message, context)
```

2. Add to `src/config/agents.yaml`:

```yaml
  - name: my_agent
    description: "Does something specific"
    enabled: true
    tools: []
```

3. Restart the bot. The supervisor will automatically route relevant messages to it.

## Development

```bash
# Run tests
pytest tests/ -v

# Run with debug logging
LOG_LEVEL=DEBUG python -m src.main

# Dry-run (no Slack connection, processes stdin)
python -m src.main --dry-run
```

## License

MIT — use this however you want for learning and building.
