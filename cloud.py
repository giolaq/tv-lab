"""One disposable CloudFormation stack and one process group per run."""

import contextlib
import http.client
import os
import re
import signal
import socket
import subprocess
import time

from bridge import call


@contextlib.contextmanager
def process(args, **kwargs):
    child = subprocess.Popen(args, start_new_session=True, **kwargs)
    try:
        yield child
    finally:
        # Stop the SSM plugin or MCP subprocess even if its parent exited first.
        with contextlib.suppress(ProcessLookupError):
            os.killpg(child.pid, signal.SIGTERM)
        try:
            child.wait(timeout=6)
        except subprocess.TimeoutExpired:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(child.pid, signal.SIGKILL)
            child.wait()


def online(aws, instance):
    return (
        aws(
            "ssm",
            "describe-instance-information",
            "--filters",
            "Key=InstanceIds,Values=" + instance,
            "--query",
            "InstanceInformationList[0].PingStatus",
        )
        == "Online"
    )


def ready(port, name):
    try:
        state = call("status", port=port, timeout=4)
        if state.get("run") != name or state.get("demo") or state.get("local"):
            raise RuntimeError(
                "Tunnel returned the wrong lab identity, refusing upload"
            )
        call("frame", port=port, timeout=8)
        return True
    except (OSError, http.client.HTTPException):
        return False


@contextlib.contextmanager
def tunnel_session(aws, cmd, folder):
    """Close the specific SSM session, even if its local plugin was killed."""
    log_path = folder / "tunnel.log"
    try:
        with log_path.open("w") as log, process(cmd, stdout=log, stderr=log) as child:
            yield child
    finally:
        if log_path.exists():
            match = re.search(
                r"Starting session with SessionId:\s*([A-Za-z0-9_.@+=,-]+)",
                log_path.read_text(errors="replace"),
            )
            if match:
                try:
                    aws("ssm", "terminate-session", "--session-id", match[1])
                except subprocess.CalledProcessError:
                    # Already closed by the plugin, or no permission. Still delete EC2.
                    print("Could not confirm session close. Check SSM session history.")


@contextlib.contextmanager
def lab(aws, create, name, report, folder):
    account = aws("sts", "get-caller-identity", "--query", "Account")
    print(f"Creating {name} in AWS account {account}", flush=True)
    report.update(stack=name, cleanup="creation pending")
    # CloudFormation returns an immutable ID. Never delete by a reused stack name.
    stack_id = create(name, name)
    if not stack_id.startswith("arn:") or f":stack/{name}/" not in stack_id:
        raise RuntimeError(f"Unknown creation result. Check CloudFormation for {name}")
    stack = ["--stack-name", stack_id]
    report.update(cleanup="pending", region=stack_id.split(":")[3])
    try:
        aws("cloudformation", "wait", "stack-create-complete", *stack)
        instance = aws(
            "cloudformation",
            "describe-stacks",
            *stack,
            "--query",
            "Stacks[0].Outputs[?OutputKey=='Instance'].OutputValue | [0]",
        )
        if not instance.startswith("i-"):
            raise RuntimeError("Missing EC2 instance output")
        print("Waiting for Systems Manager and the Vega Virtual Device…", flush=True)
        deadline = time.monotonic() + 1500
        while not online(aws, instance):
            if time.monotonic() > deadline:
                raise TimeoutError("SSM registration timed out")
            time.sleep(8)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        cmd = [
            "aws",
            "ssm",
            "start-session",
            "--target",
            instance,
            "--document-name",
            "AWS-StartPortForwardingSession",
            "--parameters",
            f"portNumber=8765,localPortNumber={port}",
        ]
        with tunnel_session(aws, cmd, folder) as tunnel:
            while not ready(port, name):
                if tunnel.poll() is not None:
                    raise RuntimeError("SSM tunnel exited. See tunnel.log")
                if time.monotonic() > deadline:
                    raise TimeoutError("Vega startup exceeded 25 minutes")
                time.sleep(5)
            yield port
    finally:
        print(f"Removing {name}…", flush=True)
        report["cleanup"] = "unconfirmed"
        try:
            aws("cloudformation", "delete-stack", *stack)
            aws("cloudformation", "wait", "stack-delete-complete", *stack)
            report["cleanup"] = "deleted"
        finally:
            if report["cleanup"] != "deleted":
                print(
                    f"Check AWS charges. Retry ./tvlab destroy --name {name} in {report['region']}",
                    flush=True,
                )
