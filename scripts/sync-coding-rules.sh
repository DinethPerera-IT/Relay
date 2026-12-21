#!/usr/bin/env bash
# Check coding-rules/ and confirm the Hermes container sees the same rules.
#
# The folder is bind-mounted read-only at /opt/coding-rules, and the image links
# /etc/claude-code/CLAUDE.md (Claude Code's managed memory) to it, so edits are live:
# nothing is copied. This script is the gate and the record:
#   1. the folder holds only plain .md files (no dirs, links, dotfiles, nothing group/world-writable)
#   2. no secrets, IPs, hostnames, Discord IDs or server-admin commands (prints file:line only, never the match)
#   3. logs a diff against the last checked version to logs/coding-rules-sync.log
#   4. the container (as hermes, UID 10000) sees the same sha256 and can't write to the mount
# Exit 0 = all good; 1 = refused (nothing logged as synced).
set -euo pipefail
cd "$(dirname "$0")/.."
DIR=coding-rules
LOG=logs/coding-rules-sync.log
LAST=logs/coding-rules.last.md
CONTAINER=hermes
mkdir -p logs
log() { printf '%s %s\n' "$(date -Is)" "$*" | tee -a "$LOG"; }
fail() { log "REFUSED: $*"; exit 1; }

# 1. Only plain rule files.
[ -f "$DIR/CLAUDE.md" ] || fail "$DIR/CLAUDE.md missing"
while IFS= read -r -d '' p; do
  case "$p" in
    "$DIR") continue ;;
    "$DIR"/.*) fail "hidden file: $p" ;;
  esac
  [ -L "$p" ] && fail "symlink: $p"
  [ -d "$p" ] && fail "subfolder: $p (rules only, flat folder)"
  [[ "$p" == *.md ]] || fail "not a .md file: $p"
  [ -n "$(find "$p" -perm /022)" ] && fail "group/world-writable: $p"
done < <(find "$DIR" -mindepth 0 -print0)

# 2. Nothing that belongs in .env, notes or server docs. Line numbers only, never the text.
PATTERNS=(
  'sk-[A-Za-z0-9_-]{16,}'              # OpenAI/OpenRouter/Anthropic-style keys
  'gh[pousr]_[A-Za-z0-9]{20,}'         # GitHub tokens
  'github_pat_[A-Za-z0-9_]{20,}'
  'xox[abpr]-[A-Za-z0-9-]{10,}'        # Slack
  '[MN][A-Za-z0-9_-]{23,}\.[A-Za-z0-9_-]{6}\.[A-Za-z0-9_-]{27,}'   # Discord bot token
  'BEGIN [A-Z ]*PRIVATE KEY'
  '(password|passwd|secret|token|api[_-]?key)[[:space:]]*[:=][[:space:]]*[^[:space:]<]{6,}'
  '\b([0-9]{1,3}\.){3}[0-9]{1,3}\b'    # IPv4
  "\\.internal\\b|\\.lan\\b|\\.home\\.arpa\\b|$(hostname -s)|tailscale|\\.ts\\.net"   # internal names, this server's own name
  '\b[0-9]{17,20}\b'                   # Discord IDs
  '(^|[[:space:]`])sudo[[:space:]]'
  '(^|[[:space:]`])docker[[:space:]]+(run|exec|compose|rm|stop)'
)
bad=0
for re in "${PATTERNS[@]}"; do
  hits=$(grep -rnoiE -- "$re" "$DIR" | cut -d: -f1,2 | sort -u || true)
  if [ -n "$hits" ]; then bad=1; log "match for a forbidden pattern at: $(echo "$hits" | tr '\n' ' ')"; fi
done
[ "$bad" = 0 ] || fail "forbidden content in $DIR (see lines above; fix them, then run again)"

# 3. Record what changed since the last check.
if [ -f "$LAST" ] && cmp -s "$LAST" "$DIR/CLAUDE.md"; then
  log "no change ($(sha256sum "$DIR/CLAUDE.md" | cut -c1-12))"
else
  prev=/dev/null; [ -f "$LAST" ] && prev="$LAST"
  log "CHANGED (diff follows in this log)"
  diff -u --label previous --label current "$prev" "$DIR/CLAUDE.md" >> "$LOG" || true
fi

# 4. What the container actually loads.
want=$(sha256sum "$DIR/CLAUDE.md" | cut -d' ' -f1)
if ! docker ps --format '{{.Names}}' | grep -qx "$CONTAINER"; then
  fail "container $CONTAINER not running; rules checked but not confirmed inside"
fi
got=$(docker exec -u hermes "$CONTAINER" sh -c 'sha256sum /etc/claude-code/CLAUDE.md 2>/dev/null | cut -d" " -f1' || true)
[ -n "$got" ] || fail "container has no /etc/claude-code/CLAUDE.md (mount or image link missing)"
[ "$got" = "$want" ] || fail "container sees a different file (host ${want:0:12}, container ${got:0:12})"
if docker exec -u hermes "$CONTAINER" sh -c 'touch /opt/coding-rules/CLAUDE.md' 2>/dev/null; then
  fail "the container can WRITE the rules mount (expected read-only)"
fi
cp -p "$DIR/CLAUDE.md" "$LAST"
log "OK: container sees ${want:0:12}, read-only"
