"""Run on Windows after a reboot: uv run --no-project --python 3.12 connect.py"""

import os
from pathlib import Path
import socket
import subprocess
import sys
import time

server = "scott@172.16.10.179"
root = "/home/scott/workspace/electrolingua/socket"
ssh = ["ssh", "-F", "none", "-o", "ConnectTimeout=10", "-o", "ServerAliveInterval=25"]
children = []


def available(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            return True
    except OSError:
        return False


def start(args):
    children.append(
        subprocess.Popen(
            args,
            cwd=Path(__file__).parent,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    )


def main():
    if available(18765):
        print("Port 18765 is already active. http://127.0.0.1:18765")
        return
    if not available(11576):
        os.environ["OLLAMA_HOST"] = "127.0.0.1:11576"
        start(
            [
                str(Path(os.environ["LOCALAPPDATA"]) / "Programs/Ollama/ollama.exe"),
                "serve",
            ]
        )
    if os.getenv("DASHSCOPE_API_KEY") and not available(11577):
        start([sys.executable, "-m", "app.gateway"])
    time.sleep(2)
    flags = ["-L", "127.0.0.1:18765:127.0.0.1:18765"]
    for name, port in [("model", 11576), ("chat", 11577)]:
        if not available(port):
            continue
        path = f"{root}/{name}.sock"
        probe = f"""import socket,os
s=socket.socket(socket.AF_UNIX)
try:
    s.connect('{path}')
except ConnectionRefusedError:
    os.unlink('{path}')
except FileNotFoundError:
    pass
else:
    exit(10)
"""
        code = subprocess.run(
            [*ssh, server, "python3 -"], input=probe.encode()
        ).returncode
        if code == 0:
            flags += ["-R", f"{path}:127.0.0.1:{port}"]
        elif code != 10:
            raise RuntimeError("SSH connection failed")
    print("http://127.0.0.1:18765  Keep this terminal open.", flush=True)
    subprocess.run(
        [*ssh, "-N", "-o", "ExitOnForwardFailure=yes", *flags, server], check=True
    )


if __name__ == "__main__":
    try:
        for attempt in range(6):
            try:
                main()
                break
            except (subprocess.CalledProcessError, RuntimeError):
                if attempt == 5:
                    raise
                time.sleep(5)
    finally:
        for child in children:
            child.terminate()
