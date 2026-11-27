"""Best-effort live web search for research; results are untrusted source material."""
from __future__ import annotations
import asyncio, html, re
from urllib.parse import quote_plus
import aiohttp

async def search_web(query: str, limit: int = 5) -> list[dict]:
    query = query.strip()
    if not query or len(query) > 500:
        raise ValueError("Search query must contain 1 to 500 characters.")
    limit = max(1, min(int(limit), 10))
    timeout = aiohttp.ClientTimeout(total=15)
    headers = {"User-Agent":"ODYSSEUS-local-research/1.0"}
    async with aiohttp.ClientSession(timeout=timeout, headers=headers) as session:
        async with session.get("https://html.duckduckgo.com/html/", params={"q":query}) as response:
            response.raise_for_status()
            page = await response.text()
    # Extract result anchors without executing scripts or following page instructions.
    pattern = re.compile(r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>', re.I|re.S)
    snippets = re.compile(r'<a[^>]+class="result__snippet"[^>]*>(.*?)</a>', re.I|re.S)
    found = []
    for i, match in enumerate(pattern.finditer(page)):
        if len(found) >= limit: break
        url = html.unescape(match.group(1))
        title = re.sub(r"<[^>]+>", "", match.group(2))
        title = html.unescape(re.sub(r"\\s+", " ", title)).strip()
        snippet_match = list(snippets.finditer(page))
        snippet = ""
        if i < len(snippet_match):
            snippet = html.unescape(re.sub(r"\\s+", " ", re.sub(r"<[^>]+>", "", snippet_match[i].group(1)))).strip()
        if url.startswith("http") and title:
            found.append({"title":title[:300],"url":url[:2000],"snippet":snippet[:1000]})
    return found
