"""Start the real application as a student would, rank once, stop it and check nothing is left."""

import json
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
WINDOWS = os.name == "nt"
API, WEB = 8000, 5173


def listening(port):
    with socket.socket() as sock:
        sock.settimeout(1)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def wait(condition, seconds, message):
    deadline = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > deadline:
            raise SystemExit(message)
        time.sleep(0.25)


def post(path, body):
    request = Request(
        f"http://127.0.0.1:{API}{path}",
        json.dumps(body).encode(),
        {"Content-Type": "application/json"},
    )
    with urlopen(request, timeout=60) as response:
        return json.load(response)


def main():
    if listening(API) or listening(WEB):
        raise SystemExit("Stop the running application first.")
    with TemporaryDirectory(ignore_cleanup_errors=True) as work:
        flags = subprocess.CREATE_NEW_PROCESS_GROUP if WINDOWS else 0
        app = subprocess.Popen(
            [sys.executable, "-m", "scripts.start"],
            cwd=ROOT,
            env=dict(os.environ, PROFILE_DB_PATH=str(Path(work) / "test.sqlite3")),
            creationflags=flags,
        )
        try:
            wait(
                lambda: app.poll() is not None or (listening(API) and listening(WEB)),
                90,
                "The application did not start.",
            )
            if app.poll() is not None:
                raise SystemExit("The application stopped while starting.")
            with urlopen(f"http://127.0.0.1:{WEB}/", timeout=30) as page:
                assert b'id="root"' in page.read()
            with urlopen(f"http://127.0.0.1:{API}/ready", timeout=90) as response:
                checks = json.load(response)
                assert checks["catalogue"] and checks["model"] and checks["context_graph"], checks
            skill = {"name": "Writing", "possession": "has_skill"}
            result = post("/recommendations/skills", {"skills": [skill]})
            assert len(result["suggestions"]) == 8, "Expected eight careers"
            print("ranked:", result["suggestions"][0]["occupation"]["title"])
        finally:
            if app.poll() is None:
                app.send_signal(signal.CTRL_BREAK_EVENT if WINDOWS else signal.SIGINT)
            try:
                app.wait(timeout=30)
            except subprocess.TimeoutExpired:
                app.kill()
                raise SystemExit("The application did not stop.") from None
        wait(
            lambda: not listening(API) and not listening(WEB),
            10,
            "A server kept running after exit.",
        )
    print("started, ranked and stopped cleanly")


if __name__ == "__main__":
    main()
