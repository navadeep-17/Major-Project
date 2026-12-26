"""Run the browser suites against a fresh database and a production build, on any system.

python frontend/tests/local.py            # installed Google Chrome
python frontend/tests/local.py filters    # only the suites named
BROWSER_CHANNEL=msedge python frontend/tests/local.py
CHROME_PATH=/path/to/chrome python frontend/tests/local.py
"""

import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"
VITE = FRONTEND / "node_modules/vite/bin/vite.js"
SUITES = ("journeys", "filters", "states", "explanation", "resumes", "accounts", "skills")
WINDOWS = os.name == "nt"


def answering(url):
    try:
        with urlopen(url, timeout=2) as response:
            return response.status == 200
    except (URLError, OSError):
        return False


def serve(command, env):
    # Its own group on Windows, so the stop signal below cannot reach this script.
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if WINDOWS else 0
    return subprocess.Popen(command, cwd=ROOT, env=env, creationflags=flags)


def stop(process):
    """Ask first, so Python can close its database and model files."""
    if process.poll() is None:
        process.send_signal(signal.CTRL_BREAK_EVENT if WINDOWS else signal.SIGINT)
    try:
        process.wait(timeout=15)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def main():
    npm, node = shutil.which("npm"), shutil.which("node")
    if not npm or not node or not VITE.is_file():
        raise SystemExit("Install Node and run npm --prefix frontend ci first.")
    if not (ROOT / "storage/chroma").is_dir():
        raise SystemExit("Run python -m scripts.build_evidence first.")
    api_port = int(os.environ.get("TEST_API_PORT", 8000))
    web_port = int(os.environ.get("TEST_WEB_PORT", 5173))
    for port in (api_port, web_port):
        with socket.socket() as sock:
            if sock.connect_ex(("127.0.0.1", port)) == 0:
                raise SystemExit(f"Stop the server on {port} before testing.")
    api, web = f"http://127.0.0.1:{api_port}", f"http://127.0.0.1:{web_port}"
    with TemporaryDirectory(ignore_cleanup_errors=True) as work:
        env = dict(
            os.environ,
            HF_HUB_OFFLINE="1",
            LLM_MODEL="",
            LLM_API_KEY="",
            PYTHONUTF8="1",
            PYTHON=sys.executable,
            TEST_ORIGIN=web,
            ALLOWED_ORIGINS=json.dumps([web]),
            VITE_API_BASE_URL=api,
            PROFILE_DB_PATH=str(Path(work) / "test.sqlite3"),
        )
        subprocess.run([npm, "--prefix", "frontend", "run", "build"], cwd=ROOT, env=env, check=True)
        address = ["--host", "127.0.0.1", "--port"]
        uvicorn = [sys.executable, "-m", "uvicorn", "backend.app.main:app"]
        servers = []
        try:
            servers.append(
                serve(
                    [*uvicorn, *address, str(api_port), "--no-access-log", "--log-level", "error"],
                    env,
                )
            )
            servers.append(
                serve(
                    [node, str(VITE), "preview", "frontend", *address, str(web_port)]
                    + ["--strictPort", "--logLevel", "error"],
                    env,
                )
            )
            deadline = time.monotonic() + 60
            while not (answering(api + "/health") and answering(web + "/")):
                if time.monotonic() > deadline or any(s.poll() is not None for s in servers):
                    raise SystemExit("The test servers did not start.")
                time.sleep(0.25)
            for suite in sys.argv[1:] or SUITES:
                print(f"--- {suite}", flush=True)
                subprocess.run([node, f"frontend/tests/{suite}.cjs"], cwd=ROOT, env=env, check=True)
                if any(s.poll() is not None for s in servers):
                    raise SystemExit(f"A test server stopped during {suite}.")
        except subprocess.CalledProcessError as exc:
            raise SystemExit(f"{Path(exc.cmd[-1]).name} failed.") from None
        finally:
            for server in servers:
                stop(server)
    print("All browser suites passed.")


if __name__ == "__main__":
    main()
