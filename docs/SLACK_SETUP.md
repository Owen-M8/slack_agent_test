# Slack App Setup Guide

This guide walks you through creating a Slack app, configuring it for Socket Mode, and connecting it to the agent platform. Total time: ~10 minutes.

## Step 1: Create the Slack App

1. Go to [api.slack.com/apps](https://api.slack.com/apps)
2. Click **Create New App**
3. Choose **From scratch** (not from manifest)
4. Enter a name (e.g., "Agent Platform" or "AgentBot")
5. Select your workspace
6. Click **Create App**

You'll land on the **Basic Information** page. Keep this tab open.

## Step 2: Enable Socket Mode

Socket Mode lets your bot connect to Slack via a WebSocket instead of requiring a public URL. This is ideal for local development.

1. In the left sidebar, click **Settings → Socket Mode**
2. Toggle **Enable Socket Mode** to ON
3. You'll be prompted to create an **App-Level Token**:
   - Name it something like `socket-token`
   - Add the scope: `connections:write`
   - Click **Generate**
4. **Copy the token** — it starts with `xapp-`. This is your `SLACK_APP_TOKEN`.

## Step 3: Configure Bot Permissions

1. In the left sidebar, click **Features → OAuth & Permissions**
2. Scroll to **Scopes → Bot Token Scopes**
3. Add these scopes:

| Scope | Why |
|-------|-----|
| `app_mentions:read` | React when someone @mentions the bot |
| `chat:write` | Send messages back to channels |
| `channels:history` | Read messages in public channels |
| `im:history` | Read direct messages |
| `im:write` | Send direct messages |

**Do NOT add any other scopes yet.** Start minimal — you can always add more later.

## Step 4: Subscribe to Events

1. In the left sidebar, click **Features → Event Subscriptions**
2. Toggle **Enable Events** to ON
3. Under **Subscribe to bot events**, add:

| Event | Why |
|-------|-----|
| `app_mention` | Triggers when someone @mentions the bot |
| `message.im` | Triggers on direct messages to the bot |

4. Click **Save Changes**

## Step 5: Install the App

1. In the left sidebar, click **Settings → Install App**
2. Click **Install to Workspace**
3. Review the permissions and click **Allow**
4. **Copy the Bot User OAuth Token** — it starts with `xoxb-`. This is your `SLACK_BOT_TOKEN`.

## Step 6: Configure Your Environment

Edit your `.env` file with the tokens:

```bash
SLACK_BOT_TOKEN=xoxb-your-bot-user-oauth-token
SLACK_APP_TOKEN=xapp-your-app-level-token
```

## Step 7: Invite the Bot to a Channel

1. In Slack, go to any channel
2. Type `/invite @YourBotName`
3. Or click the channel name → **Integrations** → **Add apps**

## Step 8: Test It

```bash
python -m src.main
```

You should see:
```
INFO  src.main: Building agent graph...
INFO  src.graph: Loaded 2 agents (2 enabled): ['research', 'writer']
INFO  src.main: Graph ready with 2 agents: ['research', 'writer']
INFO  src.main: Starting Slack Socket Mode connection...
```

Now @mention your bot in the channel:
```
@AgentBot what is the capital of France?
```

## Troubleshooting

### "not_authed" or "invalid_auth" error
- Double-check your `SLACK_BOT_TOKEN` starts with `xoxb-`
- Double-check your `SLACK_APP_TOKEN` starts with `xapp-`
- Make sure there are no trailing spaces or newlines in your `.env` file

### Bot doesn't respond to mentions
- Verify you subscribed to the `app_mention` event (Step 4)
- Verify the bot is invited to the channel (Step 7)
- Check the logs for routing/error messages

### Bot doesn't respond to DMs
- Verify you subscribed to the `message.im` event (Step 4)
- Verify you added the `im:history` and `im:write` scopes (Step 3)
- You may need to reinstall the app after adding scopes

### Socket mode connection drops
- This is normal during development — the handler auto-reconnects
- For production, consider running with a process manager like `supervisord`

## Security Notes

- **Never commit `.env` to git** — it's in `.gitignore` by default
- **Socket Mode tokens are sensitive** — treat them like passwords
- **Start with minimal scopes** — only add more when a feature requires it
- **The bot can only see channels it's been invited to** — it can't read channels it's not in
