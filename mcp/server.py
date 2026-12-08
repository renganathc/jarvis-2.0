import os

from fastmcp import FastMCP

from tools.math_tools import add
from tools.web_search import web_search


mcp = FastMCP("Jarvis")
mcp.tool(add)
mcp.tool(web_search)


if __name__ == "__main__":
    mcp.run(
        transport="streamable-http",
        host=os.getenv("MCP_HOST", "127.0.0.1"),
        port=int(os.getenv("MCP_PORT", "8000")),
    )
