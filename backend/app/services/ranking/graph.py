"""Screened observation index shared by graph training and career explanations."""

from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache

from backend.app.repositories.catalogue import CatalogueUnavailable
from backend.app.repositories.occupation_facts import label_key
from backend.app.services.graph_service import graph_from_snapshot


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
def _graph_index(repository, generation):
    snapshot = repository.snapshot()
    if snapshot.generation != generation:
        raise CatalogueUnavailable("catalogue_corrupt")
    try:
        return GraphIndex.build(graph_from_snapshot(snapshot))
    except (OSError, ValueError, KeyError) as exc:
        raise CatalogueUnavailable("catalogue_corrupt") from exc
