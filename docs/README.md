# Docs

One write-up per phase, each with **What is it · How does it work · What went wrong · How I tested it**.
They were written during the build, so paths like `~/hermes/...` are where things live on my server; in this repo
the helper scripts are under `scripts/` and the examples under `examples/`. Sanitised for publishing: no IPs,
hostnames, channel or user IDs, or secrets.

| Doc | What |
|---|---|
| [phase-1.md](phase-1.md) | Sandboxed install in Docker |
| [phase-2.md](phase-2.md) | Discord command centre |
| [phase-3.md](phase-3.md) · [benchmark.md](benchmark.md) | Models and routing, 10-question benchmark |
| [phase-4.md](phase-4.md) | Memory and knowledge |
| [phase-5.md](phase-5.md) | Sub-agents (research fan-out) |
| [phase-7.md](phase-7.md) | homelab-mcp, firewall, backups, scheduled jobs, `#auto` routing |
| [phase-8.md](phase-8.md) | Claude Code inside Hermes (`#code`), local access |
| [threat-model.md](threat-model.md) | What I protect, from what, and the leftover risks |
| [secrets-rotation.md](secrets-rotation.md) | Runbook: rotate every secret |
| [portfolio.md](portfolio.md) | Blurb, tagline and short description for my website and CV |

Phase 0 (prep: accounts, keys, spending caps) has no write-up of its own. Phase 6 (WhatsApp notifications) is parked.
