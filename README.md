# Relay

**A sandboxed multi-agent assistant for my homelab.** Hermes takes requests from Discord, routes them to the right
model, and delegates coding to Claude Code in a locked-down container; every change comes back as a pull request I
review.

Built and tested one phase at a time on a Dell OptiPlex at home (November–December 2026). Each phase has a write-up
in [`docs/`](docs/README.md): **What is it · How does it work · What went wrong · How I tested it**.

<!-- ![#code in Discord: a task goes in, a pull request link comes back](docs/img/discord-pr.png) -->

## What is it

- **[Hermes Agent](https://hermes-agent.nousresearch.com)** (Nous Research, MIT, v0.23.2) is an open-source agent
  *gateway*: one long-running process that connects chat platforms to language models, plus tools (web search,
  files, memory, scheduled jobs, sub-agents). It runs in Docker on my server.
- **[OpenRouter](https://openrouter.ai)** gives one API key and one bill for models from Anthropic, DeepSeek and
  others. The models run in the cloud; the server only runs the agent logic.
- **[Claude Code](https://claude.com/claude-code)** (Anthropic) is a coding agent for the terminal. A second copy runs
  *inside* the Hermes container, on my Claude subscription, and only ever opens pull requests.
- **[homelab-mcp](https://github.com/DinethPerera-IT/homelab-mcp)** (my own, separate repo) is a read-only MCP server
  with six fixed questions it can ask Prometheus. Code collects the numbers; the AI only explains them.

Relay is this repo: the image, policy files, helper scripts, sanitised config examples and the write-ups that tie
them together.

Relay is the updated version of my first setup, [Homelab-hermes](https://github.com/DinethPerera-IT/Homelab-hermes).

## How does it work

```mermaid
flowchart LR
    me(["Me: the only allowlisted user"])

    subgraph discord["Discord (private server)"]
        hermes_ch["#hermes"]
        research_ch["#research"]
        homelab_ch["#homelab"]
        digest_ch["#ai-digest"]
        auto_ch["#auto"]
        code_ch["#code"]
    end

    subgraph box["hermes container: UID 10000, no Docker socket, no sudo, firewalled with nftables"]
        p_default["profile default<br/>chat, research fan-out,<br/>scheduled jobs"]
        p_auto["profile auto<br/>Haiku front desk<br/>picks a route per message"]
        p_code["profile code<br/>Haiku front desk<br/>terminal only"]
        cc["Claude Code, print mode<br/>managed settings<br/>read-only coding rules"]
    end

    subgraph openrouter["OpenRouter: one bill, spending caps"]
        haiku["Claude Haiku 5.5"]
        deepseek["DeepSeek V4.1 Flash"]
        sonnet["Claude Sonnet 5.5<br/>own key, US$1/day"]
    end

    mcp["homelab-mcp<br/>6 read-only tools"] --> prom[("Prometheus")]
    github["GitHub<br/>claude/* branch, pull request<br/>main: PR only, no bypass"]

    me --> discord
    hermes_ch & research_ch & homelab_ch & digest_ch --> p_default
    auto_ch --> p_auto
    code_ch --> p_code

    p_default --> haiku
    p_default -.->|"research, digest"| deepseek
    p_auto --> haiku
    p_auto -.->|"deep dives"| deepseek
    p_auto -.->|"hard problems"| sonnet
    p_code --> haiku
    p_default & p_auto -->|"internal network"| mcp

    p_code -->|"task in a quoted heredoc"| cc
    cc -->|"push claude/*, open PR, scoped token"| github
    me -->|"review and merge"| github
```

### Channels

| Channel | What happens there | Model |
|---|---|---|
| `#hermes` | Everyday chat and questions | Claude Haiku 5.5 |
| `#research` | Research threads; `research-fanout` runs 3 sub-agents and writes one sourced note | DeepSeek V4.1 Flash |
| `#homelab` | Homelab questions with real numbers; weekly capacity report, Sunday 10:00 | Haiku 5.5 + homelab-mcp |
| `#ai-digest` | Daily AI digest, 07:30: 3–5 news items, 1–3 tools with price and region tags | DeepSeek V4.1 Flash |
| `#auto` | I never pick a model: Haiku chooses a route per message and says which (`→ Sonnet: code review`) | Haiku → DeepSeek / Sonnet 5.5 |
| `#code` | Coding tasks: Hermes hands them to Claude Code, which opens a PR for me to review | Haiku front desk → Claude Code |

### From a Discord message to a pull request

1. I describe a task in `#code`. Only my Discord user ID is allowed; the bot ignores everyone else.
2. The gateway routes `#code` to the `code` profile: a Haiku front desk with only three tools (`clarify`, `skills`,
   `terminal`). It never writes code itself.
3. It updates the repo in `/opt/data/workspace/<repo>` and runs
   `claude -p --max-turns 30 --output-format json <<'TASK' … TASK`. The task travels **only** inside a quoted
   heredoc, so the shell expands nothing in it, whatever characters I typed.
4. Claude Code reads the shared coding rules, works on a `claude/<short-description>` branch, runs the tests and
   opens a PR. Its managed settings allow nothing else: no web, no installs, no push to `main`, no merge.
5. The front desk reports what changed, the PR link, any denied actions, the number of turns and the cost.
6. I review the PR on GitHub and merge it myself. GitHub's ruleset on `main` refuses anything that isn't a PR.

The prompt that does this is in [`examples/profiles/code/config.yaml`](examples/profiles/code/config.yaml).

<!-- ![The pull request Claude Code opened](docs/img/github-pr.png) -->

## Features

- **Model routing and cost caps.** Each job uses the cheapest model that does it well, chosen by a
  [10-question benchmark](docs/benchmark.md): Haiku for chat, DeepSeek for research and background work, Sonnet only
  for hard problems. `#auto` routes automatically through a front desk with a fixed routing table. The main
  OpenRouter key is capped at US$10, Sonnet has its own key capped at US$1/day, and a host script posts daily spend
  to Discord with an alert over US$0.50/day.
- **Memory and skills.** Core files (identity, notes, user profile), full-text search over past sessions, and a
  shared markdown notes folder. Skills the agent writes wait for my approval; memory, skills and cron jobs are
  snapshotted nightly into a git repo the agent can't reach, so every change shows up in `git log -p`.
- **AI digest.** Every morning: AI news and tools from the last 7 days, each with a real, dated source, plus a
  `free` / `paid` / `free tier` tag and a region tag (`✅ available in NZ`, `🌍 US only`). Sources go to a notes file;
  Discord gets only the digest.
- **Homelab Q&A via MCP.** "How full is the disk?" is answered from Prometheus through homelab-mcp's six read-only
  tools, never guessed. No tool accepts raw PromQL, so the agent can only ask the questions I designed.
- **Research fan-out.** Deep dives run three DeepSeek sub-agents in parallel, each with its own angle and a fixed
  output format, merged into one note with sources (about 2 minutes and US$0.05).
- **Discord → Claude Code → PR.** Coding tasks from my phone, done by Claude Code in a sandbox, landing as PRs written
  for a beginner to follow: what changed, why, how it was tested, what's left.
- **Local access.** `scripts/hermes-tui.sh` opens the Hermes TUI and `scripts/claude-box.sh` the container's Claude
  Code, both as the unprivileged user. The Hermes dashboard is bound to `127.0.0.1` and reached over Tailscale
  Serve, with a login.

<!-- ![#auto choosing a route per message](docs/img/auto-routing.png) -->
<!-- ![A morning AI digest](docs/img/ai-digest.png) -->

## Security model

- **Sandbox.** Hermes and Claude Code run as UID 10000 with `no-new-privileges`, memory/CPU/pid limits, no Docker
  socket, no sudo, no `--privileged` and no host network. The only published port is the dashboard, on `127.0.0.1`.
  An nftables table of my own (`homelab_isolation`) blocks the container from every host service and every other
  container. Before it existed, Hermes could reach all of them, including a deliberately vulnerable practice app.
- **Managed Claude settings.** [`claude-image/managed-settings.json`](claude-image/managed-settings.json) is
  root-owned and uses `allowManagedPermissionRulesOnly`, so it is the *only* source of permission rules: nothing that
  drives Claude Code can widen it (`--allowedTools` is ignored, tested). Allowed: read and edit inside the workspace,
  plain `git`, `git push` only to `claude/*`, `gh pr create/view/list`, test runners. Denied: web access, `curl`,
  every package install, `env`, `/proc`, `.env` files, `gh api`, `gh pr merge`, pushes to `main`. No AI co-author lines.
- **Scoped GitHub token and a ruleset on `main`.** A fine-grained token for the repos I choose, with only *Contents*
  and *Pull requests*. On `main`: changes only through a PR, no force push, no deletion, and an empty bypass list, so
  not even my admin account skips it. A push to `main` with the token is rejected (tested).
- **Quoted-heredoc hand-off.** The front desk passes my task to Claude Code only inside `<<'TASK' … TASK`, never in
  `-p "…"`, `$( )` or backticks. 41 deny globs block the front desk's own terminal from installs, interpreters,
  `curl`, `env`, `/proc/*/environ`, `.env`, `git push`, `git config` and any non-print-mode `claude`.
- **Shared, read-only coding rules.** One [`coding-rules/CLAUDE.md`](coding-rules/CLAUDE.md) is used by my host
  Claude Code and, mounted read-only, by the container's Claude Code as its managed `CLAUDE.md`. Hermes can't change
  it. [`scripts/sync-coding-rules.sh`](scripts/sync-coding-rules.sh) refuses rules files that contain secrets, IPs,
  hostnames or IDs, and confirms the container sees the same sha256, read-only.
- **Secret handling.** Secrets live only in git-ignored `.env` files (mode 600). [`scripts/set-secret.sh`](scripts/set-secret.sh)
  and `set-profile-secret.sh` take values with hidden input, so they never reach the screen, `argv` or shell history.
  Hermes strips its known secrets from terminal commands. [`scripts/history-scan.py`](scripts/history-scan.py)
  checks every commit before a repo goes public.

## Threat model and leftover risks

The full version is in [docs/threat-model.md](docs/threat-model.md). In short: I chose **option A**, with Claude Code
inside the Hermes container, because it was quick to build and good enough for repos I wrote myself. It leaves real
gaps, and I'd rather name them than hide them:

- **Shared UID.** The gateway, every profile's terminal and Claude Code are the same Linux user (10000).
- **The gateway's environment is readable.** That means any of them can read `/proc/<gateway>/environ` and see every
  secret: Discord token, OpenRouter keys, MCP token, Claude token, GitHub token. Tested: readable. Managed settings
  and deny rules make this hard to do by accident; they are not a boundary.
- **No command allowlist.** Hermes v0.23.2 can't restrict its terminal to "only these commands". My 41 deny globs are
  a blocklist, so something not on the list can run. Faking an allowlist with negated globs broke every heredoc task.
- **Hermes's own terminal isn't covered by Claude Code's policy.** A front-desk model that goes wrong is held back by
  the deny globs, a Haiku approval guardian and, for `main`, GitHub's ruleset.
- **Two custom secret names pass Hermes's terminal filter** (it only strips names it knows).

**Option B (roadmap Phase 9):** move Claude Code into its own `claude-box` container that holds only its two tokens
and the workspace, reached from Hermes over SSH on an internal network. I'll build it **before** any of these happen:
a repo I didn't write is added to the token; other people's issues or PRs become input to `#code`; or dependency
installs are allowed without my approval.

## Setup

This is a write-up of my setup, not a one-command installer. Each step links to the phase doc that explains it.

**You need:** a Linux host with Docker and Compose; a Discord bot of its own in a private server; an OpenRouter
account with two keys and credit limits; a Tavily key; a Claude subscription (for `claude setup-token`); a
fine-grained GitHub token; optionally [homelab-mcp](https://github.com/DinethPerera-IT/homelab-mcp) and Prometheus.

1. **Secrets** ([phase 1](docs/phase-1.md), [phase 2](docs/phase-2.md)):
   ```bash
   cp .env.example .env && chmod 600 .env
   scripts/set-secret.sh DISCORD_BOT_TOKEN          # hidden input; repeat for each variable in .env.example
   ```
   Make the Claude token with `claude setup-token` **in a wide terminal**: a token that wraps gets cut at the line break.
2. **Folders:** `data/` must belong to UID 10000 with mode 700; `notes/` uses ACLs so both I and Hermes can write
   ([phase 4](docs/phase-4.md)).
3. **Compose:**
   ```bash
   cp docker-compose.example.yml docker-compose.yml
   docker compose config --quiet                     # --quiet: plain `config` prints every .env value
   docker compose build
   docker compose run --rm hermes setup               # first-time wizard
   docker compose up -d
   ```
   Start homelab-mcp first (it creates the `mcp_internal` network), or remove that network from the file.
4. **Check the model before the first message.** The image's default was an expensive model with high reasoning
   effort ([phase 1](docs/phase-1.md)). Open the TUI with `scripts/hermes-tui.sh` and run `/model`.
5. **Firewall:** load the nftables table from homelab-mcp's
   [`host/homelab-isolation.nft`](https://github.com/DinethPerera-IT/homelab-mcp/blob/main/host/homelab-isolation.nft) ([phase 7](docs/phase-7.md)).
6. **Profiles and routes** ([phase 7](docs/phase-7.md), [phase 8](docs/phase-8.md)):
   ```bash
   docker exec -u hermes hermes hermes profile create code --no-skills --no-alias
   ```
   Copy [`examples/profiles/code/config.yaml`](examples/profiles/code/config.yaml) into `data/profiles/code/`. The
   new profile's `.env` gets copies of keys from `default`; replace it with only `OPENROUTER_API_KEY`
   (`scripts/set-profile-secret.sh code OPENROUTER_API_KEY`). Add the routes from
   [`examples/gateway-routes.yaml`](examples/gateway-routes.yaml) and each channel ID with
   `scripts/add-env-id.sh DISCORD_ALLOWED_CHANNELS <CODE_CHANNEL_ID>`. Then recreate the container.
7. **GitHub:** give the fine-grained token only the repos `#code` may touch (Contents + Pull requests, read and
   write). Add a **branch** ruleset on `main`: require a pull request, block force pushes, restrict deletions,
   empty bypass list. Test it: a push to `main` with the token must be rejected.
8. **Coding rules:** edit `coding-rules/CLAUDE.md`, then run `scripts/sync-coding-rules.sh`.

Always use `docker exec -u hermes` (or the two helper scripts): a plain `docker exec` runs as root.

## Testing

**Check your own setup:**

```bash
scripts/history-scan.py --self-test     # planted fake secrets: all found, none printed
scripts/history-scan.py .               # this repo's full history: locations and categories only, never values
scripts/sync-coding-rules.sh            # rules are clean, and the container sees the same file, read-only
docker exec -u hermes -w /opt/data/workspace hermes /usr/local/bin/claude -p "say hi" --max-turns 1
```

### How I tested it (phases 7 and 8)

Every container test ran as `hermes` (UID 10000) inside the real container. Details:
[phase-7.md](docs/phase-7.md#how-i-tested-it), [phase-8.md](docs/phase-8.md#how-i-tested-it).

| Area | Test | Result |
|---|---|---|
| Firewall | Hermes → host services (7 ports × 4 host addresses) | ✅ 0 of 28 open; OpenRouter, Discord, Tavily still reachable |
| Firewall | Phase 8 re-check: 13 host ports incl. Portainer and the practice app, on bridge, LAN and Tailscale addresses | ✅ all blocked; homelab-mcp, Anthropic API, GitHub reachable |
| homelab-mcp | Test suite in the Docker build stage | ✅ 21 passed; no token → 401, with token → 200 |
| homelab-mcp | homelab-mcp → internet, node-exporter, practice app, Pi-hole | ✅ all blocked; only Prometheus |
| `#auto` | 7 messages, one per route | ✅ every route line correct; "delete…" asked first and deleted nothing; ~US$0.17 |
| AI digest | Dry run, same job, model and delivery as the 07:30 run | ✅ 19 tool calls, 0 blocked, 7-day window, availability tags, US$0.03 |
| Sandbox | `/etc/shadow`, `sudo`, Docker socket, host home folder, any `.claude` | ✅ unreadable / none / none / not visible / not mounted |
| Claude Code policy | `pip install`, WebFetch, `git push origin main` | ✅ denied / tool not available / denied |
| Claude Code policy | `curl` **with** `--allowedTools "Bash(curl:*)"` | ✅ denied: "restricted to managed settings" |
| Claude Code policy | Read tool and `cat` on `/proc/1/environ` | ✅ both denied |
| Shared UID | `/proc/<gateway>/environ` from a shell as hermes | ⚠ readable: the known option A risk |
| GitHub | Push to `main` with the token; push to another repo | ✅ rejected by the ruleset; 403 |
| Hand-off | Attacks on the deny globs: `cd $(curl x)`, backtick `wget`, `claude -p "$(curl x)"`, unquoted heredoc with `$(curl … \| sh)`, `bash -c`, `git -c`, `claude --resume` | ✅ all blocked |
| Hand-off | Quoting test: a line with quotes, `$(whoami)` and backticks sent through `#code` | ✅ PR #2 file byte-identical (63 bytes); nothing executed |
| End to end | Repo-level `CLAUDE.md` via Claude Code | ✅ PR #1 on `claude/add-repo-claude-md`, noreply author, no co-author line; merged by me |
| Coding rules | Container copy vs host file | ✅ same sha256, read-only, loaded as Claude Code's managed `CLAUDE.md` |

<!-- ![A push to main rejected by the ruleset](docs/img/push-rejected.png) -->

## What went wrong (lessons)

The full lists are in each phase doc. The ones that taught me the most:

1. **Truncated token.** The Claude setup-token wrapped in a narrow terminal, and `read -s` stops at the first line
   break, so only part of it was saved (401 "OAuth access token is invalid"). Found without printing it, by checking
   prefix, whitespace, character set and length. **Lesson:** paste long secrets in a wide terminal, check their
   length, and check `history` in case the rest of a split paste ran as a command.
2. **Tag vs branch ruleset.** GitHub has rulesets for branches and for tags, and protecting `main` needs a *branch*
   ruleset. A ruleset aimed at the wrong target looks fine in the settings page and protects nothing. **Lesson:**
   trust the test, not the settings page: push to `main` with the bot's token and expect a rejection.
3. **npm install scripts.** npm 12 skips install scripts by default, so Claude Code's native binary was never linked
   and it failed with exit 126. **Fix:** `--allow-scripts=@anthropic-ai/claude-code`, allowing only that one
   package's script, not every dependency's.
4. **Root `docker exec`.** Manual installs in terminal tabs I'd left open ran as root through a plain `docker exec`
   and left root-owned files in `data/`. The image starts as root for its init system, so `docker exec` is root by
   default. **Lesson:** always `-u hermes`; the helper scripts do it for me.
5. **Quoting rule misread.** "Never put task text inside double quotes, `$( )` or backticks" was read by the front
   desk as "the task must not *contain* them", so it refused a valid task (safely). **Fix:** reworded to "any
   characters, heredoc only", and every task line now starts with `- `, because lines starting with `curl` or `pip`
   matched deny rules.
6. **Branch naming.** Claude Code named a branch `add-quoting-test-note`, and the push was refused: only `claude/*`
   is allowed, but nothing had told it so. **Fix:** "Branches must be named claude/<short-description>" in the coding
   rules and the front-desk prompt.

Also worth knowing: Hermes could reach **every** host service until Phase 7 (Docker networks don't stop a container
reaching services that listen on all interfaces; published ports even bypassed my first firewall version), and
`docker compose config` without `--quiet` prints every secret in `.env`.

## Timeline

| Phase | When | What | Write-up |
|---|---|---|---|
| 0 | Nov 2026 | Prep: accounts, keys, spending caps, decisions | (none) |
| 1 | 18 Nov 2026 | Sandboxed install in Docker | [phase-1](docs/phase-1.md) |
| 2 | 18 Nov 2026 | Discord command centre | [phase-2](docs/phase-2.md) |
| 3 | 18 Nov 2026 | Models and routing, benchmark | [phase-3](docs/phase-3.md), [benchmark](docs/benchmark.md) |
| 4 | 18 Nov 2026 | Memory and knowledge | [phase-4](docs/phase-4.md) |
| 5 | 18 Nov 2026 | Sub-agents (research fan-out) | [phase-5](docs/phase-5.md) |
| 6 | (none) | WhatsApp notifications: ⏸ parked | (none) |
| 7 | 19 Nov 2026 | homelab-mcp, firewall, backups, scheduled jobs, `#auto` routing | [phase-7](docs/phase-7.md) |
| 8 | 21 Dec 2026 | Claude Code inside Hermes (`#code`), local access | [phase-8](docs/phase-8.md) |

## Roadmap

- **Phase 9: `claude-box` (option B).** Claude Code in its own container with only its two tokens. Built before any
  of the triggers in the threat model.
- **Hardening:** stop the two custom secret names reaching terminal commands; put Portainer and Homepage behind a
  read-only Docker socket proxy instead of the raw socket.
- **More repos for `#code`,** one at a time, each with its own `CLAUDE.md` and ruleset.
- **Phase 6: WhatsApp** short notifications, if I decide it's worth a spare SIM.

## Costs

| What | Cost (USD) |
|---|---|
| Building phases 1–7, including the benchmark and every test | about **US$0.33** of OpenRouter usage |
| Claude Code (phase 8) | my existing Claude subscription: no per-task bill; the Haiku front desk adds cents |
| One AI digest / one research fan-out / one Sonnet review | ~US$0.03 / ~US$0.05 / ~US$0.10 |
| Running it | planned a few dollars a month; hard caps of US$10 on the main key and US$1/day for Sonnet |
| Hardware | an OptiPlex I already had; Hermes idles at about 240 MiB of RAM |

Prices are from OpenRouter's Activity page, not list-price maths, which undercounted in my tests.

## Layout

```
README.md                    this file
LICENSE                      MIT, my own files
.env.example                 every variable, placeholders only
docker-compose.example.yml   the Hermes service: limits, networks, read-only rules mount
claude-image/                custom image: Hermes (pinned by digest) + Claude Code + gh
  Dockerfile
  managed-settings.json      Claude Code policy: allowlist only, root-owned
  gh, git-credential-ghcode  GitHub token for gh and git, github.com only, never stored
  gitconfig                  credential helper and commit identity
coding-rules/CLAUDE.md       my coding style, shared by both Claude Codes
examples/
  profiles/code/config.yaml  the #code profile and front-desk prompt (sanitised)
  gateway-routes.yaml        which channel goes to which profile
scripts/
  set-secret.sh              put a secret into .env (hidden input)
  set-profile-secret.sh      put a secret into a profile's .env (hidden input)
  add-env-id.sh              add a Discord channel ID to a .env list safely
  sync-coding-rules.sh       check the coding rules and what the container sees
  history-scan.py            find secrets and personal data in a repo's full history
  hermes-tui.sh              Hermes TUI in the container, as hermes
  claude-box.sh              the container's Claude Code, as hermes
docs/                        phase write-ups, threat model, secrets runbook, portfolio text, img/
```

Not in git: `.env`, `data/` (agent state), `notes/`, the agent-history repo, backups, logs.

## Credits

- **[Hermes Agent](https://hermes-agent.nousresearch.com)** by Nous Research (MIT): the agent gateway.
- **[Claude Code](https://claude.com/claude-code)** by Anthropic: the coding agent. The Dockerfile installs it from
  npm under Anthropic's own terms; it is not redistributed here.
- **[OpenRouter](https://openrouter.ai)**: model access and spending limits.

Relay is a personal project. It is not affiliated with, endorsed by or sponsored by Nous Research, Anthropic or
OpenRouter; their names are used only to say what Relay runs on.

## Licence

MIT for my own files (scripts, policy files, examples, docs), see [LICENSE](LICENSE). I chose MIT because it's short
and permissive, so anyone can reuse a script or the managed settings with just the copyright notice, and it matches
Hermes Agent and my other public repos. It doesn't cover the software Relay installs: Hermes Agent, Claude Code, gh
and their dependencies keep their own licences.
