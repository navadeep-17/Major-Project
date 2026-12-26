"""Graph construction tests use the repository's reviewed synthetic catalogue."""

import json
from unittest.mock import MagicMock

import pytest

from backend.app.repositories.catalogue import CatalogueUnavailable
from backend.app.services import graph_service
from backend.app.services.graph_service import (
    RELATIONSHIPS,
    build_graph,
    import_graph,
    occupation_connections,
)
from backend.tests import test_careers
from backend.tests.test_careers import publish
from scripts import build_graph as cli

records = test_careers.records


def test_graph_preserves_entities_and_observations(tmp_path, records):
    publish(tmp_path, records[:2])
    graph = build_graph(tmp_path)
    assert graph == build_graph(tmp_path)
    assert graph.report()["nodes"] == 8
    assert graph.report()["relationships"] == 6
    assert set(graph.report()["relationship_counts"].values()) == {1}
    assert graph.metadata["source"]["jurisdiction"] == "US"
    nodes = {node["uid"]: node for node in graph.nodes}
    for edge in graph.relationships:
        assert edge["source_uid"] in nodes and edge["target_uid"] in nodes
        assert edge["properties"]["source_row"] == 2
        assert nodes[edge["source_uid"]]["kind"] == "Occupation"
    missing = next(n for n in graph.nodes if n.get("occupation_id") == "29-0000.00")
    assert set(missing["missing_families"]) == set(RELATIONSHIPS)
    skill = next(e for e in graph.relationships if e["type"] == "HAS_ESSENTIAL_SKILL")
    assert skill["properties"]["value"] == 3.0
    assert skill["properties"]["scale_id"] == "IM"
    assert skill["properties"]["standard_error"] is None
    assert skill["properties"]["recommend_suppress"] is False
    software = next(n for n in graph.nodes if n["kind"] == "Software")
    assert software["name"] == "Fixture editor"
    assert "student" not in {n["kind"].lower() for n in graph.nodes}


def test_multiple_scales_share_entity_not_observation(tmp_path, records):
    skill = records[0]["essential_skills"][0]
    records[0]["essential_skills"].append(
        {**skill, "scale_id": "LV", "scale_name": "Level", "source_row": 3}
    )
    publish(tmp_path, records[:2])
    graph = build_graph(tmp_path)
    edges = [e for e in graph.relationships if e["type"] == "HAS_ESSENTIAL_SKILL"]
    assert len(edges) == 2 and edges[0]["target_uid"] == edges[1]["target_uid"]
    assert edges[0]["uid"] != edges[1]["uid"]


def test_generation_isolation_and_missing_catalogue(tmp_path, records):
    with pytest.raises(CatalogueUnavailable):
        build_graph(tmp_path)
    publish(tmp_path, records[:2])
    first = build_graph(tmp_path)
    records[0]["title"] += " edited"
    publish(tmp_path, records[:2])
    second = build_graph(tmp_path)
    assert first.metadata["graph_generation"] != second.metadata["graph_generation"]
    assert not {n["uid"] for n in first.nodes} & {n["uid"] for n in second.nodes}


def test_neo4j_import_uses_transaction_and_parameterized_batches(tmp_path, records):
    publish(tmp_path, records[:2])
    graph = build_graph(tmp_path)
    driver = MagicMock()
    session = driver.session.return_value.__enter__.return_value
    tx = MagicMock()
    tx.run.return_value.single.return_value = {"count": 1}
    session.execute_write.side_effect = lambda callback, data: callback(tx, data)
    import_graph(driver, graph)
    assert session.run.call_count == 2
    assert session.execute_write.call_count == 1
    relationship_calls = [c for c in tx.run.call_args_list if "RETURN count(r)" in c.args[0]]
    assert len(relationship_calls) == 6
    assert all(len(c.kwargs["rows"]) == 1 for c in relationship_calls)
    tx.run.return_value.single.return_value = {"count": 0}
    with pytest.raises(ValueError, match="endpoints"):
        import_graph(driver, graph)


def test_query_uses_explicit_generation():
    driver = MagicMock()
    session = driver.session.return_value.__enter__.return_value
    session.run.return_value = []
    assert occupation_connections(driver, "generation", "11-0000.00") == []
    assert session.run.call_args.kwargs["uid"] == "onet-graph-v1:generation:occupation:11-0000.00"


def test_dry_run_never_connects(tmp_path, records, monkeypatch, capsys):
    publish(tmp_path, records[:2])
    monkeypatch.setenv("CATALOGUE_PATH", str(tmp_path))
    cli.get_settings.cache_clear()
    try:
        assert cli.main([]) == 0
        output = capsys.readouterr().out
        report = json.loads(output[: output.rfind("\nDry run")])
        assert report["relationships"] == 6
    finally:
        cli.get_settings.cache_clear()


def test_context_layer_points_into_the_catalogue_layer(tmp_path, records, monkeypatch):
    publish(tmp_path, records[:2])
    base = build_graph(tmp_path)
    row = dict(source_file="f.txt", date=None)
    data = dict(
        nodes={
            "Knowledge:k": dict(kind="Knowledge", name="Law"),
            "Task:1": dict(kind="Task", name="Draft a will."),
            "DWA:d": dict(kind="DWA", name="Draft documents."),
            "Occupation:29-0000.00": dict(kind="Occupation", name="Related"),
        },
        rows={
            "11-0000.00": [
                dict(row, key="Knowledge:k", source_row=2),
                dict(row, key="Task:1", source_row=3),
                dict(row, key="DWA:d", source_row=4, task_id="1"),
                dict(row, key="Occupation:29-0000.00", source_row=5),
            ]
        },
    )
    monkeypatch.setattr(graph_service, "context_graph", lambda: data)
    layer = graph_service.context_layer(base)
    known = {n["uid"] for n in (*base.nodes, *layer.nodes)}
    assert len(layer.nodes) == 3 and len(layer.relationships) == 4
    assert all(e["source_uid"] in known and e["target_uid"] in known for e in layer.relationships)
    activity = next(e for e in layer.relationships if e["type"] == "MAPS_TO_DWA")
    assert activity["source_uid"].endswith(":Task:1")
    data["rows"]["11-0000.00"].append(dict(row, key="Knowledge:k", source_row=2))
    with pytest.raises(ValueError, match="Duplicate"):
        graph_service.context_layer(base)
