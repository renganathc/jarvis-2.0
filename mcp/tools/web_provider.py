import asyncio
import json
import re
from dataclasses import dataclass

import aiohttp
from yarl import URL

from .web_fetch import ACCEPT_ENCODING, FetchError, read_limited


@dataclass(frozen=True)
class Hit:
    title: str
    url: str
    snippet: str = ""


provider_slots = asyncio.Semaphore(8)


DEMO_SOURCES = (
    ("esp32 espressif gpio electronics datasheet", "ESP32 Series Datasheet",
     "https://www.espressif.com/sites/default/files/documentation/esp32_datasheet_en.pdf"),
    ("esp32 espressif gpio electronics", "ESP-IDF GPIO",
     "https://docs.espressif.com/projects/esp-idf/en/stable/esp32/api-reference/peripherals/gpio.html"),
    ("robotics motor driver drv8833 electronics datasheet", "DRV8833 Datasheet",
     "https://www.ti.com/lit/ds/symlink/drv8833.pdf"),
    ("python asyncio coding coroutine", "Python asyncio",
     "https://docs.python.org/3/library/asyncio.html"),
    ("python json coding serialization", "Python json",
     "https://docs.python.org/3/library/json.html"),
    ("javascript fetch coding browser", "MDN Fetch API",
     "https://developer.mozilla.org/en-US/docs/Web/API/Fetch_API"),
)


async def search_hits(provider: str, base_url: str, query: str, limit: int) -> list[Hit]:
    if provider == "demo":
        terms = set(re.findall(r"[a-z0-9]+", query.lower()))
        ranked = sorted(DEMO_SOURCES, key=lambda row: -len(terms.intersection(row[0].split())))
        return [Hit(title, link) for tags, title, link in ranked
                if terms.intersection(tags.split())][:limit]
    if provider != "searxng" or not base_url:
        raise FetchError("provider_not_configured")

    endpoint = URL(base_url.rstrip("/") + "/search")
    if (endpoint.scheme not in ("http", "https") or not endpoint.host
            or endpoint.raw_user is not None or endpoint.raw_password is not None):
        raise FetchError("invalid_provider_url")
    async with asyncio.timeout(6), provider_slots:
        async with aiohttp.ClientSession(
            cookie_jar=aiohttp.DummyCookieJar(), auto_decompress=False,
            headers={"Accept-Encoding": ACCEPT_ENCODING},
        ) as session:
            async with session.get(endpoint, params={"q": query, "format": "json"},
                                   allow_redirects=False) as response:
                if response.status != 200:
                    raise FetchError(f"provider_http_{response.status}")
                body = await read_limited(response, 512 * 1024)
        try:
            payload = json.loads(body)
        except (json.JSONDecodeError, UnicodeDecodeError, RecursionError) as exc:
            raise FetchError("provider_unavailable") from exc
    rows = payload.get("results") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        raise FetchError("invalid_provider_response")
    hits = {}
    for row in rows:
        if isinstance(row, dict) and isinstance(row.get("url"), str):
            url = row["url"].strip()
            if not url:
                continue
            title = row.get("title")
            snippet = row.get("content")
            hits.setdefault(url, Hit(
                title if isinstance(title, str) else "", url,
                snippet if isinstance(snippet, str) else "",
            ))
    return list(hits.values())[:limit]
