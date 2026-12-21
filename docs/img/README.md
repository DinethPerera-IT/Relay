# Screenshots to add

The main README has a commented-out image line for each of these. Add the PNG here, then remove the `<!--` `-->`
around its line.

**Before saving any screenshot, crop or blur:** Discord server, channel and user IDs (the browser address bar, or
"Copy ID" menus), anyone else's name or avatar, the Tailscale hostname or MagicDNS URL, IP addresses, the
dashboard's address bar, OpenRouter key names or partial keys, and any terminal line showing a token. Run
`scripts/history-scan.py .` after committing: it can't read images, so the cropping is up to me.

| File | What to capture |
|---|---|
| `discord-pr.png` | `#code`: my request and Hermes's reply with the PR link, `num_turns` and `total_cost_usd`. Crop to the message area |
| `github-pr.png` | The PR Claude Code opened: `claude/*` branch, What / Why / How tested / Left to do, noreply author, no co-author line |
| `push-rejected.png` | Terminal: a push to `main` with the bot's token, rejected with "Changes must be made through a pull request" |
| `auto-routing.png` | `#auto`: two or three messages showing the route line (`→ Sonnet: code review`, `→ DeepSeek: research`) |
| `ai-digest.png` | One morning's digest in `#ai-digest`, with the availability tags (`free tier`, `✅ available in NZ`) |
| `homelab-qa.png` | A homelab question in `#homelab` or `#auto` answered with numbers from homelab-mcp |
| `dashboard.png` | The Hermes dashboard (sessions or cron page). Crop the address bar completely |
