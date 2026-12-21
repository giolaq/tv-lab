import base64
import io
import re
import subprocess
import tarfile
import unittest
from pathlib import Path
from unittest.mock import patch
from lab import server


class LabTests(unittest.TestCase):
    def test_template(self):
        rendered = subprocess.check_output(["./tvlab", "render"], text=True)
        boot = base64.b64decode(re.search(r"UserData: (\S+)", rendered)[1])
        self.assertLessEqual(len(boot), 16384)
        subprocess.run(["bash", "-n"], input=boot, check=True)
        subprocess.run(["bash", "-n", "lab/start.sh"], check=True)
        blob = base64.b64decode(re.search(rb"echo '([^']+)' \| base64", boot)[1])
        with tarfile.open(fileobj=io.BytesIO(blob)) as tar:
            self.assertEqual(set(tar.getnames()), {"start.sh", "server.py", "index.html"})
            for name in tar.getnames():
                self.assertEqual(tar.extractfile(name).read(), (Path("lab") / name).read_bytes())

    @patch.object(server, "run", return_value=b"ok")
    def test_commands(self, run):
        server.action("launch", "com.example.tv.main")
        run.assert_called_once_with("vega", "device", "launch-app", "-a", "com.example.tv.main")
        server.action("key", "back")
        run.assert_called_with("xdotool", "key", "--clearmodifiers", "Escape")
        server.action("install", "/tmp/test.vpkg")
        run.assert_called_with("vega", "device", "install-app", "-p", "/tmp/test.vpkg")

    @patch.object(server, "run")
    def test_rejections(self, run):
        for name, value in [("key", "Ctrl+T"), ("launch", "x.y;evil"), ("shell", "pwd")]:
            with self.assertRaises(ValueError):
                server.action(name, value)
        run.assert_not_called()
