# Architecture Deep-Dive

This document explains the design decisions behind the platform, how the pieces fit together, and where to look when you want to change behavior.

## System Overview

The platform follows a **supervisor pattern**: a single routing agent inspects every incoming message and delegates to the best specialist. This is a proven pattern from the LangGraph documentation and Anthropic's "Building Effective Agents" guide.

```
User Message (Slack)
       │
       ▼
┌─────────────────┐
│  Slack Listener  │  Socket Mode — no public URL needed
│  (src/main.py)   │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  GraphState      │  Shared state schema — everything flows through here
│  (src/state.py)  │
└────────┬────────┘
         │
         ▼
┌─────────────────────────────────────────────┐
│          LangGraph StateGraph               │
│  ┌───────────────────┐                      │
│  │  supervisor_node   │ ← LLM routing call  │
│  └─────────┬─────────┘                      │
│            │ conditional edge               │
│            ▼                                │
│  ┌───────────────────┐                      │
│  │   agent_node       │ ← specialist exec   │
│  └─────────┬─────────┘                      │
│            │                                │
│            ▼                                │
│          END → final_response               │
└─────────────────────────────────────────────┘
         │
         ▼
   Slack Response
```

## Why This Architecture?

### Supervisor vs. Peer-to-Peer

In a peer-to-peer architecture, agents talk to each other directly. This creates complex routing chains that are hard to debug and govern. The supervisor pattern adds one extra LLM call but gives you:

- **Clear routing decisions** in the audit log
- **Single control point** for permissions
- **Predictable execution** — always exactly 2 LLM calls (route + execute)
- **Easy addition** of new agents without changing routing logic

### LangGraph vs. Raw Orchestration

LangGraph gives us several things for free:
- **StateGraph** with typed state and annotated reducers (append-only lists, etc.)
- **Conditional edges** for routing decisions
- **Checkpointing** (not yet enabled) for human-in-the-loop approval workflows
- **Durable execution** patterns for long-running agent tasks

We use a subset of LangGraph's capabilities intentionally — you can enable more as needed.

### Socket Mode vs. HTTP

Socket Mode means:
- No need for a public URL or ngrok during development
- Automatic reconnection on network issues
- Works behind firewalls and NATs
- Slightly higher latency than HTTP mode (negligible for this use case)

For production at scale, you might switch to HTTP mode with a proper deployment. But Socket Mode is the right choice for learning and prototyping.

## Data Flow

### 1. Message Arrives

`src/main.py` receives a Slack event (mention or DM). It extracts the message text, user info, and channel info, then constructs a `GraphState`:

```python
initial_state = GraphState(
    user_input="What is the capital of France?",
    metadata={"channel": "C123", "user": "U456", "event_type": "app_mention"},
)
```

### 2. Supervisor Routes

`supervisor_node` in `src/graph.py` calls the supervisor LLM with the agent descriptions and user message. It returns a JSON decision:

```json
{"agent": "research", "reason": "Factual question about geography"}
```

This gets recorded in the audit log.

### 3. Permission Check

Before the agent executes, `agent_node` checks:
- Does this agent have `can_send_messages` permission?
- Is the agent within its rate limit?
- Does it require human approval? (If yes, pause and ask)

### 4. Agent Executes

The selected agent's `process()` method runs. For the base agent, this is a single LLM call with the agent's system prompt + the user's message. Custom agents can do anything — multi-step reasoning, tool use, RAG, etc.

### 5. Response Returns

The agent's response is written to `final_response` in the state, which `src/main.py` sends back to Slack in the same thread.

## Key Design Principles

### No Permissions by Default

Every capability starts disabled. This is deliberate — it forces you to think about what each agent should be able to do before granting access. The permission matrix in `config/permissions.yaml` is the single source of truth.

### Configuration Over Code

Agent definitions, permissions, and routing behavior are all driven by YAML config files. This means:
- Non-developers can modify agent behavior
- Changes don't require code deployment
- The config files serve as documentation of the system's current state

### Thin Model Abstraction

The `get_chat_model()` factory in `src/agents/base.py` wraps the model client in a minimal abstraction. This lets you swap between OpenAI and Anthropic (or any LangChain-compatible provider) by changing an environment variable, without touching agent code.

### Audit Everything

Every routing decision and agent execution is logged to the audit trail in `GraphState.audit_log`. This is append-only (via the `operator.add` annotation) so entries are never lost during state merges.

## Extending the Architecture

### Adding Human-in-the-Loop Checkpoints

LangGraph supports checkpointing, which lets you pause execution and wait for human approval. The `approval_pending` field in `GraphState` is the hook point. To enable full HITL:

1. Add a LangGraph `MemorySaver` or database-backed checkpointer
2. Modify `agent_node` to interrupt on `approval_pending`
3. Add a Slack reaction listener (✅/❌) that resumes the graph

### Adding Memory / Conversation History

The `messages` field in `GraphState` uses `operator.add` as its reducer, which means you can append conversation history across turns. To enable multi-turn context:

1. Store conversation history per-channel (e.g., in Redis or a database)
2. Load recent history into `GraphState.messages` before invoking the graph
3. Pass history to agents via the `context["history"]` field

### Adding MCP Tool Integration

The tool registry in `src/tools/registry.py` is designed to be extended with MCP-compatible tools. The pattern:

1. Define an MCP server connection
2. Wrap MCP tools as LangChain `BaseTool` instances
3. Register them in the tool registry
4. Assign them to agents in `agents.yaml`

### Scaling to Multiple Users

The current architecture processes one message at a time. For concurrent users:

1. The Slack event handlers already run concurrently (slack-bolt handles this)
2. Each invocation gets its own `GraphState` — no shared mutable state
3. The bottleneck is LLM API rate limits, not the orchestration framework
4. LangGraph's `StateGraph` is stateless by design — each `ainvoke()` is independent
