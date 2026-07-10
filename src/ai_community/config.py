"""Configuration loading for the office.

Loads ``config/office.yaml`` and ``config/models.yaml`` into validated
pydantic models. Paths in the config are resolved relative to the project root
(the directory that contains ``config/``).
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Dict, List, Optional

import yaml
from pydantic import BaseModel, Field

from .errors import ConfigError


class SafetyConfig(BaseModel):
    strict_mode: bool = True
    block_on_lint: bool = True
    max_file_bytes: int = 2_000_000
    protected_paths: List[str] = Field(default_factory=list)


class LimitsConfig(BaseModel):
    max_review_rounds: int = 3
    max_dev_iterations: int = 5
    max_research_loops: int = 3
    task_timeout_seconds: int = 1800


class RoleConfig(BaseModel):
    contract: str
    tools: List[str] = Field(default_factory=list)


class OfficeConfig(BaseModel):
    mode: str = "plan"
    ecc_hook_profile: str = "strict"
    workspace_dir: str = "workspace"
    artifacts_dir: str = "artifacts"
    memory_dir: str = "memory"
    safety: SafetyConfig = Field(default_factory=SafetyConfig)
    limits: LimitsConfig = Field(default_factory=LimitsConfig)
    shell_allowlist: List[str] = Field(default_factory=list)
    shell_denylist: List[str] = Field(default_factory=list)
    roles: Dict[str, RoleConfig] = Field(default_factory=dict)

    # Resolved absolute paths (populated after load).
    project_root: Path = Field(default=Path("."), exclude=True)

    model_config = {"arbitrary_types_allowed": True}

    @property
    def workspace_path(self) -> Path:
        return self._resolve(self.workspace_dir)

    @property
    def artifacts_path(self) -> Path:
        return self._resolve(self.artifacts_dir)

    @property
    def memory_path(self) -> Path:
        return self._resolve(self.memory_dir)

    def _resolve(self, value: str) -> Path:
        p = Path(value)
        return p if p.is_absolute() else (self.project_root / p)


class OllamaConfig(BaseModel):
    base_url: str = "http://localhost:11434"
    request_timeout_seconds: int = 300
    keep_alive: str = "5m"


class ConcurrencyConfig(BaseModel):
    max_loaded_llms: int = 1
    parallel_agents: bool = True


class ModelsConfig(BaseModel):
    hardware_profile: Dict[str, object] = Field(default_factory=dict)
    ollama: OllamaConfig = Field(default_factory=OllamaConfig)
    models: Dict[str, str] = Field(default_factory=dict)
    role_models: Dict[str, str] = Field(default_factory=dict)
    concurrency: ConcurrencyConfig = Field(default_factory=ConcurrencyConfig)
    web: Dict[str, object] = Field(default_factory=dict)
    browser: Dict[str, object] = Field(default_factory=dict)

    def model_for_role(self, role: str) -> str:
        """Resolve an office role to a concrete Ollama model tag."""
        logical = self.role_models.get(role, "coding")
        return self.models.get(logical, logical)


def find_project_root(start: Optional[Path] = None) -> Path:
    """Walk upward from ``start`` (or CWD) to find the dir containing config/."""
    current = (start or Path.cwd()).resolve()
    for candidate in [current, *current.parents]:
        if (candidate / "config" / "office.yaml").exists():
            return candidate
    # Fall back to the package's project root (two levels above src/ai_community).
    pkg_root = Path(__file__).resolve().parents[2]
    if (pkg_root / "config" / "office.yaml").exists():
        return pkg_root
    raise ConfigError(
        "Could not locate config/office.yaml. Run from the project root or pass --project-root."
    )


def _load_yaml(path: Path) -> dict:
    if not path.exists():
        raise ConfigError(f"Missing config file: {path}")
    try:
        data = yaml.safe_load(path.read_text()) or {}
    except yaml.YAMLError as exc:  # pragma: no cover - defensive
        raise ConfigError(f"Invalid YAML in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"Expected a mapping at top level of {path}")
    return data


def _models_config_path(root: Path) -> Path:
    """Resolve which models YAML to load (native vs Docker)."""
    override = os.environ.get("AI_COMMUNITY_MODELS_FILE", "").strip()
    if override:
        candidate = Path(override)
        if not candidate.is_absolute():
            candidate = root / candidate
        return candidate
    if os.environ.get("AI_COMMUNITY_DOCKER", "").lower() in {"1", "true", "yes"}:
        docker_path = root / "config" / "models.docker.yaml"
        if docker_path.exists():
            return docker_path
    return root / "config" / "models.yaml"


def _apply_env_overrides(models: ModelsConfig) -> None:
    """Apply runtime env overrides for container networking."""
    ollama_url = os.environ.get("OLLAMA_BASE_URL", "").strip()
    if ollama_url:
        models.ollama.base_url = ollama_url.rstrip("/")

    browser_url = os.environ.get("BROWSER_SERVICE_URL", "").strip()
    if browser_url:
        models.browser["service_url"] = browser_url.rstrip("/")


def load_config(project_root: Optional[Path] = None) -> "AppConfig":
    """Load and validate the full application configuration."""
    root = project_root or find_project_root()
    office_data = _load_yaml(root / "config" / "office.yaml")
    models_data = _load_yaml(_models_config_path(root))

    office = OfficeConfig(**office_data)
    office.project_root = root
    models = ModelsConfig(**models_data)
    _apply_env_overrides(models)
    return AppConfig(office=office, models=models, project_root=root)


class AppConfig(BaseModel):
    office: OfficeConfig
    models: ModelsConfig
    project_root: Path

    model_config = {"arbitrary_types_allowed": True}
