# Docker architecture

```
┌─────────────────────────────────────────────────────────────┐
│  docker compose up -d                                       │
│                                                             │
│  ┌──────────────┐    ┌──────────────┐                       │
│  │   ollama     │    │   browser    │                       │
│  │ official img │    │ custom img   │                       │
│  │ :11434       │    │ Playwright   │                       │
│  │              │    │ :8080 /browse│                       │
│  └──────▲───────┘    └──────▲───────┘                       │
│         │                   │                               │
│         │    ai-office-net (bridge)                         │
│         │                   │                               │
│  ┌──────┴───────────────────┴───────┐                       │
│  │  office (on demand, --profile cli) │                       │
│  │  ai-community-office:latest        │                       │
│  │  ai-office plan | run | execute    │                       │
│  └────────────────────────────────────┘                       │
│         │ mounts: workspace/, artifacts/, memory/           │
└─────────┼───────────────────────────────────────────────────┘
          ▼
     your Mac filesystem
```

## Images

| Dockerfile | Image tag | Purpose |
|------------|-----------|---------|
| _(official)_ `ollama/ollama` | — | LLM inference, model volume |
| `docker/browser/Dockerfile` | `ai-community-browser:latest` | Tier-2 web browse |
| `docker/office/Dockerfile` | `ai-community-office:latest` | Orchestrator CLI |

## One-shot init

```bash
docker compose --profile init run --rm model-init
```

Pulls models listed in `.env` (`OLLAMA_MODELS`) into the `ollama_data` volume.

## Environment

Set in `docker-compose.yml` for the office container:

- `OLLAMA_BASE_URL=http://ollama:11434`
- `BROWSER_SERVICE_URL=http://browser:8080`
- `AI_COMMUNITY_DOCKER=1`
- `AI_COMMUNITY_MODELS_FILE=config/models.docker.yaml`

Override in `.env` or compose overrides as needed.

## Host Ollama (optional, faster on Mac)

If you prefer native Ollama on the host for Metal acceleration:

```yaml
# docker-compose.override.yml
services:
  ollama:
    profiles: ["disabled"]
  office:
    environment:
      OLLAMA_BASE_URL: http://host.docker.internal:11434
```

Then run `brew services start ollama` on the Mac and skip the ollama container.
