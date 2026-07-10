"""Docker / env override config tests."""

from __future__ import annotations

from ai_community.config import load_config


def test_docker_models_file_env(monkeypatch, temp_project):
    monkeypatch.setenv("AI_COMMUNITY_MODELS_FILE", "config/models.docker.yaml")
    cfg = load_config(temp_project)
    assert cfg.models.ollama.base_url == "http://ollama:11434"
    assert cfg.models.browser.get("service_url") == "http://browser:8080"


def test_env_overrides_urls(monkeypatch, temp_project):
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://custom-ollama:9999")
    monkeypatch.setenv("BROWSER_SERVICE_URL", "http://custom-browser:7777")
    cfg = load_config(temp_project)
    assert cfg.models.ollama.base_url == "http://custom-ollama:9999"
    assert cfg.models.browser.get("service_url") == "http://custom-browser:7777"
