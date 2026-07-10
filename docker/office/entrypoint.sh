#!/bin/sh
# Wait for dependent services before running ai-office commands.
set -e

wait_for() {
  name="$1"
  url="$2"
  echo "Waiting for ${name} at ${url}..."
  i=0
  while [ "$i" -lt 90 ]; do
    if curl -sf "$url" >/dev/null 2>&1; then
      echo "${name} is ready."
      return 0
    fi
    i=$((i + 1))
    sleep 2
  done
  echo "ERROR: ${name} not reachable at ${url}" >&2
  exit 1
}

if [ -n "${OLLAMA_BASE_URL:-}" ]; then
  wait_for "Ollama" "${OLLAMA_BASE_URL}/api/tags"
fi

if [ -n "${BROWSER_SERVICE_URL:-}" ]; then
  wait_for "Browser" "${BROWSER_SERVICE_URL}/health"
fi

exec "$@"
