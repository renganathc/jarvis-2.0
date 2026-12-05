# Jarvis MCP web search

## Docker on Linux or WSL2

Run from the repository root with Docker Compose v2. On Windows, run these commands from a WSL2 distribution with Docker integration enabled.

```sh
export COMPOSE_DISABLE_ENV_FILE=1
export SEARXNG_SECRET="$(openssl rand -hex 32)"
docker compose -f mcp/docker-compose.yml up -d
docker compose -f mcp/docker-compose.yml logs mcp
```

After the MCP server reports startup, run the live check with the same exported variables. SearXNG stays on the Compose network and enables `html` and `json` responses. MCP binds to `0.0.0.0:8000` in its container and publishes Streamable HTTP at `http://127.0.0.1:8000/mcp` on the host.

```sh
docker compose -f mcp/docker-compose.yml exec mcp python eval_web_search.py --live http://127.0.0.1:8000/mcp
docker compose -f mcp/docker-compose.yml down
```

## Local Python

Use Python 3.12 or newer and install `mcp/requirements.txt` into your active environment. Set `SEARXNG_URL` to the base URL of an operator-controlled SearXNG instance with JSON enabled. Search queries go to that instance and can be forwarded to its upstream engines.

```sh
python -m pip install -r mcp/requirements.txt
export SEARXNG_URL=http://127.0.0.1:8080
python mcp/server.py
```

Locally, `MCP_HOST` and `MCP_PORT` default to `127.0.0.1` and `8000`. Set `WEB_SEARCH_PROVIDER=demo` for curated ESP32, DRV8833, Python, and JavaScript lookups. Fetching those pages still requires network access.

## MCP contract

`web_search` takes a trimmed string `query` of 1–300 characters and an optional integer `max_results` from 1 to 5, defaulting to 5.

```json
{"query":"ESP32 datasheet","max_results":5}
```

```json
{
  "query": "ESP32 datasheet",
  "results": [
    {
      "title": "ESP32 Series Datasheet",
      "url": "https://www.espressif.com/sites/default/files/documentation/esp32_datasheet_en.pdf",
      "cleaned_text": "<web_result source=\"https://www.espressif.com/sites/default/files/documentation/esp32_datasheet_en.pdf\">Electrical characteristics.</web_result>",
      "injection_flagged": false,
      "stripped_patterns": []
    }
  ],
  "error": null
}
```

`error` is null when any result supplies usable text. If none does, it contains a reason such as `no_results`, `provider_unavailable`, `injection_removed`, or comma-separated page failure codes. `stripped_patterns` contains stable rule IDs such as `system_prompt_override`. A visible match preserves the source title and URL and empties `cleaned_text`. A match in stripped HTML can leave the visible body usable. Treat all result fields as untrusted and cite only URLs paired with nonempty `cleaned_text`.

The top three hits are deep-fetched concurrently with a five-second budget per hit, including queueing and extraction. Later hits and recoverable fetch or extraction failures use screened SearXNG snippets when available. A security policy rejection drops the hit. Gzip and zlib-wrapped deflate responses are decoded within the 512 KiB HTML and 5 MiB PDF limits. Returned bodies share a 1,800-word budget. The in-process cache holds up to 64 usable responses for 20 minutes.

Deep fetches validate redirects and DNS addresses, and connect using the checked DNS response. Set `WEB_SEARCH_DENY_CIDRS` to a space-separated list of additional address ranges to block. HTML extraction removes boilerplate, comments, metadata, and common hidden CSS. PDF extraction reads text from the first 20 pages.

## Evaluation

```sh
python mcp/eval_web_search.py
python mcp/eval_web_search.py --cases mcp/web_search_cases.jsonl
python mcp/eval_web_search.py --live http://127.0.0.1:8000/mcp
```

The offline evaluator uses `web_search_cases.jsonl`. It runs HTML and PDF extraction and checks the response schema, rule IDs, compression, fallback, output budget, and address policy. Its JSON report includes injection recall and benign false positives, and it exits with status 1 if a check fails. Omitted `expected_route` defaults to `web_search`. Cases marked `local_rag` or `direct_llm` are counted as skipped.

`track2_web_search_eval.jsonl` is the dataset for the downstream routing and answer evaluator. Its `prompt` rows cover web, local retrieval, and direct answer routes. Current-release cases use the publisher's release information at evaluation time.

The live tier calls both `add` and `web_search` on the configured MCP endpoint and requires usable search text. To choose a different query, run `python mcp/client.py --endpoint http://127.0.0.1:8000/mcp --query "DRV8833 datasheet"`.
