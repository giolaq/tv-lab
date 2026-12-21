"""Loopback-only transport shared by the CLI and MCP server."""

import http.client
import json
import os
from pathlib import Path


def call(path, body=None, *, port=None, timeout=210):
    port = int(port or os.environ.get("TVLAB_PORT", "8765"))
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    headers = {"Host": "127.0.0.1:8765", "X-TV-Lab": "1"}
    if isinstance(body, Path):
        with body.open("rb") as f:
            headers["Content-Length"] = str(os.fstat(f.fileno()).st_size)
            return send(conn, path, f, headers)
    return send(conn, path, None if body is None else body.encode(), headers)


def send(conn, path, body, headers):
    try:
        conn.request("GET" if body is None else "POST", "/" + path, body, headers)
        response = conn.getresponse()
        data = response.read()
        if response.status != 200:
            raise RuntimeError(
                f"{path} failed ({response.status}): {data.decode(errors='replace')[:1200]}"
            )
        if path == "frame":
            if not data.startswith(b"\xff\xd8"):
                raise ValueError("Device returned an invalid screenshot")
            return data
        obj = json.loads(data)
        return obj.get("result", obj)
    finally:
        conn.close()
