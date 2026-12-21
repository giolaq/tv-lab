"""Exercise the runner, multipart lifecycle and real MCP transport without AWS."""

from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from lab import server
from lab.sample import Sample
from test_runner import package
import runner


class SessionTest(unittest.TestCase):
    def test_isolated_session(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            app = package(folder)
            sample = Sample()
            uploads = []
            active = False

            def action(name, value):
                nonlocal active
                if name == "install":
                    uploads.append(Path(value).read_bytes())
                elif name == "launch":
                    active = True
                elif name == "key":
                    return sample.press(value)
                elif name == "running" and active:
                    return "org.example.tv.main"
                return "ok"

            def frame():
                if active:
                    return sample.frame()
                return initial

            from PIL import Image
            import io

            buf = io.BytesIO()
            Image.new("RGB", (160, 90), "white").save(buf, "JPEG")
            initial = buf.getvalue()
            name = "tv-lab-012345678901"
            deleted = []

            def aws(*args):
                if "describe-stacks" in args:
                    return "i-example"
                if "describe-instance-information" in args:
                    return "Online"
                if "delete-stack" in args:
                    deleted.append(args[-1])
                return "account"

            import contextlib
            from unittest.mock import Mock
            from cloud import process as real_process

            @contextlib.contextmanager
            def launch(cmd, **kw):
                if cmd[0] != "aws":
                    with real_process(cmd, **kw) as child:
                        yield child
                    return
                port = int(cmd[-1].split("localPortNumber=")[1])
                with ThreadingHTTPServer(("127.0.0.1", port), server.Handler) as httpd:
                    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
                    thread.start()
                    try:
                        yield Mock()
                    finally:
                        httpd.shutdown()
                        thread.join()

            stack = f"arn:aws:cloudformation:us-west-2:123456789012:stack/{name}/id"
            with (
                patch.dict(os.environ, TVLAB_RUN=name),
                patch.object(server, "action", action),
                patch.object(server, "frame", frame),
                patch("runner.time.sleep"),
                patch("runner.shutil.which", return_value="mock"),
                patch("runner.signal.signal"),
                patch("cloud.process", launch),
                patch("runner.secrets.token_hex", return_value=name[7:]),
            ):
                runner.execute(
                    [str(app), "--agent", "./examples/focus-agent", "--results", temp],
                    aws,
                    lambda *_: stack,
                )
            result = json.loads((folder / name / "report.json").read_text())
            self.assertEqual(uploads, [app.read_bytes()])
            self.assertTrue(result["passed"])
            self.assertEqual(result["cleanup"], "deleted")
            self.assertEqual(deleted, [stack])
            self.assertEqual(len(list((folder / name).glob("agent-*.jpg"))), 3)
            self.assertIn("Agent · right", (folder / name / "index.html").read_text())
