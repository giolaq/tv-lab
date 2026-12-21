#!/usr/bin/env python3
"""Manage an isolated TV Lab stack using the current AWS CLI identity."""

import argparse
import base64
import gzip
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parent


def template(run_id="manual"):
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for name in ("start.sh", "server.py", "index.html"):
            data = (ROOT / "lab" / name).read_bytes()
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    payload = base64.b64encode(gzip.compress(archive.getvalue(), mtime=0)).decode()
    boot = (
        (ROOT / "infra/boot.sh")
        .read_text()
        .replace("ARCHIVE", payload)
        .replace("RUN_IDENTIFIER", run_id)
    )
    if len(boot.encode()) > 16384:
        sys.exit("EC2 user data exceeds 16 KiB")
    return (
        (ROOT / "infra/stack.yaml")
        .read_text()
        .replace("BOOT_PAYLOAD", base64.b64encode(boot.encode()).decode())
    )


def aws(*args):
    return subprocess.check_output(
        ["aws", *args, "--output", "text", "--no-cli-pager"], text=True
    ).strip()


def create_stack(name, run_id="manual"):
    zone = aws(
        "ec2",
        "describe-instance-type-offerings",
        "--location-type",
        "availability-zone",
        "--filters",
        "Name=instance-type,Values=m7i.2xlarge",
        "--query",
        "InstanceTypeOfferings[0].Location",
    )
    if zone in ("None", ""):
        sys.exit("Choose a region offering m7i.2xlarge")
    with tempfile.NamedTemporaryFile(mode="w") as f:
        f.write(template(run_id))
        f.flush()
        return aws(
            "cloudformation",
            "create-stack",
            "--stack-name",
            name,
            "--template-body",
            "file://" + f.name,
            "--capabilities",
            "CAPABILITY_IAM",
            "--parameters",
            "ParameterKey=Zone,ParameterValue=" + zone,
            "--tags",
            "Key=Application,Value=TVLab",
            "Key=RunId,Value=" + run_id,
            "--query",
            "StackId",
        )


def main():
    os.environ["PATH"] = str(ROOT / ".venv/bin") + os.pathsep + os.environ["PATH"]
    if sys.argv[1:2] == ["run"]:
        from runner import execute

        return execute(sys.argv[2:], aws, create_stack)

    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="Start with ./tvlab run --help for one-command testing.",
    )
    parser.add_argument(
        "command",
        choices="run local render up connect status start stop logs destroy".split(),
    )
    parser.add_argument("--name", default="tv-lab")
    opts = parser.parse_args()
    cmd = opts.command
    if cmd == "render":
        print(template())
        return
    if cmd == "local":
        if sys.platform != "darwin":
            sys.exit("Local VVD mode requires macOS")
        os.environ["PATH"] += os.pathsep + str(Path.home() / "vega/bin")
        if not shutil.which("vega"):
            sys.exit("Install Vega SDK or source ~/vega/env")
        python = ROOT / ".venv/bin/python"
        if not python.exists():
            sys.exit("Set up .venv first as described in README.md")
        os.execl(str(python), str(python), str(ROOT / "lab/server.py"), "--mac")
    if not shutil.which("aws"):
        sys.exit("Install AWS CLI v2 first")
    stack = ["--stack-name", opts.name]
    account = aws("sts", "get-caller-identity", "--query", "Account")
    print("Account", account, "· Stack", opts.name, flush=True)
    if cmd == "up":
        print(create_stack(opts.name))
        aws("cloudformation", "wait", "stack-create-complete", *stack)
        print(
            "Stack created. Allow time for SDK setup. Run ./tvlab connect with the same --name."
        )
        return
    meta = json.loads(
        subprocess.check_output(
            [
                "aws",
                "cloudformation",
                "describe-stacks",
                *stack,
                "--output",
                "json",
                "--no-cli-pager",
            ]
        )
    )["Stacks"][0]
    if {"Key": "Application", "Value": "TVLab"} not in meta.get("Tags", []):
        sys.exit("Refusing to manage an untagged stack")
    if cmd == "destroy":
        if (
            input("Delete the stack and all device data? Type the stack name: ")
            != opts.name
        ):
            sys.exit("Cancelled")
        aws("cloudformation", "delete-stack", *stack)
        aws("cloudformation", "wait", "stack-delete-complete", *stack)
        return
    instance = next(
        (
            x["OutputValue"]
            for x in meta.get("Outputs", [])
            if x["OutputKey"] == "Instance"
        ),
        None,
    )
    if not instance:
        sys.exit(meta["StackStatus"] + " · check CloudFormation events")
    if cmd in ("start", "stop"):
        print(aws("ec2", cmd + "-instances", "--instance-ids", instance))
        aws(
            "ec2",
            "wait",
            "instance-" + ("running" if cmd == "start" else "stopped"),
            "--instance-ids",
            instance,
        )
    elif cmd == "connect":
        if not shutil.which("session-manager-plugin"):
            sys.exit("Install the AWS Session Manager plugin. See README.md")
        print(
            "Open http://127.0.0.1:8765 when ready. Ctrl+C closes the tunnel only.",
            flush=True,
        )
        os.execlp(
            "aws",
            "aws",
            "ssm",
            "start-session",
            "--target",
            instance,
            "--document-name",
            "AWS-StartPortForwardingSession",
            "--parameters",
            '{"portNumber":["8765"],"localPortNumber":["8765"]}',
        )
    elif cmd == "logs":
        script = "tail -50 /var/log/cloud-init-output.log; journalctl -u tvlab -n 60 --no-pager"
        job = aws(
            "ssm",
            "send-command",
            "--instance-ids",
            instance,
            "--document-name",
            "AWS-RunShellScript",
            "--parameters",
            json.dumps({"commands": [script]}),
            "--query",
            "Command.CommandId",
        )
        aws(
            "ssm",
            "wait",
            "command-executed",
            "--command-id",
            job,
            "--instance-id",
            instance,
        )
        print(
            aws(
                "ssm",
                "get-command-invocation",
                "--command-id",
                job,
                "--instance-id",
                instance,
                "--query",
                "StandardOutputContent",
            )
        )
    else:
        print(
            instance,
            aws(
                "ec2",
                "describe-instances",
                "--instance-ids",
                instance,
                "--query",
                "Reservations[0].Instances[0].State.Name",
            ),
        )
        print(
            "SSM:",
            aws(
                "ssm",
                "describe-instance-information",
                "--filters",
                "Key=InstanceIds,Values=" + instance,
                "--query",
                "InstanceInformationList[0].PingStatus",
            ),
        )


def entry():
    try:
        main()
    except subprocess.CalledProcessError as exc:
        sys.exit(exc.returncode)


if __name__ == "__main__":
    entry()
