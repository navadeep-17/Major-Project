"""Report the occupational graph, or copy both of its layers into Neo4j to browse them.

Ranking never reads Neo4j. The database is a view of the same facts.
"""

import argparse
import json
import sys

from backend.app.core.config import get_settings
from backend.app.repositories.catalogue import CatalogueUnavailable
from backend.app.services.graph_service import build_graph, context_layer, import_graph


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--import-neo4j", action="store_true", help="Write to configured Neo4j")
    parser.add_argument("--database", default="neo4j", help="Target Neo4j database")
    args = parser.parse_args(argv)
    settings = get_settings()
    try:
        graph = build_graph(settings.catalogue_path)
    except CatalogueUnavailable as exc:
        print(f"Catalogue unavailable: {exc.code}. Import O*NET first.", file=sys.stderr)
        return 1
    print(json.dumps(graph.report(), indent=2))
    if not args.import_neo4j:
        print("Dry run only; no graph database contacted.")
        return 0

    if not (
        settings.neo4j_uri
        and settings.neo4j_username
        and settings.neo4j_password.get_secret_value()
    ):
        print("Configure backend Neo4j credentials in .env first.", file=sys.stderr)
        return 1
    try:
        from neo4j import GraphDatabase
    except ImportError:
        print("Install the optional graph dependency before importing.", file=sys.stderr)
        return 1
    from neo4j.exceptions import DriverError, Neo4jError

    try:
        with GraphDatabase.driver(
            settings.neo4j_uri,
            auth=(settings.neo4j_username, settings.neo4j_password.get_secret_value()),
        ) as driver:
            driver.verify_connectivity()
            for layer in (graph, context_layer(graph)):
                import_graph(driver, layer, database=args.database)
                print(len(layer.nodes), "nodes", len(layer.relationships), "links")
    except (DriverError, Neo4jError, ValueError):
        # Do not echo URLs, credentials or server diagnostics.
        print("Neo4j import failed. Check local configuration and permissions.", file=sys.stderr)
        return 1
    print("Graph imported successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
