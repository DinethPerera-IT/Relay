# Relay: portfolio text

## Tagline

A sandboxed multi-agent assistant for my homelab: Discord in, reviewed pull requests out.

## Blurb (2–3 sentences)

Relay is a self-hosted AI assistant I built on my homelab server: I message it on Discord, it routes each request to
the right model through OpenRouter, and it hands coding work to Claude Code running in a locked-down container. Every
code change comes back as a pull request that I review and merge, and every phase is tested and written up, including
what went wrong and the risks I chose to leave.

## Short technical description

Relay runs the open-source Hermes Agent gateway in Docker as a non-root user (UID 10000), with no Docker socket, no
sudo and an nftables table that cuts it off from every other service on the host. Separate profiles serve each
Discord channel: a cheap Claude Haiku front desk, DeepSeek for research fan-out and the daily AI digest, Claude Sonnet
on its own capped key for hard problems, and a read-only MCP server I wrote for homelab metrics from Prometheus. In
`#code`, the front desk passes the task to Claude Code in print mode through a quoted heredoc; Claude Code is bound by
root-owned managed settings (allowlist only, no web, no installs, pushes only to `claude/*`), uses a fine-grained
GitHub token for chosen repos, and can't reach `main` because a no-bypass ruleset requires a pull request. The threat
model documents the leftover risks of sharing one container (a shared UID can read the gateway's environment) and
the triggers for moving Claude Code into its own container.

**Skills shown:** Docker hardening, Linux firewalls (nftables), secrets handling, GitHub fine-grained tokens and
rulesets, LLM model routing and cost control, MCP, prompt-injection defence, threat modelling, technical writing.
