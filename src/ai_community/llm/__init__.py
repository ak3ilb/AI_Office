"""LLM backends: local Ollama client, an echo client for dry runs, and a router."""

from __future__ import annotations

from .router import LLMRouter

__all__ = ["LLMRouter"]
