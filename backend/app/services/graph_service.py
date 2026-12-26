"""Versioned occupational graph construction and optional Neo4j access.

Only validated catalogue facts enter the graph. No student nodes or interactions.
"""

from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256

from backend.app.repositories.catalogue import CatalogueRepository, CatalogueUnavailable, Snapshot
from backend.app.repositories.occupation_facts import label_key
from backend.app.services.context_graph import TYPES, VERSION
from backend.app.services.context_graph import graph as context_graph

GRAPH_SCHEMA = "onet-graph-v1"
ENTITY_KINDS = {
    "career_interest_types": "Interest",
    "specific_interest_areas": "Interest",
    "essential_skills": "Skill",
    "transferable_skills": "Skill",
    "work_activities": "Activity",
}
RELATIONSHIPS = {
    "career_interest_types": "HAS_CAREER_INTEREST",
    "specific_interest_areas": "HAS_SPECIFIC_INTEREST",
    "essential_skills": "HAS_ESSENTIAL_SKILL",
    "transferable_skills": "HAS_TRANSFERABLE_SKILL",
    "work_activities": "HAS_WORK_ACTIVITY",
    "software_skills": "USES_SOFTWARE",
}


@dataclass(frozen=True)
class OccupationalGraph:
    metadata: dict
    nodes: tuple[dict, ...]
    relationships: tuple[dict, ...]

    def report(self):
        return {
            **self.metadata,
            "nodes": len(self.nodes),
            "relationships": len(self.relationships),
            "relationship_counts": {
                kind: sum(edge["type"] == kind for edge in self.relationships)
                for kind in RELATIONSHIPS.values()
            },
        }


def graph_from_snapshot(snapshot: Snapshot) -> OccupationalGraph:
    """Convert one validated immutable catalogue generation, retaining every observation."""
    namespace = f"{GRAPH_SCHEMA}:{snapshot.generation}"
    nodes, edges = {}, {}

    def add_node(key, props):
        uid = f"{namespace}:{key}"
        row = {"uid": uid, "generation": namespace, **props}
        if uid in nodes and nodes[uid] != row:
            raise ValueError(f"Conflicting graph entity: {key}")
        nodes[uid] = row
        return uid

    for summary in sorted(snapshot.summaries, key=lambda item: item.occupation_id):
        career = snapshot.detail(summary.occupation_id)
        occupation = add_node(
            f"occupation:{career.occupation_id}",
            {
                "kind": "Occupation",
                "occupation_id": career.occupation_id,
                "title": career.title,
                "description": career.description,
                "source_file": career.source_file,
                "missing_families": [
                    field for field in RELATIONSHIPS if getattr(career, field) is None
                ],
            },
        )
        for family, kind in RELATIONSHIPS.items():
            for observation in getattr(career, family) or []:
                info = observation.model_dump(mode="json")
                element_id = info.pop("element_id")
                name, description = info.pop("name"), info.pop("description")
                if family == "software_skills":
                    example = info.pop("workplace_example")
                    key = sha256(example.encode("utf-8")).hexdigest()
                    target = add_node(
                        f"software:{element_id}:{key}",
                        {
                            "kind": "Software",
                            "element_id": element_id,
                            "name": example,
                            "category": name,
                            "description": description,
                        },
                    )
                else:
                    target = add_node(
                        f"element:{element_id}",
                        {
                            "kind": ENTITY_KINDS[family],
                            "element_id": element_id,
                            "name": name,
                            "description": description,
                        },
                    )
                # Source rows distinguish multiple scales and observations for one entity.
                identity = f"{occupation}:{family}:{info['source_row']}:{target}"
                uid = sha256(identity.encode("utf-8")).hexdigest()
                if uid in edges:
                    raise ValueError("Duplicate graph observation")
                edges[uid] = {
                    "uid": uid,
                    "generation": namespace,
                    "source_uid": occupation,
                    "target_uid": target,
                    "type": kind,
                    "properties": info,
                }

    return OccupationalGraph(
        metadata={
            "graph_schema": GRAPH_SCHEMA,
            "graph_generation": namespace,
            "catalogue_generation": snapshot.generation,
            "source": snapshot.source.model_dump(mode="json"),
            "attribution": snapshot.attribution,
        },
        nodes=tuple(nodes[key] for key in sorted(nodes)),
        relationships=tuple(edges[key] for key in sorted(edges)),
    )


def context_layer(base):
    """Knowledge areas, tasks and activities as graph rows that point into the base layer."""
    data = context_graph()
    generation = base.metadata["graph_generation"]

    def uid(key):
        kind, name = key.split(":", 1)
        return f"{generation}:occupation:{name}" if kind == "Occupation" else f"{VERSION}:{key}"

    nodes = tuple(
        dict(uid=uid(key), generation=VERSION, **node)
        for key, node in data["nodes"].items()
        if node["kind"] != "Occupation"
    )
    edges = tuple(
        dict(
            uid=sha256(f"{VERSION}:{r['source_file']}:{r['source_row']}".encode()).hexdigest(),
            generation=VERSION,
            source_uid=uid("Task:" + r["task_id"] if "task_id" in r else "Occupation:" + code),
            target_uid=uid(r["key"]),
            type=TYPES[data["nodes"][r["key"]]["kind"]],
            properties=dict(**r, release="31.0", occupation_id=code),
        )
        for code, rows in data["rows"].items()
        for r in rows
    )
    if len({e["uid"] for e in edges}) != len(edges):
        raise ValueError("Duplicate graph observation")
    source = base.metadata["source"]
    catalogue = base.metadata["catalogue_generation"]
    return OccupationalGraph(
        dict(graph_generation=VERSION, catalogue_generation=catalogue, source=source), nodes, edges
    )


@dataclass(frozen=True)
class GraphIndex:
    graph: object
    nodes: dict
    incoming: dict
    label_keys: dict

    @classmethod
    def build(cls, graph):
        incoming = defaultdict(list)
        nodes = {node["uid"]: node for node in graph.nodes}
        for edge in graph.relationships:
            props = edge["properties"]
            if props.get("recommend_suppress") is True or props.get("not_relevant") is True:
                continue
            # Rating values gate observations; incompatible scales are never added together.
            if edge["type"] != "USES_SOFTWARE":
                scale, minimum = ("OI", 4) if "INTEREST" in edge["type"] else ("IM", 3)
                if props.get("scale_id") != scale or props.get("value", 0) < minimum:
                    continue
            incoming[edge["target_uid"]].append(edge)
        labels = {uid: node["name"] for uid, node in nodes.items() if "name" in node}
        return cls(
            graph,
            nodes,
            dict(incoming),
            {uid: label_key(name) for uid, name in labels.items()},
        )


@lru_cache(maxsize=1)
def graph_index(repository, generation):
    snapshot = repository.snapshot()
    if snapshot.generation != generation:
        raise CatalogueUnavailable("catalogue_corrupt")
    try:
        return GraphIndex.build(graph_from_snapshot(snapshot))
    except (OSError, ValueError, KeyError) as exc:
        raise CatalogueUnavailable("catalogue_corrupt") from exc


def build_graph(catalogue_path):
    return graph_from_snapshot(CatalogueRepository(catalogue_path).snapshot())


def _batches(rows, size=1000):
    for start in range(0, len(rows), size):
        yield rows[start : start + size]


def _write_graph(tx, graph):
    # Stable identifiers and a metadata lock keep managed transaction retries idempotent.
    generation = graph.metadata["graph_generation"]
    tx.run(
        """
        MERGE (g:CareerGraphGeneration {uid: $generation})
        SET g += $metadata
        """,
        generation=generation,
        metadata={
            **{k: v for k, v in graph.metadata.items() if k != "source"},
            **{f"source_{k}": v for k, v in graph.metadata["source"].items()},
        },
    ).consume()

    for kind in ("Skill", "Interest", "Activity", "Software", *TYPES):
        rows = [node for node in graph.nodes if node["kind"] == kind]
        # Labels are from this fixed whitelist, never from student or catalogue text.
        for batch in _batches(rows):
            tx.run(
                f"""
                UNWIND $rows AS row
                MERGE (n:CareerGraphEntity {{uid: row.uid}})
                SET n:{kind}
                SET n += row
                """,
                rows=batch,
            ).consume()

    for kind in (*RELATIONSHIPS.values(), *TYPES.values()):
        rows = [edge for edge in graph.relationships if edge["type"] == kind]
        for batch in _batches(rows):
            result = tx.run(
                f"""
                UNWIND $rows AS row
                MATCH (a:CareerGraphEntity {{uid: row.source_uid}})
                MATCH (b:CareerGraphEntity {{uid: row.target_uid}})
                MERGE (a)-[r:{kind} {{uid: row.uid}}]->(b)
                SET r += row.properties, r.generation = row.generation
                RETURN count(r) AS count
                """,
                rows=batch,
            )
            if result.single()["count"] != len(batch):
                raise ValueError("Graph import did not resolve all observation endpoints")
    tx.run(
        """
        MATCH (g:CareerGraphGeneration {uid: $generation})
        SET g.node_count = $nodes, g.relationship_count = $relationships
        """,
        generation=generation,
        nodes=len(graph.nodes),
        relationships=len(graph.relationships),
    ).consume()


def import_graph(driver, graph, database="neo4j"):
    """Explicitly import a graph in one transaction; old generations stay isolated."""
    with driver.session(database=database) as session:
        session.run(
            "CREATE CONSTRAINT career_graph_entity_uid IF NOT EXISTS "
            "FOR (n:CareerGraphEntity) REQUIRE n.uid IS UNIQUE"
        ).consume()
        session.run(
            "CREATE CONSTRAINT career_graph_generation_uid IF NOT EXISTS "
            "FOR (g:CareerGraphGeneration) REQUIRE g.uid IS UNIQUE"
        ).consume()
        session.execute_write(_write_graph, graph)


def occupation_connections(driver, catalogue_generation, occupation_id, database="neo4j"):
    """Query only the explicitly selected graph version; no fallback to stale data."""
    generation = f"{GRAPH_SCHEMA}:{catalogue_generation}"
    with driver.session(database=database) as session:
        records = session.run(
            """
            MATCH (g:CareerGraphGeneration {uid: $generation})
            MATCH (o:CareerGraphEntity:Occupation {uid: $uid})
            OPTIONAL MATCH (o)-[r]->(target:CareerGraphEntity {generation: $generation})
            WHERE r.generation = $generation AND type(r) IN $kinds
            RETURN properties(g) AS source, properties(o) AS occupation,
                   type(r) AS relationship, properties(r) AS observation,
                   properties(target) AS entity
            ORDER BY relationship, target.uid, r.uid
            """,
            generation=generation,
            uid=f"{generation}:occupation:{occupation_id}",
            kinds=list(RELATIONSHIPS.values()),
        )
        return [row.data() for row in records]
