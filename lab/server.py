"""Single-user loopback bridge to the lab's X display and Vega CLI."""
import json
import os
import re
import subprocess
import sys
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock

KEYS = dict(up="Up", down="Down", left="Left", right="Right", select="Return",
            back="Escape", home="F1", menu="F2", rewind="F3", play="F4", forward="F5")
HOST = "127.0.0.1:8765"
LIMIT = 512 * 1024**2
lock = Lock()
demo = mac = architecture = None


def run(*args):
    return subprocess.check_output(args, stderr=subprocess.STDOUT, timeout=180)


def action(name, value):
    if name == "key":
        if value not in KEYS:
            raise ValueError("Unknown key")
        if demo:
            return demo.press(value)
        if mac:
            return mac.press(value)
        run("xdotool", "key", "--clearmodifiers", KEYS[value])
        return value
    if name == "launch":
        if not re.fullmatch(r"[a-zA-Z][\w-]*(?:\.[\w-]+)+", value, re.ASCII):
            raise ValueError("Use the full component ID, e.g. com.example.tv.main")
        args = ["launch-app", "-a", value]
    elif name == "apps":
        args = ["installed-apps"]
    elif name == "running":
        args = ["running-apps"]
    elif name == "install":
        args = ["install-app", "-p", value]
    else:
        raise ValueError("Unknown action")
    if demo:
        if name in ("launch", "install"):
            raise ValueError("Connect a Vega device to install or launch packages")
        return "Demo only · Sample TV"
    if mac:
        args.extend(["-d", "VirtualDevice"])
    return run("vega", "device", *args).decode(errors="replace")[-16000:]


def frame():
    if demo:
        return demo.frame()
    if mac:
        return mac.frame()
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "tv.jpg"
        run("scrot", "-q", "85", str(path))
        return path.read_bytes()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, data, mime="application/json", code=200):
        if isinstance(data, dict):
            data = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' blob:; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-ancestors 'none'")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers.get("Host") != HOST or self.headers.get("Origin", "http://" + HOST) != "http://" + HOST:
            return self.send_error(403)
        if self.command == "GET" and self.path == "/":
            return self.reply(Path(__file__).with_name("index.html").read_bytes(), "text/html; charset=utf-8")
        if self.headers.get("X-TV-Lab") != "1":
            return self.send_error(403)
        try:
            if self.command == "GET":
                if self.path == "/frame":
                    return self.reply(frame(), "image/jpeg")
                if self.path == "/status":
                    return self.reply({"demo": bool(demo), "local": bool(mac), "architecture": architecture or ("x86_64" if not demo else None), "run": os.getenv("TVLAB_RUN")})
                return self.send_error(404)
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 <= size <= (LIMIT if self.path == "/install" else 1024):
                raise ValueError("Upload limit is 512 MiB")
            if self.path == "/install":
                if not size or demo:
                    raise ValueError("A live lab and a nonempty .vpkg are required")
                with lock, tempfile.NamedTemporaryFile(suffix=".vpkg") as package:
                    self.connection.settimeout(60)
                    while size:
                        chunk = self.rfile.read(min(size, 1024 * 1024))
                        if not chunk:
                            raise ValueError("Incomplete upload")
                        package.write(chunk)
                        size -= len(chunk)
                    package.flush()
                    result = action("install", package.name)
            else:
                with lock:
                    result = action(self.path[1:], self.rfile.read(size).decode())
            self.reply({"result": result or "Done"})
        except subprocess.CalledProcessError as exc:
            self.reply({"error": (exc.output or exc.stderr or b"").decode(errors="replace")[-2000:] or "Command failed"}, code=502)
        except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
            self.reply({"error": str(exc)}, code=400)

    do_POST = do_GET


if __name__ == "__main__":
    if "--demo" in sys.argv:
        from sample import Sample
        demo = Sample()
    elif "--mac" in sys.argv:
        import mac
        architecture = mac.connect()
        mac.frame()
    print("TV Lab · http://" + HOST, flush=True)
    ThreadingHTTPServer(("127.0.0.1", 8765), Handler).serve_forever()
