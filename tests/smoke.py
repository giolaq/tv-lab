"""Check the demo through a real MCP stdio session."""
import asyncio
import sys
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def smoke():
    params = StdioServerParameters(command=sys.executable, args=[str(Path(__file__).resolve().parents[1] / "agent.py")])
    async with stdio_client(params) as (reader, writer), ClientSession(reader, writer) as session:
        await session.initialize()

        async def tool(name, **kwargs):
            result = await session.call_tool(name, kwargs)
            assert not result.isError, result.content
            return result.content[0]

        assert 'true' in (await tool("status")).text.lower(), "Only run against demo"
        await tool("press", key="home")
        initial = (await tool("screenshot")).data
        assert "Highland" in (await tool("press", key="right")).text
        focused = (await tool("screenshot")).data
        assert initial != focused
        await tool("press", key="select")
        assert (await tool("screenshot")).data != focused
        await tool("press", key="back")
        assert (await tool("screenshot")).data == focused
        await tool("press", key="home")
        assert (await tool("screenshot")).data == initial
        print("MCP demo passed · focus, playback, back, home and screenshots")


asyncio.run(smoke())
