#!/usr/bin/env bash
# The container's Claude Code (subscription via CLAUDE_CODE_OAUTH_TOKEN), as the hermes user,
# in /opt/data/workspace. Absolute path: /opt/data/.local/bin (writable by hermes) is earlier
# in PATH. Same managed settings and coding rules as the #code profile.
set -euo pipefail
exec docker exec -it -u hermes -w /opt/data/workspace hermes /usr/local/bin/claude "$@"
