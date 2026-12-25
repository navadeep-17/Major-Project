"""Run the local review stack with a single lifecycle and no automatic downloads."""

import argparse
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOST = "127.0.0.1"


def commands(gemini):
    frontend = ROOT / "frontend"
    vite = frontend / "node_modules/vite/bin/vite.js"
    node = shutil.which("node")
    if not node or not vite.is_file():
        raise SystemExit("Install Node and run npm --prefix frontend ci first.")
    offline = dict(os.environ, HF_HUB_OFFLINE="1", LLM_API_KEY="", LLM_MODEL="")
    services = {
        8000: (
            ROOT,
            [
                sys.executable,
                "-m",
                "uvicorn",
                "backend.app.main:app",
                "--host",
                HOST,
                "--port",
                "8000",
                "--no-access-log",
                "--log-level",
                "warning",
            ],
            dict(os.environ, HF_HUB_OFFLINE="1") if gemini else offline,
        ),
        5173: (
            frontend,
            [node, str(vite), "--host", HOST, "--port", "5173", "--strictPort"],
            {
                k: v
                for k, v in os.environ.items()
                if k.upper()
                in {
                    "PATH",
                    "HOME",
                    "USERPROFILE",
                    "SYSTEMROOT",
                    "TEMP",
                    "TMP",
                    "TMPDIR",
                    "LANG",
                    "TERM",
                    "LOCALAPPDATA",
                    "APPDATA",
                }
            }
            | {"VITE_API_BASE_URL": f"http://{HOST}:8000"},
        ),
    }
    return services


def check_ports(ports):
    for port in ports:
        with socket.socket() as sock:
            if os.name == "posix":
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind((HOST, port))
            except OSError:
                raise SystemExit(
                    f"Cannot bind {HOST}:{port}. Stop the existing listener first."
                ) from None


def run(services):
    check_ports(services)
    print(
        "Career ranking on 8000 needs the verified local model. See scripts/restore_model.py.",
        flush=True,
    )
    children = {}
    stopping = False

    def stop(*_):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        for port, (cwd, args, env) in services.items():
            children[port] = subprocess.Popen(
                args, cwd=cwd, env=env, start_new_session=os.name == "posix"
            )
        waiting = set(children)
        announced = False
        deadline = time.monotonic() + 90
        while not stopping:
            for port, child in list(children.items()):
                if child.poll() is not None:
                    raise SystemExit(f"Service on {port} exited. See README troubleshooting.")
            if waiting:
                for port in list(waiting):
                    with socket.socket() as sock:
                        sock.settimeout(0.3)
                        if sock.connect_ex((HOST, port)) == 0:
                            waiting.remove(port)
            if not waiting and not announced:
                print(
                    f"Career Compass ready at http://{HOST}:5173/ · Ctrl+C stops all services",
                    flush=True,
                )
                announced = True
            elif waiting and time.monotonic() > deadline:
                raise SystemExit(f"Startup timed out on {sorted(waiting)}.")
            time.sleep(0.25)
    finally:
        for port, child in children.items():
            if child.poll() is None:
                # Uvicorn re-raises its exit signal. SIGINT lets Python finalize
                # local model resources, as in the offline integration runner.
                if stopping and os.name == "posix" and port == 8000:
                    child.send_signal(signal.SIGINT)
                else:
                    child.terminate()
        for child in children.values():
            try:
                child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gemini", action="store_true", help="Allow configured adult opt-in calls")
    args = parser.parse_args()
    parser_check = subprocess.run(
        [sys.executable, "-IB", "-c", "import defusedxml, pypdf, psutil"],
        capture_output=True,
    )
    if parser_check.returncode:
        print(
            "Optional résumé parsing unavailable. Install .[resume] inside this virtual "
            "environment. The isolated worker ignores user-site packages.",
            file=sys.stderr,
        )
    os.umask(0o077)
    run(commands(args.gemini))
