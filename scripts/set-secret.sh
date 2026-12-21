#!/usr/bin/env bash
# usage: scripts/set-secret.sh VAR_NAME
# Adds or replaces VAR_NAME in the repo's .env. Hidden input (read -s); the value never
# appears in argv, output or logs (printf is a bash builtin). .env stays mode 600.
# Recreate the container afterwards: env_file is only read when the container is created.
set -euo pipefail
cd "$(dirname "$0")/.."
VAR="${1:?usage: scripts/set-secret.sh VAR_NAME}"
[[ "$VAR" =~ ^[A-Z][A-Z0-9_]*$ ]] || { echo "bad variable name"; exit 1; }
[ -f .env ] || { echo "no .env here"; exit 1; }
read -rsp "Value for $VAR: " V; echo
[ -n "$V" ] || { echo "empty value, nothing changed"; exit 1; }
umask 077
TMP=$(mktemp .env.tmp.XXXXXX)
trap 'rm -f "$TMP"' EXIT
grep -v "^$VAR=" .env > "$TMP" || true
printf '%s=%s\n' "$VAR" "$V" >> "$TMP"
unset V
chmod 600 "$TMP"
mv "$TMP" .env
trap - EXIT
echo "$VAR set (value hidden). Recreate the container to load it."
