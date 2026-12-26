"""Isolated macOS ARM64 Neo4j Community lab. Never use application DB credentials."""

import argparse
import hashlib
import os
import secrets
import socket
import subprocess
import sys
import time

from backend.app.core.config import PROJECT_ROOT

ROOT = PROJECT_ROOT / "private/neo-lab"
HOME = ROOT / "neo4j-community-5.26.20"
JAVA = ROOT / "jdk-21.0.13.1+2/Contents/Home"
CONFIG = ROOT / "lab.env"
URI = "bolt://127.0.0.1:17687"
ARCHIVES = {
    "neo.tar.gz": "38e5643bf76a8fa714421be8be2b12d6280b7f891b2d29ae16172e57de0e9432",
    "java.tar.gz": "48067f2b7c958ed104a9d8a5749be7d25220b0a356b4d2d1bcfaab3e16ad0b14",
}
SETTINGS = """
server.default_listen_address=127.0.0.1
server.bolt.listen_address=127.0.0.1:17687
server.bolt.advertised_address=127.0.0.1:17687
server.http.listen_address=127.0.0.1:17474
server.http.advertised_address=127.0.0.1:17474
server.memory.heap.initial_size=1G
server.memory.heap.max_size=4G
server.memory.pagecache.size=512M
dbms.security.auth_enabled=true
dbms.usage_report.enabled=false
"""


def run(tool, *args, **kwargs):
    env = dict(os.environ, JAVA_HOME=str(JAVA), NEO4J_HOME=str(HOME), NEO4J_CONF=str(HOME / "conf"))
    return subprocess.run([HOME / "bin" / tool, *args], cwd=HOME, env=env, **kwargs)


def initialize():
    if CONFIG.exists() or HOME.exists() or JAVA.exists():
        raise ValueError("Use a fresh lab directory")
    for name, digest in ARCHIVES.items():
        with (ROOT / name).open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError("Archive mismatch")
    for name in ARCHIVES:
        subprocess.run(["/usr/bin/tar", "-xzf", name], cwd=ROOT, check=True)
    configure()


def configure():
    if CONFIG.exists() or any((HOME / "data/databases").iterdir()) or (HOME / "data/dbms").exists():
        raise ValueError("Lab already configured")
    ROOT.chmod(0o700)
    with (HOME / "conf/neo4j.conf").open("a", encoding="utf-8") as stream:
        stream.write(SETTINGS)
    password = secrets.token_hex(32)
    with CONFIG.open("x", encoding="utf-8") as stream:
        CONFIG.chmod(0o600)
        stream.write(f"NEO4J_URI={URI}\nNEO4J_USERNAME=neo4j\nNEO4J_PASSWORD={password}\n")
    result = run("neo4j-admin", "dbms", "set-initial-password", password, capture_output=True)
    if result.returncode:
        raise RuntimeError("Password setup failed")


def start():
    from dotenv import dotenv_values
    from neo4j import GraphDatabase
    from neo4j.exceptions import ServiceUnavailable

    if not CONFIG.is_file():
        raise ValueError("Initialize first")
    for port in (17474, 17687):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", port))
    run("neo4j", "start", check=True)
    password = dotenv_values(CONFIG, interpolate=False)["NEO4J_PASSWORD"]
    with GraphDatabase.driver(URI, auth=("neo4j", password)) as driver:
        for _ in range(60):
            try:
                driver.verify_connectivity()
                print("Local lab ready")
                return
            except ServiceUnavailable:
                time.sleep(1)
    raise RuntimeError("Startup timeout")


def inspect_graph(password):
    from neo4j import GraphDatabase

    from backend.app.core.config import get_settings
    from backend.app.repositories.catalogue import CatalogueRepository
    from backend.app.services.graph_service import GRAPH_SCHEMA

    snapshot = CatalogueRepository(get_settings().catalogue_path).snapshot()
    generation = f"{GRAPH_SCHEMA}:{snapshot.generation}"
    with (
        GraphDatabase.driver(URI, auth=("neo4j", password)) as driver,
        driver.session(database="neo4j") as session,
    ):
        expected = {"career_graph_entity_uid", "career_graph_generation_uid"}
        for query in (
            "SHOW CONSTRAINTS WHERE type = 'UNIQUENESS'",
            "SHOW INDEXES WHERE state = 'ONLINE'",
        ):
            names = {row["name"] for row in session.run(query)}
            if not expected <= names:
                raise ValueError("Missing constraints or indexes")
        print("Both UID constraints and backing indexes verified")
        print("flowchart LR")
        for i, code in enumerate(("29-1141.00", "15-1252.00", "17-2021.00")):
            rows = session.run(
                """
                MATCH (o:Occupation {generation:$g, occupation_id:$code})
                  -[r:HAS_ESSENTIAL_SKILL|HAS_TRANSFERABLE_SKILL]->(s:Skill {generation:$g})
                WHERE r.generation=$g AND r.scale_id='IM' AND r.recommend_suppress=false
                RETURN o.title AS title, s.name AS skill, r.value AS score, r.source_row AS line,
                       r.source_file AS file, s.element_id AS id
                ORDER BY score DESC, skill LIMIT 3
            """,
                g=generation,
                code=code,
            ).data()
            if not rows:
                raise ValueError("Missing skills")
            for r in rows:
                key = r["id"].replace(".", "_")
                print(f'O{i}["{r["title"]}"] -->|{r["score"]}| S{key}["{r["skill"]}"]')
                print(f"%% {code} {r['file']} row {r['line']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["init", "start", "stop", "import", "verify", "skills"])
    action = parser.parse_args().action
    os.umask(0o077)
    if ROOT.resolve() != ROOT or HOME.is_symlink() or CONFIG.is_symlink():
        parser.error("Use an isolated project-local directory")
    try:
        if action == "init":
            initialize()
        elif action == "start":
            start()
        elif action == "stop":
            run("neo4j", "stop", check=True)
        else:
            from dotenv import dotenv_values

            config = dotenv_values(CONFIG, interpolate=False)
            if (
                config.get("NEO4J_URI") != URI
                or config.get("NEO4J_USERNAME") != "neo4j"
                or len(config.get("NEO4J_PASSWORD") or "") != 64
            ):
                raise ValueError("Invalid lab configuration")
            if action == "skills":
                inspect_graph(config["NEO4J_PASSWORD"])
                return
            command = (
                ["scripts.build_graph", "--import-neo4j"]
                if action == "import"
                else ["evaluation.verify", "--neo4j"]
            )
            subprocess.run(
                [sys.executable, "-m", *command],
                cwd=PROJECT_ROOT,
                env=dict(
                    os.environ,
                    **{k: config[k] for k in ("NEO4J_URI", "NEO4J_USERNAME", "NEO4J_PASSWORD")},
                ),
                check=True,
            )
    except Exception:
        parser.error("Lab operation failed. Check archives, setup, driver, ports and local logs.")


if __name__ == "__main__":
    main()
