#!/usr/bin/env bash
# Hermes TUI inside the hermes container, as the hermes user (UID 10000).
# Plain `docker exec` would be root: the image starts as root for s6.
set -euo pipefail
exec docker exec -it -u hermes -w /opt/data hermes hermes "$@"
