FROM python:3.11-slim-bookworm

RUN apt-get update \
    && apt-get install -y --no-install-recommends git curl ripgrep \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install package first (layer cache friendly).
COPY pyproject.toml README.md AGENTS.md ./
COPY src ./src
RUN pip install --no-cache-dir -e ".[web,graph]"

# Office runtime files (contracts, rules, config).
COPY config ./config
COPY agents ./agents
COPY rules ./rules
COPY skills ./skills
COPY hooks ./hooks

# Writable dirs (also mounted as volumes in compose).
RUN mkdir -p workspace artifacts/images memory \
    && printf '# Docker workspace\n' > workspace/README.md

COPY docker/office/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

ENV PYTHONUNBUFFERED=1 \
    AI_COMMUNITY_DOCKER=1 \
    AI_COMMUNITY_MODELS_FILE=config/models.docker.yaml \
    OLLAMA_BASE_URL=http://ollama:11434 \
    BROWSER_SERVICE_URL=http://browser:8080

WORKDIR /app
ENTRYPOINT ["/entrypoint.sh"]
CMD ["ai-office", "doctor"]
