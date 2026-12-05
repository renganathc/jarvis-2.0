import argparse
import asyncio

async def main(endpoint: str, query: str):
    from fastmcp import Client

    async with Client(endpoint) as client:
        names = {tool.name for tool in await client.list_tools()}
        assert {"add", "web_search"} <= names
        addition = await client.call_tool("add", {"a": 24, "b": 6})
        assert addition.data == 30

        search = await client.call_tool("web_search", {"query": query})
        data = search.data
        assert set(data) == {"query", "results", "error"}, data
        assert data["query"] == query.strip(), data
        assert data["error"] is None, data
        assert any(item["cleaned_text"] for item in data["results"]), data
    print("MCP smoke passed: add and web_search")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--endpoint", default="http://127.0.0.1:8000/mcp")
    cli.add_argument("--query", default="ESP32 datasheet")
    args = cli.parse_args()
    asyncio.run(main(args.endpoint, args.query))
