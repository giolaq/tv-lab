"""End-to-end Multi TV test via TV Lab MCP. Run with the Mac VVD at Home."""
import asyncio
import base64
import io
import os
import sys
from pathlib import Path
from PIL import Image, ImageChops
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

APP = os.environ.get('TVLAB_COMPONENT')
if not APP:
    sys.exit('Set TVLAB_COMPONENT to your Multi TV interactive component ID')


async def main():
    params = StdioServerParameters(command=sys.executable, args=[str(Path(__file__).resolve().parents[1] / "agent.py")])
    async with stdio_client(params) as (reader, writer), ClientSession(reader, writer) as session:
        await session.initialize()

        async def tool(name, **kwargs):
            result = await session.call_tool(name, kwargs)
            assert not result.isError, result.content
            return result.content[0]

        async def shot(name):
            data = base64.b64decode((await tool('screenshot')).data)
            Path(f'{name}.jpg').write_bytes(data)
            image = Image.open(io.BytesIO(data)).convert('L')
            w, h = image.size
            return image.crop((0, int(.06*h), int(.815*w), int(.98*h))).resize((160,90))

        assert '"local":true' in (await tool('status')).text.replace(' ', '')
        await tool('press', key='home')
        await asyncio.sleep(1)
        home = await shot('launcher')
        print((await tool('launch', component=APP)).text, flush=True)
        await asyncio.sleep(6)
        first = await shot('startup')
        change = sum(ImageChops.difference(home, first).histogram()[24:])
        print('Changed pixels', change, 'of 14400', flush=True)
        assert change > 1800 and first.getextrema()[1] > 100, 'App failed to render over launcher'
        assert APP in (await tool('apps', running_only=True)).text
        initial = first
        for key in ('right', 'left'):
            await tool('press', key=key)
            await asyncio.sleep(1)
            current = await shot(key)
            assert sum(ImageChops.difference(first, current).histogram()[16:]) > 35, 'No focus change'
            first = current
        drawer = (0, 0, 24, 90)
        assert sum(ImageChops.difference(initial.crop(drawer), first.crop(drawer)).histogram()[24:]) < 200
        await asyncio.sleep(22)
        assert APP in (await tool('apps', running_only=True)).text, 'App exited after startup'
        final = await shot('stable')
        assert sum(ImageChops.difference(home, final).histogram()[24:]) > 1800, 'Returned to launcher'
        print('PASS · launch, navigation and survival')


asyncio.run(main())
