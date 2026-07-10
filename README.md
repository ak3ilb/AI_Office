# AI Community — Local Multi-Agent Software Engineering Office

A virtual software-engineering "office" of specialized local LLM agents that
collaborate on tasks you assign. It mirrors how the Cursor AI agent works
(Plan/Execute modes, a coordinator that dispatches subagents, read-before-write,
verify-before-done) and layers on **ECC**-style anti-hallucination rules
(GateGuard fact-forcing, search-first, citation-based review).

Everything runs locally on [Ollama](https://ollama.com) — no cloud API costs.

## The three pillars

1. **Cursor agent structure** — Plan mode (read-only) → you approve → Execute mode
   (write allowed). A TechLead coordinator dispatches isolated subagents.
2. **ECC harness** — per-role rules, GateGuard, search-first, verification loops.
3. **Local Ollama models** — coding, research, and image models on your machine.

## The team

| Agent | Role | Writes code? |
|-------|------|--------------|
| TechLead | Coordinator: intake, plan, delegate, deliver | no |
| Architect | Design approach, file plan, contracts | no |
| Researcher | Web + codebase research (read-only) | no |
| Developer | Implement code, run commands | **yes** |
| Reviewer | Review diffs, cite line + failure mode | no |
| QA | Run tests / lints, validate acceptance | no |
| Designer | Generate UI mockups / assets | no (images) |
| Scribe | Summarize meetings into artifacts | state only |

Tool scopes are enforced in code — e.g. the Researcher and Reviewer are
*physically unable* to write files.

## Anti-hallucination (rules, not hopes)

- **read-before-write** — cannot edit a file that was not read first.
- **GateGuard** — first write/shell is denied until facts are gathered
  (importers, affected APIs, the user's instruction quoted back).
- **cite-before-claim** — research claims must map to a source in state.
- **verify-before-done** — delivery blocked unless tests actually ran.
- **citation gate** — reviewer findings without a line + failure mode are dropped.
- **audit trail** — every read/write/patch/delete/shell logged to SQLite.

## Requirements

- **Docker Desktop** (recommended) — one stack, separate images per service
- or macOS / Linux with Python 3.9+ for native dev

## Install (Docker — recommended)

Each capability runs in its **own container/image**:

| Service | Image | Role |
|---------|-------|------|
| `ollama` | `ollama/ollama:latest` | LLM inference (persistent model volume) |
| `browser` | `ai-community-browser:latest` | Playwright/Chromium for JS-heavy pages |
| `office` | `ai-community-office:latest` | Orchestrator, agents, hooks, tools |
| `model-init` | one-shot | Pulls models into the Ollama volume |

```bash
cd AI_Community
cp .env.example .env

# Build and start long-running services (Ollama + browser)
docker compose up -d --build

# Download Phase A models (~16 GB) into the ollama volume
docker compose --profile init run --rm model-init

# Health check (office is run on demand, not kept running)
docker compose --profile cli run --rm office ai-office doctor

# Run a task (workspace/ is mounted into the office container)
docker compose --profile cli run --rm office ai-office run "add a README section about setup" --auto-approve

# Or use the Makefile shortcuts
make doctor
make run TASK="fix the typo in workspace/README.md"
```

**Volumes mounted from your Mac:**
- `./workspace` → code the agents edit
- `./artifacts` → plans, research reports, screenshots
- `./memory` → SQLite state + audit trail
- `ollama_data` → downloaded models (Docker named volume)

To work on an external repo, mount it over workspace in `docker-compose.yml`:
```yaml
volumes:
  - ./projects/myapp:/app/workspace
```

### Apple Silicon note

Docker on M2 Max uses `linux/arm64` images. Ollama in Docker runs on CPU
(no Metal passthrough). For fastest inference, use native Ollama on the host
and point `OLLAMA_BASE_URL=http://host.docker.internal:11434` in compose — but
the default all-in-Docker stack is the most reliable “it just works” setup.

---

## Install (native — dev only)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[web,graph]"
brew install ollama
ollama pull qwen2.5-coder:7b && ollama pull qwen3:8b
```

### ECC rules (optional but recommended)

```bash
git submodule add https://github.com/affaan-m/ecc.git ecc
```

The office loads ECC rules from `ecc/` if present; otherwise it uses the
bundled office rules in `rules/office/`.

## Usage

```bash
# Docker
docker compose --profile cli run --rm office ai-office plan "add a /health endpoint"
docker compose --profile cli run --rm office ai-office execute --task <task_id>

# Native
ai-office plan "add a /health endpoint to the FastAPI app in workspace/"
ai-office execute --task <task_id>
ai-office run "fix the typo in workspace/README.md" --auto-approve

# Inspect what agents did
ai-office audit --task <task_id>

# Environment / model check
ai-office doctor
```

Add `--dry-run` to any command to exercise the full pipeline without Ollama
(agents echo structured stubs) — useful for testing the wiring.

## Layout

```
config/     office.yaml (modes, safety, roles), models.yaml (routing)
agents/     per-role Markdown contracts (prompt + tool scope)
rules/      office rules layered on top of ecc/rules/
skills/     workflow playbooks (deep-research, meetings)
hooks/      hook profile config
src/ai_community/
  cli.py            plan | execute | run | audit | doctor
  llm/              Ollama client + model router
  tools/            filesystem, search, shell, git, linter, web, image, sandbox, audit
  hooks/            gateguard, read-before-write, cite-before-claim, verify-before-done
  agents/           contract loader + agent factory + roles
  orchestrator/     state, coordinator, subagent dispatch, graph, nodes
  memory/           SQLite store (tasks, state, audit)
workspace/  the project the office works on (sandbox boundary)
artifacts/  plans, research reports, screenshots, generated images
```

## Safety

All file operations are sandboxed to `workspace/`. Deletes and destructive shell
commands require approval in strict mode. Protected paths (`.git`, `ecc`,
`config`, `pyproject.toml`, `AGENTS.md`) can never be deleted by agents.

See `docs`/plan for the full architecture.
