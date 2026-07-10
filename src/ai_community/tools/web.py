"""Web tools: search, fetch/extract, and a small same-domain crawler.

Three-tier browse escalation (Cursor-style):
  Tier 1 - httpx GET + text extraction (default, no browser)
  Tier 2 - Playwright + system Chrome (if installed)   [best effort]
  Tier 3 - CDP attach to a running Chrome (manual)      [best effort]

Optional dependencies degrade gracefully: if a library is missing the tool
reports that honestly instead of fabricating results.
"""

from __future__ import annotations

import re
from typing import Dict, List
from urllib.parse import urljoin, urlparse

from .context import ToolContext

_TEXT_MIN = 200


def web_search(ctx: ToolContext, query: str, max_results: int = 5) -> List[Dict[str, str]]:
    """Search the web via DuckDuckGo (no API key). Returns [{title, url, snippet}]."""
    results: List[Dict[str, str]] = []
    try:
        from duckduckgo_search import DDGS  # type: ignore

        with DDGS() as ddgs:
            for r in ddgs.text(query, max_results=max_results):
                results.append(
                    {
                        "title": r.get("title", ""),
                        "url": r.get("href", r.get("url", "")),
                        "snippet": r.get("body", ""),
                    }
                )
    except ImportError:
        ctx.audit("web_search", query, "duckduckgo-search not installed")
        return [{"title": "", "url": "", "snippet": "[web search unavailable: pip install duckduckgo-search]"}]
    except Exception as exc:  # pragma: no cover - network dependent
        ctx.audit("web_search", query, f"error: {exc}")
        return [{"title": "", "url": "", "snippet": f"[web search error: {exc}]"}]

    for r in results:
        if r["url"]:
            ctx.state.add_source(r["url"], r.get("title", ""))
    ctx.audit("web_search", query, f"{len(results)} results")
    return results


def _extract_text(html: str) -> str:
    try:
        import trafilatura  # type: ignore

        extracted = trafilatura.extract(html) or ""
        if extracted:
            return extracted
    except ImportError:
        pass
    # Naive fallback: strip tags.
    text = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", html)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _fetch_httpx(url: str, timeout: int) -> Dict[str, object]:
    import httpx

    with httpx.Client(follow_redirects=True, timeout=timeout, headers={"User-Agent": "ai-office/0.1"}) as client:
        resp = client.get(url)
        return {"status": resp.status_code, "html": resp.text}


def browse(ctx: ToolContext, url: str, goal: str = "") -> Dict[str, object]:
    """Fetch a URL and extract readable text, escalating tiers on failure."""
    timeout = int(ctx.config.models.browser.get("timeout_seconds", 30))
    tier_used = 1
    text = ""
    error = ""

    # Tier 1: httpx
    try:
        res = _fetch_httpx(url, timeout)
        status = int(res["status"])  # type: ignore[arg-type]
        if status < 400:
            text = _extract_text(str(res["html"]))
        else:
            error = f"HTTP {status}"
    except Exception as exc:  # pragma: no cover - network dependent
        error = str(exc)

    needs_escalation = (not text) or len(text) < _TEXT_MIN or bool(error)
    if needs_escalation and ctx.config.models.browser.get("tier2_enabled", True):
        service_url = str(ctx.config.models.browser.get("service_url", "") or "").strip()
        if service_url:
            tier2 = _browse_remote_service(service_url, url, timeout)
        else:
            tier2 = _browse_playwright(url, timeout)
        if tier2.get("text"):
            text = str(tier2["text"])
            tier_used = 2
            error = ""
        elif tier2.get("error"):
            error = error or str(tier2["error"])

    if text:
        ctx.state.add_source(url, goal)
    ctx.audit("browse", url, f"tier={tier_used}, {len(text)} chars")
    return {"url": url, "text": text[:20000], "tier_used": tier_used, "error": error}


def _browse_remote_service(service_url: str, url: str, timeout: int) -> Dict[str, object]:
    """Tier 2 via the dedicated browser container HTTP API."""
    import httpx

    endpoint = f"{service_url.rstrip('/')}/browse"
    try:
        with httpx.Client(timeout=timeout + 10) as client:
            resp = client.post(endpoint, json={"url": url, "timeout_seconds": timeout})
        if resp.status_code >= 400:
            return {"error": f"browser service HTTP {resp.status_code}: {resp.text[:200]}"}
        data = resp.json()
        html = str(data.get("html", ""))
        text = str(data.get("text", "")) or _extract_text(html)
        if text:
            return {"text": text}
        return {"error": str(data.get("error") or "browser service returned empty text")}
    except Exception as exc:  # pragma: no cover - network dependent
        return {"error": f"browser service failed: {exc}"}


def _browse_playwright(url: str, timeout: int) -> Dict[str, object]:
    try:
        from playwright.sync_api import sync_playwright  # type: ignore
    except ImportError:
        return {"error": "playwright not installed"}
    try:  # pragma: no cover - requires browser
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome", headless=True)
            page = browser.new_page()
            page.goto(url, timeout=timeout * 1000, wait_until="networkidle")
            html = page.content()
            browser.close()
        return {"text": _extract_text(html)}
    except Exception as exc:  # pragma: no cover
        return {"error": f"playwright failed: {exc}"}


def crawl(ctx: ToolContext, url: str, max_pages: int = 5) -> List[Dict[str, object]]:
    """Breadth-first, same-domain crawl. Best-effort; respects a page cap."""
    max_depth = int(ctx.config.models.web.get("max_crawl_depth", 2))
    domain = urlparse(url).netloc
    seen = set()
    queue = [(url, 0)]
    pages: List[Dict[str, object]] = []

    while queue and len(pages) < max_pages:
        current, depth = queue.pop(0)
        if current in seen or depth > max_depth:
            continue
        seen.add(current)
        result = browse(ctx, current)
        pages.append(result)
        if depth < max_depth:
            try:
                res = _fetch_httpx(current, int(ctx.config.models.browser.get("timeout_seconds", 30)))
                for m in re.findall(r'href=["\']([^"\']+)["\']', str(res["html"]))[:20]:
                    nxt = urljoin(current, m)
                    if urlparse(nxt).netloc == domain and nxt not in seen:
                        queue.append((nxt, depth + 1))
            except Exception:  # pragma: no cover - network dependent
                pass

    ctx.audit("crawl", url, f"{len(pages)} pages")
    return pages
