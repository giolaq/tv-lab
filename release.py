"""Build a source distribution with executable launchers and no user files."""

import stat
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

paths = """
.github/workflows/check.yml .gitignore README.md LICENSE requirements.txt
agent.py bridge.py cloud.py report.py runner.py tvlab tvlab_cli.py release.py
infra/boot.sh infra/stack.yaml lab/index.html lab/mac.py lab/sample.py
lab/server.py lab/start.sh examples/focus-agent tests/test_lab.py
tests/test_runner.py tests/test_session.py tests/smoke.py tests/browser.py
tests/live.py tests/multitv.py
""".split()

if __name__ == "__main__":
    with ZipFile("tv-lab.zip", "w", compression=ZIP_DEFLATED) as archive:
        for path in sorted(paths):
            if path in ("tvlab", "examples/focus-agent"):
                assert Path(path).stat().st_mode & stat.S_IXUSR
            archive.write(path, "tv-lab/" + path)
