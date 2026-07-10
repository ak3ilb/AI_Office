#!/bin/sh
# One-shot: pull Phase A models into the ollama volume via the Ollama API.
set -e

OLLAMA_HOST="${OLLAMA_HOST:-http://ollama:11434}"
MODELS="${OLLAMA_MODELS:-qwen2.5-coder:7b qwen3:8b phi3.5:3.8b}"

echo "Waiting for Ollama at ${OLLAMA_HOST}..."
until curl -sf "${OLLAMA_HOST}/api/tags" >/dev/null; do sleep 2; done

for model in ${MODELS}; do
  echo "Pulling ${model}..."
  curl -sf "${OLLAMA_HOST}/api/pull" -d "{\"name\":\"${model}\"}" || {
    echo "WARN: failed to pull ${model}" >&2
  }
done

echo "Models on disk:"
curl -sf "${OLLAMA_HOST}/api/tags"
echo ""
