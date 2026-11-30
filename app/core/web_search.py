"""Best-effort live web search for research; results are untrusted source material."""
from __future__ import annotations
import asyncio, html, os, re
from urllib.parse import parse_qs, quote_plus, urlparse
import aiohttp

async def search_web(query: str, limit: int = 5) -> list[dict]:
    query = query.strip()
    if not query or len(query) > 500:
        raise ValueError("Search query must contain 1 to 500 characters.")
    limit = max(1, min(int(limit), 10))
    timeout = aiohttp.ClientTimeout(total=15)
    headers = {"User-Agent":"ODYSSEUS-local-research/1.0"}
    searxng = os.getenv("ODYSSEUS_SEARXNG_URL", "").strip().rstrip("/")
    async with aiohttp.ClientSession(timeout=timeout, headers=headers) as session:
        if searxng:
            async with session.get(f"{searxng}/search", params={"q": query, "format": "json"}) as response:
                response.raise_for_status()
                data = await response.json(content_type=None)
            return [
                {"title": str(r.get("title") or "")[:300], "url": str(r.get("url") or "")[:2000],
                 "snippet": str(r.get("content") or "")[:1000]}
                for r in data.get("results", [])
                if str(r.get("url") or "").startswith(("http://", "https://")) and r.get("title")
            ][:limit]
        async with session.get("https://html.duckduckgo.com/html/", params={"q":query}) as response:
            response.raise_for_status()
            page = await response.text()
            # 202 + "anomaly" is DuckDuckGo's bot check; report it instead of "no results".
            if response.status == 202 or "anomaly-modal" in page:
                raise RuntimeError(
                    "DuckDuckGo blocked the automated search (bot check). "
                    "Set ODYSSEUS_SEARXNG_URL to a local SearXNG instance for reliable search."
                )
    # Extract result anchors without executing scripts or following page instructions.
    pattern = re.compile(r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>', re.I|re.S)
    snippets = re.compile(r'<a[^>]+class="result__snippet"[^>]*>(.*?)</a>', re.I|re.S)
    found = []
    snippet_match = list(snippets.finditer(page))
    for i, match in enumerate(pattern.finditer(page)):
        if len(found) >= limit: break
        url = _result_url(html.unescape(match.group(1)))
        title = re.sub(r"<[^>]+>", "", match.group(2))
        title = html.unescape(re.sub(r"\s+", " ", title)).strip()
        snippet = ""
        if i < len(snippet_match):
            snippet = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", snippet_match[i].group(1)))).strip()
        if url.startswith(("http://", "https://")) and title:
            found.append({"title":title[:300],"url":url[:2000],"snippet":snippet[:1000]})
    return found


def _result_url(url: str) -> str:
    """DuckDuckGo wraps result links in //duckduckgo.com/l/?uddg=<target>; return the target."""
    if url.startswith("//"):
        url = "https:" + url
    parsed = urlparse(url)
    if parsed.netloc.endswith("duckduckgo.com") and parsed.path == "/l/":
        target = parse_qs(parsed.query).get("uddg", [""])[0]
        return target
    return url
