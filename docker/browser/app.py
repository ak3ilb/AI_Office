"""Browser tier-2 service — headless Playwright in its own container.

The office container calls POST /browse when httpx fetch is insufficient.
This keeps Chromium out of the orchestrator image and mirrors Cursor's
browser-as-a-separate-capability pattern.
"""

from __future__ import annotations

import re
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI
from playwright.async_api import async_playwright
from pydantic import BaseModel, Field

_playwright = None
_browser = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _playwright, _browser
    _playwright = await async_playwright().start()
    _browser = await _playwright.chromium.launch(headless=True)
    yield
    if _browser:
        await _browser.close()
    if _playwright:
        await _playwright.stop()


app = FastAPI(title="AI Office Browser", version="0.1.0", lifespan=lifespan)


class BrowseRequest(BaseModel):
    url: str
    goal: str = ""
    timeout_seconds: int = Field(default=45, ge=5, le=120)


class BrowseResponse(BaseModel):
    url: str
    text: str = ""
    html: str = ""
    error: str = ""


def _extract_text(html: str) -> str:
    try:
        import trafilatura

        extracted = trafilatura.extract(html) or ""
        if extracted:
            return extracted
    except Exception:
        pass
    text = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", html)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "browser": _browser is not None}


@app.post("/browse", response_model=BrowseResponse)
async def browse(req: BrowseRequest) -> BrowseResponse:
    if _browser is None:
        return BrowseResponse(url=req.url, error="browser not ready")
    page = await _browser.new_page()
    try:
        await page.goto(
            req.url,
            timeout=req.timeout_seconds * 1000,
            wait_until="networkidle",
        )
        html = await page.content()
        text = _extract_text(html)
        return BrowseResponse(url=req.url, text=text[:20000], html=html[:500000])
    except Exception as exc:
        return BrowseResponse(url=req.url, error=str(exc))
    finally:
        await page.close()
