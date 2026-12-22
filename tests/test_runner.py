"""Offline coverage for package checks, teardown and the agent contract."""

import argparse
import io
import json
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import Mock, patch
import zstandard
from PIL import Image

import cloud
import runner
import tvlab_cli


def package(folder):
    manifest = b'[[components.interactive]]\nid = "org.example.tv.main"\n'
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as f:
        item = tarfile.TarInfo("manifest.toml")
        item.size = len(manifest)
        f.addfile(item, io.BytesIO(manifest))
    path = folder / "app_x86_64.vpkg"
    path.write_bytes(zstandard.ZstdCompressor().compress(buf.getvalue()))
    return path


class RunnerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.pkg = package(self.folder)

    def test_package(self):
        self.assertEqual(runner.component(self.pkg, None), "org.example.tv.main")
        with self.assertRaises(ValueError):
            runner.component(self.pkg, "org.example.other")

    def test_plan(self):
        out = subprocess.check_output(["./tvlab", "run", str(self.pkg), "--plan"])
        self.assertEqual(json.loads(out)["component"], "org.example.tv.main")

    def test_identity(self):
        with patch("cloud.call", return_value={"run": "someone-else"}):
            with self.assertRaisesRegex(RuntimeError, "wrong lab"):
                cloud.ready(12345, "lab")

    def test_cleanup(self):
        stack = "arn:aws:cloudformation:us-west-2:123456789012:stack/test/id"
        for fail in ("wait", "test", "interrupt", "none"):
            with self.subTest(fail=fail):
                report = {}

                def aws(*args):
                    if fail == "wait" and "stack-create-complete" in args:
                        raise RuntimeError("creation failed")
                    if args[0] == "ssm":
                        return "Online"
                    return "i-example"

                spy = Mock(side_effect=aws)
                with patch("cloud.ready", return_value=True), patch("cloud.process"):
                    try:
                        with cloud.lab(
                            spy, lambda *_: stack, "test", report, self.folder
                        ):
                            if fail == "test":
                                raise RuntimeError("failed")
                            if fail == "interrupt":
                                raise KeyboardInterrupt
                    except (KeyboardInterrupt, RuntimeError):
                        if fail == "none":
                            raise
                spy.assert_any_call(
                    "cloudformation", "delete-stack", "--stack-name", stack
                )
                self.assertEqual(report["cleanup"], "deleted")

    def test_session_close_on_failure(self):
        from contextlib import contextmanager

        @contextmanager
        def plugin(cmd, stdout, **kwargs):
            stdout.write("Starting session with SessionId: tester-1234.abc\n")
            yield Mock()

        aws = Mock()
        with patch("cloud.process", plugin), self.assertRaises(TimeoutError):
            with cloud.tunnel_session(aws, [], self.folder):
                raise TimeoutError
        aws.assert_called_once_with("ssm", "terminate-session", "--session-id", "tester-1234.abc")

    def test_creation_collision_does_not_delete(self):
        aws = Mock(return_value="account")
        create = Mock(side_effect=RuntimeError("AlreadyExists"))
        with self.assertRaises(RuntimeError):
            with cloud.lab(aws, create, "test", {}, self.folder):
                self.fail("must not enter lab")
        self.assertEqual(aws.call_count, 1)

    def test_agent_must_use_mcp(self):
        fake = self.folder / "fake-agent"
        fake.write_text('#!/bin/sh\necho \'{"passed":true,"summary":"done"}\'\n')
        fake.chmod(0o700)
        with self.assertRaisesRegex(RuntimeError, "no MCP screenshot"):
            runner.run_agent(str(fake), 12345, "identity", self.folder, "navigate", {})

    def test_stuck_launcher_fails(self):
        frame = io.BytesIO()
        Image.new("RGB", (320, 180), "white").save(frame, "JPEG")
        opts = argparse.Namespace(
            component="org.example.tv.main", local=False, app=self.pkg, agent=None
        )
        responses = {
            "status": {"run": "abc"},
            "running": opts.component,
            "frame": frame.getvalue(),
        }
        with (
            patch(
                "bridge.call", side_effect=lambda path, *a, **kw: responses.get(path)
            ),
            patch("runner.time.sleep"),
        ):
            with self.assertRaisesRegex(RuntimeError, "unchanged"):
                runner.test_app(opts, 12345, "abc", self.folder, {})

    def test_run_template(self):
        import base64
        import re

        data = re.search(r"UserData: (\S+)", tvlab_cli.template("tv-lab-123"))[1]
        self.assertIn(b"Environment=TVLAB_RUN=tv-lab-123", base64.b64decode(data))
