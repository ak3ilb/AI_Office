"""Thin Ollama client over the native /api endpoints.

Kept dependency-light (httpx only). Provides availability checks so the CLI can
degrade to dry-run mode with a clear message instead of crashing.
"""

from __future__ import annotations

import json
from typing import List, Optional

import httpx

from ..errors import LLMError


class OllamaClient:
    def __init__(self, base_url: str, timeout: int = 300, keep_alive: str = "5m") -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.keep_alive = keep_alive

    def available(self) -> bool:
        try:
            with httpx.Client(timeout=3) as client:
                resp = client.get(f"{self.base_url}/api/tags")
            return resp.status_code == 200
        except Exception:
            return False

    def list_models(self) -> List[str]:
        try:
            with httpx.Client(timeout=5) as client:
                resp = client.get(f"{self.base_url}/api/tags")
            data = resp.json()
            return [m.get("name", "") for m in data.get("models", [])]
        except Exception:
            return []

    def chat(
        self,
        model: str,
        messages: List[dict],
        system: Optional[str] = None,
        json_format: bool = False,
        temperature: float = 0.2,
    ) -> str:
        payload = {
            "model": model,
            "messages": ([{"role": "system", "content": system}] if system else []) + messages,
            "stream": False,
            "keep_alive": self.keep_alive,
            "options": {"temperature": temperature},
        }
        if json_format:
            payload["format"] = "json"
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.post(f"{self.base_url}/api/chat", json=payload)
            if resp.status_code >= 400:
                raise LLMError(f"Ollama HTTP {resp.status_code}: {resp.text[:300]}")
            data = resp.json()
            return data.get("message", {}).get("content", "")
        except httpx.HTTPError as exc:
            raise LLMError(f"Ollama request failed: {exc}") from exc

    def ensure_model(self, model: str) -> bool:
        """Return True if the model is present locally."""
        names = self.list_models()
        return any(n == model or n.startswith(model.split(":")[0]) for n in names)


class EchoClient:
    """Offline stand-in used for --dry-run: returns deterministic stub content.

    Lets the full pipeline (hooks, tools, state, audit) be exercised without a
    running Ollama or downloaded models.
    """

    def available(self) -> bool:
        return True

    def list_models(self) -> List[str]:
        return ["<dry-run>"]

    def ensure_model(self, model: str) -> bool:
        return True

    def chat(
        self,
        model: str,
        messages: List[dict],
        system: Optional[str] = None,
        json_format: bool = False,
        temperature: float = 0.2,
    ) -> str:
        last = messages[-1]["content"] if messages else ""
        if json_format:
            return json.dumps(
                {
                    "dry_run": True,
                    "model": model,
                    "echo": last[:200],
                }
            )
        return f"[dry-run:{model}] {last[:200]}"
