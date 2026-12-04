from fastmcp import FastMCP 
from tools.math_tools import add 


mcp = FastMCP("Jarvis")

mcp.tool(add)


if __name__ == "__main__":
    mcp.run(transport = "streamable-http" ) 
