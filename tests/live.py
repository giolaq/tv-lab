"""Opt-in navigation test. Start on the VVD launcher, with two apps."""
import asyncio
import base64
import io
import sys
from pathlib import Path
from PIL import Image, ImageChops
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main():
    params = StdioServerParameters(command=sys.executable, args=[str(Path(__file__).resolve().parents[1] / "agent.py")])
    async with stdio_client(params) as (reader, writer), ClientSession(reader, writer) as session:
        await session.initialize()

        async def tool(name, **kwargs):
            result = await session.call_tool(name, kwargs)
            assert not result.isError, result.content
            return result.content[0]

        status = await tool("status")
        print(status.text)
        assert '"local":true' in status.text.replace(' ', '')
        print("Installed components:", len((await tool("apps")).text.splitlines()))
        frames = []
        for key in ("left", "right", "left"):
            print((await tool("press", key=key)).text)
            await asyncio.sleep(1.2)
            frame = Image.open(io.BytesIO(base64.b64decode((await tool("screenshot")).data)))
            frames.append(frame.convert("L").resize((160, 90)))
        for a, b in zip(frames, frames[1:]):
            delta = ImageChops.difference(a, b)
            assert sum(delta.histogram()[20:]) > 60, "No substantial focus change detected"
        print("Live MCP navigation passed")


asyncio.run(main())
