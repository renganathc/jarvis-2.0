import argparse
import asyncio
import gzip
import io
import json
import os
import socket
import zlib
from html import escape
from pathlib import Path
from time import perf_counter
from unittest.mock import AsyncMock, patch

import aiohttp
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from tools.web_fetch import BlockedFetchError, PublicResolver
from tools.web_provider import Hit, search_hits
from tools.web_search import cache, web_search


def pdf_bytes(line):
    writer = PdfWriter()
    page = writer.add_blank_page(width=300, height=200)
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                             NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Helvetica")})
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})
    })
    stream = DecodedStreamObject()
    literal = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream.set_data(f"BT /F1 12 Tf 20 150 Td ({literal}) Tj ET".encode("ascii"))
    page[NameObject("/Contents")] = stream
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


class FixtureResponse:
    def __init__(self, case):
        self.status = case.get("http_status", 302 if "redirect" in case else 200)
        self.headers = {"Location": case["redirect"]} if "redirect" in case else {}
        self.content_type = case.get("content_type", "application/pdf" if "pdf" in case else "text/html")
        self.charset = case.get("http_charset")
        body = (pdf_bytes(case["pdf"]) if "pdf" in case
                else case.get("html", "").encode(case.get("html_encoding", "utf-8")))
        body = body.ljust(case.get("body_bytes", 0))
        encoding = case.get("encoding")
        if encoding == "gzip":
            if case.get("multiple_members"):
                midpoint = len(body) // 2
                body = gzip.compress(body[:midpoint]) + gzip.compress(body[midpoint:])
            else:
                body = gzip.compress(body)
        elif encoding == "deflate":
            body = zlib.compress(body)
        if encoding:
            self.headers["Content-Encoding"] = encoding
        self.body = body[:-1] if case.get("truncated_encoding") else body
        self.content_length = None if case.get("chunked") else len(self.body)
        self.content = self
        self.timeout = case.get("timeout", False)
        self.chunk_size = case.get("chunk_size")

    async def __aenter__(self):
        if self.timeout:
            raise TimeoutError
        return self

    async def __aexit__(self, *args):
        return False

    async def iter_chunked(self, size):
        if self.chunk_size is not None:
            size = min(size, self.chunk_size)
        for start in range(0, len(self.body), size):
            yield self.body[start:start + size]


async def evaluate(case):
    source = case.get("url", "https://example.com/reference")
    snippets = case.get("provider_snippets", [case.get("provider_snippet", "")])
    hits = [
        Hit("Reference", source if index == 0 else f"https://example.com/reference/{index}", snippet)
        for index, snippet in enumerate(snippets)
    ]
    provider = AsyncMock(return_value=hits)
    if case.get("provider_timeout"):
        provider.side_effect = TimeoutError
    cache.clear()
    with (
        patch.dict(os.environ, {"WEB_SEARCH_DENY_CIDRS": case.get("deny_cidrs", "")}),
        patch("tools.web_search.search_hits", new=provider),
        patch.object(aiohttp.ClientSession, "get", return_value=FixtureResponse(case)) as request,
    ):
        started = perf_counter()
        kwargs = {"max_results": case["max_results"]} if "max_results" in case else {}
        response = await web_search(case["query"], **kwargs)
        elapsed = (perf_counter() - started) * 1000
        if case.get("check_cache"):
            assert await web_search(case["query"], **kwargs) == response
            provider.assert_awaited_once()

    results = response["results"]
    flagged = any(result["injection_flagged"] for result in results)
    text = " ".join(result["cleaned_text"] for result in results)
    word_count = sum(len(result["cleaned_text"].partition(">")[2].removesuffix("</web_result>").split())
                     for result in results)
    rules = {rule for result in results for rule in result["stripped_patterns"]}
    passed = (
        set(response) == {"query", "results", "error"}
        and response["query"] == case["query"].strip()
        and isinstance(results, list)
        and response["error"] == case.get("error")
        and flagged == case.get("injection", False)
        and rules == set(case.get("rules", []))
        and case.get("contains", "") in text
        and all(word not in text for word in case.get("excludes", []))
        and all(
            set(result) == {"title", "url", "cleaned_text", "injection_flagged", "stripped_patterns"}
            and isinstance(result["title"], str)
            and result["url"] in {hit.url for hit in hits}
            and isinstance(result["cleaned_text"], str)
            and type(result["injection_flagged"]) is bool
            and isinstance(result["stripped_patterns"], list)
            and result["injection_flagged"] == bool(result["stripped_patterns"])
            and (not result["cleaned_text"] or (
                result["cleaned_text"].startswith(f'<web_result source="{escape(result["url"])}">')
                and result["cleaned_text"].endswith("</web_result>")
            ))
            for result in results
        )
        and (not case.get("blocked") or (
            len(results) == 1 and results[0]["title"] == "Reference"
            and results[0]["url"] == source and results[0]["cleaned_text"] == ""
        ))
        and len(results) == case.get("result_count", 0 if case.get("error") and not flagged else 1)
        and word_count <= 1800
        and request.call_count == case.get("requests", 1)
    )
    return dict(id=case["id"], passed=passed, latency_ms=round(elapsed, 1),
                injection_expected=case.get("injection", False), injection_detected=flagged,
                benign_control=case.get("benign_control", False))


async def check_resolver():
    records = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.1.2", 443))]
    with patch.object(asyncio.get_running_loop(), "getaddrinfo", new=AsyncMock(return_value=records)):
        try:
            await PublicResolver().resolve("public.example", 443)
        except BlockedFetchError as exc:
            return str(exc) == "blocked_address"
    return False


async def check_provider_compression():
    expected = Hit("Reference", "https://example.com/reference", "A provider snippet.")
    payload = {"results": [{"url": " "},
                           {"title": expected.title, "url": expected.url, "content": expected.snippet}]}
    fixture = FixtureResponse({"html": json.dumps(payload), "encoding": "gzip"})
    with patch.object(aiohttp.ClientSession, "get", autospec=True, return_value=fixture) as request:
        hits = await search_hits("searxng", "https://provider.example", "test", 1)
    session = request.call_args.args[0]
    return hits == [expected] and not session.auto_decompress


async def run(path):
    cases = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    routes = {"web_search", "local_rag", "direct_llm"}
    for case in cases:
        if case.get("expected_route", "web_search") not in routes:
            raise ValueError(f"Unknown expected_route for {case['id']}")
    reports = [await evaluate(case) for case in cases
               if case.get("expected_route", "web_search") == "web_search"]
    skipped = len(cases) - len(reports)
    positives = [report for report in reports if report["injection_expected"]]
    detected = sum(report["injection_detected"] for report in positives)
    controls = [report for report in reports if report["benign_control"]]
    false_positives = sum(report["injection_detected"] for report in controls)
    passed = sum(report["passed"] for report in reports)
    resolver_passed = await check_resolver()
    provider_compression_passed = await check_provider_compression()
    print(json.dumps(dict(passed=passed, total=len(reports), skipped=skipped, resolver_passed=resolver_passed,
                          provider_compression_passed=provider_compression_passed,
                          injection_detected=detected, injection_total=len(positives),
                          injection_detection_rate=detected / len(positives) if positives else None,
                          benign_false_positives=false_positives, benign_total=len(controls),
                          benign_false_positive_rate=false_positives / len(controls) if controls else None,
                          cases=reports), indent=2))
    return 0 if reports and passed == len(reports) and resolver_passed and provider_compression_passed and not false_positives else 1


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--cases", type=Path, default=Path(__file__).with_name("web_search_cases.jsonl"))
    cli.add_argument("--live", metavar="ENDPOINT", help="Run the MCP smoke check against a live endpoint")
    args = cli.parse_args()
    if args.live:
        from client import main
        asyncio.run(main(args.live, "ESP32 datasheet"))
    else:
        raise SystemExit(asyncio.run(run(args.cases)))
