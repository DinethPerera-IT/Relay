# Runbook: rotate secrets

## When

- Any sign that a shell in the container read secrets (an odd command in a log, a denial you didn't expect).
- A token was shown somewhere: pasted into a chat, printed in a terminal, committed, screenshotted.
- Once a year anyway: the Claude setup-token expires after a year.

**Rotate all of them together.** The gateway, every profile's terminal and Claude Code run as the same user
(UID 10000), so anything that can read one secret can read `/proc/<gateway>/environ` and see all of them
([threat-model.md](threat-model.md)). One leak means every secret is leaked.

## How

Every secret goes in through a helper script with hidden input, so it never appears on screen, in `argv` or in shell
history:

- `scripts/set-secret.sh VAR_NAME`: the main `.env` (git-ignored, mode 600).
- `scripts/set-profile-secret.sh PROFILE VAR_NAME`: a profile's own `.env` inside the container (secondary profiles
  read their secrets only from their own `.env`).

After each change, recreate the container. `restart` keeps the old environment; only a recreate reads `.env` again:

```bash
docker compose up -d --force-recreate hermes   # only hermes; Discord is offline for about a minute
```

Old values stay in older `data/` backups until those age out. Rotating makes them useless.

| Secret | Where it lives | Rotate | Check |
|---|---|---|---|
| Discord bot token | `.env` `DISCORD_BOT_TOKEN` | Discord Developer Portal → the bot's application → Bot → Reset Token; `scripts/set-secret.sh DISCORD_BOT_TOKEN` | gateway log: `✓ discord connected` after the recreate |
| OpenRouter keys | `.env` `OPENROUTER_API_KEY` and `OPENROUTER_SONNET_API_KEY`; copies in the `auto` and `code` profile `.env` files | openrouter.ai → Keys → create a new key with the same credit limit; `scripts/set-secret.sh OPENROUTER_API_KEY`, `scripts/set-profile-secret.sh auto OPENROUTER_API_KEY`, `scripts/set-profile-secret.sh code OPENROUTER_API_KEY`; same for the Sonnet key wherever it is set; then delete the old keys on OpenRouter | a message in #hermes, #auto and #code gets an answer |
| MCP token | `.env` `HOMELAB_MCP_TOKEN`, the `auto` profile `.env`, and homelab-mcp's own `.env` | `openssl rand -hex 32` (at least 32 characters), paste into `scripts/set-secret.sh HOMELAB_MCP_TOKEN`, `scripts/set-profile-secret.sh auto HOMELAB_MCP_TOKEN` and homelab-mcp's `.env` (see its README); `clear`; recreate homelab-mcp first, then hermes | gateway log: `MCP server 'homelab' … registered 6 tool(s)` |
| Claude setup-token | `.env` `CLAUDE_CODE_OAUTH_TOKEN` | `claude setup-token` on the host **in a wide terminal** (a wrapped token gets cut at the line break), finish the login in a browser; `scripts/set-secret.sh CLAUDE_CODE_OAUTH_TOKEN`; `clear`; revoke the old token if the account settings list it (otherwise it expires after a year) | `docker exec -u hermes -w /opt/data/workspace hermes /usr/local/bin/claude -p "say hi" --max-turns 1` |
| `GH_CODE_TOKEN` | `.env` `GH_CODE_TOKEN` | GitHub → Settings → Developer settings → Fine-grained tokens → the token → Regenerate (keeps repos and permissions); `scripts/set-secret.sh GH_CODE_TOKEN` | as hermes: `gh api user --jq .login` works; a push to `main` of an allowed repo is rejected by the ruleset |
| Dashboard session secret | `.env` `HERMES_DASHBOARD_BASIC_AUTH_SECRET` | `openssl rand -hex 32`; `scripts/set-secret.sh HERMES_DASHBOARD_BASIC_AUTH_SECRET`; `clear` | dashboard asks you to sign in again |
| Tavily key | `.env` `TAVILY_API_KEY` (and profile copies) | Tavily dashboard → new key; `scripts/set-secret.sh TAVILY_API_KEY`; delete the old key | a quick lookup in #hermes returns sources |

The host's own Claude Code login (`~/.claude`) is separate and unaffected: the container never mounts it.

## Checking a pasted secret without printing it

Hidden input hides mistakes too (a key pasted twice, a token cut at a line break). Check the **length** and shape,
never the value:

```bash
awk -F= '/^OPENROUTER_API_KEY=/{print length($2)}' .env   # a length only
```

If a wrapped paste was split, the second half may have run as a shell command: check `history` and delete that line
(`history -d <number>`).
