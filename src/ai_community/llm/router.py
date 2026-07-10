"""Routes each office role to its configured Ollama model.

Also decides between the real Ollama client and the offline EchoClient
(dry-run), and reports model availability for the ``doctor`` command.
"""

from __future__ import annotations

from typing import List, Optional

from ..config import AppConfig
from .ollama import EchoClient, OllamaClient


class LLMRouter:
    def __init__(self, config: AppConfig, dry_run: bool = False) -> None:
        self.config = config
        self.dry_run = dry_run
        if dry_run:
            self.client = EchoClient()
        else:
            oc = config.models.ollama
            self.client = OllamaClient(
                base_url=oc.base_url,
                timeout=oc.request_timeout_seconds,
                keep_alive=oc.keep_alive,
            )

    def available(self) -> bool:
        return self.client.available()

    def list_models(self) -> List[str]:
        return self.client.list_models()

    def model_for_role(self, role: str) -> str:
        return self.config.models.model_for_role(role)

    def complete(
        self,
        role: str,
        prompt: str,
        system: Optional[str] = None,
        json_format: bool = False,
        temperature: float = 0.2,
    ) -> str:
        model = self.model_for_role(role)
        messages = [{"role": "user", "content": prompt}]
        return self.client.chat(
            model=model,
            messages=messages,
            system=system,
            json_format=json_format,
            temperature=temperature,
        )
