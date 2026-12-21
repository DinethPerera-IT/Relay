# Threat model

What I'm protecting, from what, what stops it, and what doesn't. The leftover risks are written down on purpose: a
setup whose limits I can explain is safer than one I only think is safe.

## What I'm protecting

| Asset | Why it matters |
|---|---|
| The homelab host and its other services | Pi-hole, Grafana, Portainer, a deliberately vulnerable practice app for uni. A foothold on the host is the worst case |
| Secrets in the container's environment | Discord bot token, OpenRouter keys (real money), MCP token, Claude setup-token, GitHub token |
| My GitHub repos, especially `main` | Code I publish; a bad push or merge reaches other people |
| My OpenRouter balance | An agent in a loop can spend fast |
| My memory, notes and skills | They steer how the agent behaves from the next session on |

## Who or what could attack

1. **Prompt injection.** Web pages (research, AI digest), repo contents, issues and command output can carry
   instructions. The models read them, so they can be tricked.
2. **A misbehaving model.** No attacker needed: a model that misreads a rule, loops, or "helpfully" works around a
   block (Phase 8 had real examples of both).
3. **Someone else on Discord.** A stranger in the server or in the bot's DMs.
4. **Supply chain.** npm packages, the Hermes image, plugins, the gh binary.
5. **Me.** A permanent approval clicked by mistake, a root `docker exec`, a secret pasted in the wrong place. All three
   happened during the build.

## Controls

| Threat | Control | Where it's enforced |
|---|---|---|
| Escape to the host | Container as UID 10000, `no-new-privileges`, no Docker socket, no sudo, no `--privileged`, no host network, 3 GB / 1 CPU / 256 pids | Docker, kernel |
| Reaching other services | nftables table `homelab_isolation`: input from the Hermes bridges dropped, forward to other container bridges dropped, homelab-mcp may reach Prometheus only | Host firewall |
| Strangers on Discord | Private server, `DISCORD_ALLOWED_USERS` = my user ID only, channel allowlist; fails closed (no list = nobody) | Hermes gateway |
| Claude Code doing too much | Root-owned managed settings with `allowManagedPermissionRulesOnly`: allowlist only, no web, no installs, no `env`/`/proc`/`.env`, `git push` only to `claude/*`. Nothing that drives Claude Code can widen it (`--allowedTools` is ignored) | Claude Code policy file |
| Code reaching `main` | Fine-grained token for chosen repos only (Contents + Pull requests); ruleset on `main`: PR only, no force push, no deletion, no bypass, not even for admins | GitHub |
| Shell injection via the task text | Task passed only in a **quoted heredoc** (`<<'TASK'`), never in `-p "…"`, `$( )` or backticks; the shell expands nothing | Front-desk prompt + Hermes deny globs |
| Front desk running commands itself | 41 deny globs on its own terminal (installs, interpreters, `curl`, `env`, `/proc/*/environ`, `.env`, `git push`, `git config`, non-print `claude`…), smart approvals with a Haiku guardian, no `file`/`memory`/web tools | Hermes approvals |
| Agent changing its own rules | Coding rules mounted read-only; skills need my approval; memory and skills snapshotted nightly to a git repo the agent can't reach | Mount flags, Hermes gates, host cron |
| Runaway spend | OpenRouter key capped at US$10; Sonnet on its own key at US$1/day; turn and delegation limits lowered (50 turns, 30 child iterations, 3 children); Claude Code runs on a flat subscription with `--max-turns 30` | OpenRouter, Hermes config |
| Secrets leaking into git or chat | Secrets only in git-ignored `.env` files, set with hidden-input scripts; `history-scan.py` checks every commit before a repo goes public | Scripts, my process |
| Supply chain | Base image pinned by tag **and** digest; Claude Code and gh pinned, gh checked against its sha256; npm install scripts blocked except Claude Code's own; plugin pinned to a reviewed commit; `allow_lazy_installs: false` | Dockerfile, Hermes config |

## Leftover risks (option A)

I chose **option A**: Claude Code runs inside the Hermes container. It was quicker to build and good enough for repos
I wrote myself. What it leaves:

1. **Shared UID 10000.** The gateway, every profile's terminal and Claude Code are the same Linux user, so any of them
   can read `/proc/<gateway>/environ` and see **every** secret. Tested: readable. Managed settings and deny rules make
   it hard to do by accident; they are not a boundary. Tests that Claude Code runs (repo code) run as that user too.
2. **No command allowlist in Hermes.** Hermes v0.23.2 has no "only these commands" setting for its terminal
   (`command_allowlist` means "dangerous patterns that skip approval"). My deny globs are a blocklist: a command
   that isn't on it can run. Faking an allowlist with negated globs broke every heredoc task.
3. **Hermes's own terminal isn't covered by Claude Code's managed settings.** A front-desk model that goes wrong could
   run commands directly. What's left in the way: the deny globs, the Haiku guardian and, for `main`, GitHub's ruleset.
4. **Custom secret names pass Hermes's terminal filter.** It strips the secrets it knows by name, but
   `OPENROUTER_SONNET_API_KEY` and `HOMELAB_MCP_TOKEN` reach terminal commands in every profile with a terminal.
5. **Print mode is enforced by rules, not by absence.** tmux is still in the image (Hermes's own code uses it).
6. **Backups contain agent state.** If the `/login` fallback were ever used, Claude's credentials file would land in
   `data/` and in the nightly backups, which would then need encrypting before going off-site.

## Option B: `claude-box` (roadmap Phase 9)

Move Claude Code into **its own container** holding only `CLAUDE_CODE_OAUTH_TOKEN`, `GH_CODE_TOKEN` and the
workspace, on an internal network with Hermes. The `code` profile reaches it through Hermes's SSH terminal backend.
Same managed settings and read-only coding rules; no Docker socket; no mounts beyond its workspace. That removes risk 1
(the box can't see Hermes's secrets) and shrinks risk 3.

**Triggers: build option B before any of these happen:**

- a repo I didn't write is added to the GitHub token;
- other people's issues or PRs become input to `#code` tasks;
- dependency installs are allowed without my manual approval.

## If something goes wrong

Rotate every secret together ([secrets-rotation.md](secrets-rotation.md)), check the gateway and `agent.log` for what
ran, and look at the nightly snapshots (`git log -p` in the agent-history repo) for memory or skill changes.
