import asyncio
from fastmcp import Client

client = Client("http://127.0.0.1:8000/mcp")

async def main():
    async with client : 
        tools = await client.list_tools() 
        assert "add" in [tool.name for tool in tools]
        result = await client.call_tool("add" , {"a" : 24 , "b" : 6 })
        assert result.data == 30 
        print(" All tests passed successfully!")


asyncio.run(main())