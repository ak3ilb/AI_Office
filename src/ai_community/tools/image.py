"""Image generation via Ollama's OpenAI-compatible images endpoint.

Uses the local image model (e.g. x/flux2-klein:4b). If Ollama or the model is
unavailable, returns a graceful error rather than pretending an image exists.
"""

from __future__ import annotations

import base64
import time
from pathlib import Path
from typing import Dict

import httpx

from .context import ToolContext


def generate_image(ctx: ToolContext, prompt: str, size: str = "1024x1024") -> Dict[str, object]:
    base_url = ctx.config.models.ollama.base_url.rstrip("/")
    model = ctx.config.models.models.get("image", "x/flux2-klein:4b")
    images_dir = ctx.config.office.artifacts_path / "images"
    images_dir.mkdir(parents=True, exist_ok=True)

    payload = {
        "model": model,
        "prompt": prompt,
        "size": size,
        "n": 1,
        "response_format": "b64_json",
    }
    try:
        with httpx.Client(timeout=300) as client:
            resp = client.post(f"{base_url}/v1/images/generations", json=payload)
        if resp.status_code >= 400:
            msg = f"[image gen HTTP {resp.status_code}: {resp.text[:200]}]"
            ctx.audit("image", model, msg)
            return {"error": msg, "path": ""}
        data = resp.json()
        b64 = data["data"][0]["b64_json"]
        raw = base64.b64decode(b64)
        fname = f"mockup_{int(time.time())}.png"
        out_path = images_dir / fname
        out_path.write_bytes(raw)
        rel = str(Path(ctx.config.office.artifacts_dir) / "images" / fname)
        ctx.state.generated_images.append(rel)
        ctx.audit("image", model, f"generated {rel}", approved=True)
        return {"path": rel, "prompt": prompt, "error": ""}
    except Exception as exc:  # pragma: no cover - depends on local Ollama
        msg = f"[image generation unavailable: {exc}]"
        ctx.audit("image", model, msg)
        return {"error": msg, "path": ""}
