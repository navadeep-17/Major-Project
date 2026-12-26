"""Check every fact in the occupational graph, and optionally its copy in a local Neo4j."""

import argparse
import json
from collections import Counter
from urllib.parse import urlsplit

from backend.app.core.config import get_settings
from backend.app.repositories.catalogue import CatalogueRepository
from backend.app.services import graph_service
from backend.app.services.context_graph import VERSION


def check_graph(graph):
    nodes = {n["uid"]: n for n in graph.nodes}
    edges = set()
    for e in graph.relationships:
        props = e["properties"]
        if (
            e["uid"] in edges
            or nodes[e["source_uid"]]["kind"] != "Occupation"
            or e["target_uid"] not in nodes
            or not props["source_file"]
            or props["source_row"] < 2
        ):
            raise ValueError("Invalid graph observation")
        edges.add(e["uid"])
    if len(nodes) != len(graph.nodes):
        raise ValueError("Duplicate entity")
    return {**graph.report(), "entities": dict(Counter(n["kind"] for n in graph.nodes))}


def properties(row):
    return {k: v for k, v in row.items() if v is not None}


def verify_database(driver, graph, database):
    """Stream and compare all imported properties, endpoints and observation IDs."""
    generation = graph.metadata["graph_generation"]
    nodes = {n["uid"]: n for n in graph.nodes}
    edges = {e["uid"]: e for e in graph.relationships}
    with driver.session(database=database) as session:
        meta = session.run(
            "MATCH (g:CareerGraphGeneration {uid:$g}) RETURN properties(g) AS m", g=generation
        ).single(strict=True)["m"]
        if (
            any(meta.get(k) != v for k, v in graph.metadata.items() if k != "source")
            or meta["node_count"] != len(nodes)
            or meta["relationship_count"] != len(edges)
            or any(meta.get("source_" + k) != v for k, v in graph.metadata["source"].items())
        ):
            raise ValueError("Generation mismatch")
        for row in session.run(
            "MATCH (n:CareerGraphEntity {generation:$g}) "
            "RETURN properties(n) AS n, labels(n) AS kinds",
            g=generation,
        ):
            n = row["n"]
            if properties(nodes.pop(n["uid"])) != n or n["kind"] not in row["kinds"]:
                raise ValueError("Entity mismatch")
        for row in session.run(
            """MATCH (a)-[r {generation:$g}]->(b)
            RETURN a.uid AS a,b.uid AS b,type(r) AS kind,properties(r) AS p""",
            g=generation,
        ):
            props = row["p"]
            edge = edges.pop(props.pop("uid"))
            if (row["a"], row["b"], row["kind"], props) != (
                edge["source_uid"],
                edge["target_uid"],
                edge["type"],
                dict(properties(edge["properties"]), generation=generation),
            ):
                raise ValueError("Observation mismatch")
    if nodes or edges:
        raise ValueError("Missing graph records")
    if graph.metadata["graph_generation"] == VERSION:
        return  # The next check follows catalogue links only.
    for code in ("29-1141.00", "15-1252.00", "17-2021.00"):
        rows = graph_service.occupation_connections(
            driver, graph.metadata["catalogue_generation"], code, database
        )
        expected = {
            e["uid"]
            for e in graph.relationships
            if e["source_uid"] == f"{generation}:occupation:{code}"
        }
        if not expected or {r["observation"]["uid"] for r in rows} != expected:
            raise ValueError("Traversal mismatch")


def neo(settings, graph, database):
    uri = urlsplit(settings.neo4j_uri)
    if not (
        uri.scheme in {"bolt", "bolt+s", "bolt+ssc"}
        and uri.hostname in {"127.0.0.1", "::1", "localhost"}
        and settings.neo4j_username
        and settings.neo4j_password.get_secret_value()
    ):
        return "blocked: configure an authorized local direct Bolt connection"
    from neo4j import GraphDatabase

    with GraphDatabase.driver(
        settings.neo4j_uri,
        auth=(settings.neo4j_username, settings.neo4j_password.get_secret_value()),
    ) as driver:
        driver.verify_connectivity()
        for layer in (graph, graph_service.context_layer(graph)):
            verify_database(driver, layer, database)
    return "verified"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", default="neo4j")
    parser.add_argument("--neo4j", action="store_true")
    args = parser.parse_args()
    settings = get_settings()
    repo = CatalogueRepository(settings.catalogue_path)
    snapshot = repo.snapshot()
    graph = graph_service.graph_from_snapshot(snapshot)
    print(json.dumps(check_graph(graph)), flush=True)
    if args.neo4j:
        try:
            status = neo(settings, graph, args.database)
        except Exception:
            parser.error("Neo4j connection or integrity check failed")
        print("Neo4j", status, flush=True)


if __name__ == "__main__":
    main()
