"""
Main entry point — connects the LangGraph agent graph to Slack via Socket Mode.

Supports two modes:
    1. Normal:   Connects to Slack and listens for @mentions / DMs
    2. Dry-run:  Reads from stdin, prints to stdout (for testing without Slack)

Usage:
    python -m src.main              # normal mode
    python -m src.main --dry-run    # stdin/stdout mode
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys

from dotenv import load_dotenv

load_dotenv()

# Configure logging before anything else
logging.basicConfig(
    level=getattr(logging, os.getenv("LOG_LEVEL", "INFO")),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


async def process_message(
    graph,
    user_input: str,
    metadata: dict | None = None,
) -> str:
    """
    Run a user message through the agent graph and return the response.

    This is the core function that both Slack and dry-run modes use.
    """
    from src.state import GraphState

    initial_state = GraphState(
        user_input=user_input,
        metadata=metadata or {},
        max_turns=int(os.getenv("MAX_AGENT_TURNS", "5")),
        requires_approval=os.getenv("REQUIRE_APPROVAL", "true").lower() == "true",
    )

    # Run the graph
    result = await graph.ainvoke(initial_state)

    # result is a dict-like (or GraphState) — extract final_response
    if isinstance(result, dict):
        response = result.get("final_response", "No response generated.")
    else:
        response = result.final_response or "No response generated."

    # Log the audit trail
    audit_log = result.get("audit_log", []) if isinstance(result, dict) else result.audit_log
    for entry in audit_log:
        if isinstance(entry, dict):
            logger.info("AUDIT | %s | %s → %s", entry.get("agent_name"), entry.get("input_summary", "")[:60], entry.get("output_summary", "")[:60])
        else:
            logger.info("AUDIT | %s | %s → %s", entry.agent_name, entry.input_summary[:60], entry.output_summary[:60])

    return response


def run_slack_mode(graph):
    """Connect to Slack via Socket Mode and listen for events."""
    from slack_bolt.adapter.socket_mode import SocketModeHandler
    from slack_bolt import App

    bot_token = os.getenv("SLACK_BOT_TOKEN")
    app_token = os.getenv("SLACK_APP_TOKEN")

    if not bot_token or not app_token:
        logger.error(
            "SLACK_BOT_TOKEN and SLACK_APP_TOKEN must be set. "
            "See docs/SLACK_SETUP.md for instructions."
        )
        sys.exit(1)

    app = App(token=bot_token)

    @app.event("app_mention")
    def handle_mention(event, say):
        """Handle @mentions in channels."""
        user_input = event.get("text", "")
        # Strip the bot mention from the message
        # Format is usually: <@BOT_ID> actual message
        if ">" in user_input:
            user_input = user_input.split(">", 1)[1].strip()

        metadata = {
            "channel": event.get("channel"),
            "user": event.get("user"),
            "thread_ts": event.get("thread_ts") or event.get("ts"),
            "event_type": "app_mention",
        }

        logger.info("Mention from %s in %s: %s", metadata["user"], metadata["channel"], user_input[:80])

        # Run async graph in sync context
        response = asyncio.run(process_message(graph, user_input, metadata))

        say(text=response, thread_ts=metadata["thread_ts"])

    @app.event("message")
    def handle_dm(event, say):
        """Handle direct messages."""
        # Ignore bot's own messages
        if event.get("bot_id") or event.get("subtype"):
            return

        # Only respond to DMs (channel type 'im')
        if event.get("channel_type") != "im":
            return

        user_input = event.get("text", "")
        metadata = {
            "channel": event.get("channel"),
            "user": event.get("user"),
            "thread_ts": event.get("ts"),
            "event_type": "direct_message",
        }

        logger.info("DM from %s: %s", metadata["user"], user_input[:80])

        response = asyncio.run(process_message(graph, user_input, metadata))
        say(text=response)

    logger.info("Starting Slack Socket Mode connection...")
    handler = SocketModeHandler(app, app_token)
    handler.start()


async def run_dry_run_mode(graph):
    """Read from stdin, process, print to stdout. For testing without Slack."""
    print("🤖 Slack Agent Platform — Dry Run Mode")
    print("Type a message and press Enter. Ctrl+C to exit.\n")

    while True:
        try:
            user_input = input("You: ").strip()
            if not user_input:
                continue

            response = await process_message(
                graph,
                user_input,
                metadata={"channel": "dry-run", "user": "local-user", "event_type": "dry_run"},
            )
            print(f"\nBot: {response}\n")

        except (KeyboardInterrupt, EOFError):
            print("\nGoodbye!")
            break


def main():
    parser = argparse.ArgumentParser(description="Slack Multi-Agent Platform")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run in stdin/stdout mode without connecting to Slack",
    )
    args = parser.parse_args()

    # Build the graph
    logger.info("Building agent graph...")
    from src.graph import build_graph

    compiled_graph, graph_metadata = build_graph()

    agents = graph_metadata["agents"]
    logger.info(
        "Graph ready with %d agents: %s",
        len(agents),
        list(agents.keys()),
    )

    if args.dry_run:
        asyncio.run(run_dry_run_mode(compiled_graph))
    else:
        run_slack_mode(compiled_graph)


if __name__ == "__main__":
    main()
