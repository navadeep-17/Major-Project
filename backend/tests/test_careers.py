"""Read-only browsing with reviewed synthetic data; no downloads or private profiles."""

import copy
import hashlib
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import PROJECT_ROOT, Settings
from backend.app.main import create_app
from scripts.import_onet import build_catalogue


def digest(value):
    return hashlib.sha256(value).hexdigest()


@pytest.fixture
def records():
    tables = json.loads(
        (Path(__file__).parent / "fixtures/onet31_synthetic.json").read_text(encoding="utf-8")
    )
    source = {
        "publisher": "USDOL/ETA",
        "release": "31.0",
        "release_date": "August 2026",
        "source_url": "https://www.onetcenter.org/dl_files/database/db_31_0_text.zip",
        "archive_sha256": "0" * 64,
        "retrieved_at": "2026-10-11",
        "jurisdiction": "US",
        "india_pathway_applicability": "unassessed",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
    }
    result, _, _, _ = build_catalogue(tables, source)
    for identifier, title in [
        ("27-0000.00", "Alpha art fixture"),
        ("19-0000.00", "alpha art fixture"),
    ]:
        record = copy.deepcopy(result[1])
        record.update(occupation_id=identifier, title=title, description=None)
        result.append(record)
    return result


def publish(root, records, change_manifest=None):
    content = b"".join(json.dumps(row).encode() + b"\n" for row in records)
    manifest = {
        "schema_version": "1",
        "source": records[0]["source"],
        "attribution": "Synthetic fixture only; not occupational evidence.",
        "outputs": {"catalogue.jsonl": {"sha256": digest(content), "bytes": len(content)}},
        "source_files": {"Occupation Data.txt": {"rows": len(records)}},
    }
    if change_manifest:
        change_manifest(manifest)
    payload = json.dumps(manifest).encode()
    generation = digest(payload)
    folder = root / generation
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "manifest.json").write_bytes(payload)
    (folder / "catalogue.jsonl").write_bytes(content)
    (root / "CURRENT.json").write_text(
        json.dumps(
            {
                "generation": generation,
                "manifest_sha256": generation,
            }
        ),
        encoding="utf-8",
    )
    return folder


@pytest.fixture
def client(tmp_path, records):
    publish(tmp_path, records)
    with TestClient(create_app(Settings(_env_file=None, catalogue_path=tmp_path))) as client:
        yield client


def test_search_order_pagination_and_counts(client):
    body = client.get("/careers?page_size=2").json()
    assert body["total"] == 4 and body["total_pages"] == 2
    assert body["page"] == 1 and body["page_size"] == 2
    assert body["has_next"] is True and body["has_previous"] is False
    assert [row["occupation_id"] for row in body["items"]] == ["19-0000.00", "27-0000.00"]
    second = client.get("/careers?page_size=2&page=2").json()
    assert [row["occupation_id"] for row in second["items"]] == ["11-0000.00", "29-0000.00"]
    assert second["has_next"] is False and second["has_previous"] is True
    assert client.get("/careers?page=9").json()["items"] == []
    assert client.get("/careers?q=  ALPHA   art  ").json()["total"] == 2
    assert client.get("/careers?q=29-0000").json()["total"] == 1
    empty = client.get("/careers?q=nonexistent").json()
    assert empty["items"] == [] and empty["total_pages"] == 0
    assert not empty["has_next"] and not empty["has_previous"]
    assert client.get("/careers?q=  ").json()["total"] == 4


@pytest.mark.parametrize(
    "query", ["page=0", "page=1000001", "page=no", "page_size=0", "page_size=51", "q=" + "a" * 121]
)
def test_invalid_queries(client, query):
    assert client.get("/careers?" + query).status_code == 422


def test_detail_provenance_nulls_and_flags(client):
    body = client.get("/careers/11-0000.00").json()
    career = body["career"]
    assert career["source"]["release"] == "31.0"
    assert career["source"]["india_pathway_applicability"] == "unassessed"
    assert career["career_interest_types"][0]["description"] is None
    assert career["essential_skills"][0]["standard_error"] is None
    assert career["essential_skills"][0]["recommend_suppress"] is False
    assert career["software_skills"][0]["in_demand"] is True
    assert career["essential_skills"][0]["source_row"] == 2
    assert body["generation"] and body["attribution"]
    missing = client.get("/careers/29-0000.00").json()["career"]
    assert missing["essential_skills"] is None and missing["software_skills"] is None
    assert client.get("/careers/19-0000.00").json()["career"]["description"] is None


@pytest.mark.parametrize("identifier", ["99-9999.99", "not-an-id"])
def test_unknown_ids(client, identifier):
    response = client.get("/careers/" + identifier)
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "career_not_found"


def test_lazy_loading_and_missing_catalogue_do_not_break_existing_routes(tmp_path):
    app = create_app(Settings(_env_file=None, catalogue_path=tmp_path))
    assert app.state.catalogue._snapshot is None and list(tmp_path.iterdir()) == []
    with TestClient(app) as client:
        for route in ["/careers", "/careers/29-0000.00"]:
            response = client.get(route)
            assert response.status_code == 503
            assert response.json()["detail"]["code"] == "catalogue_missing"
        assert client.get("/health").status_code == 200
        assert client.post("/profiles/validate", json={}).json()["persisted"] is False
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "damage",
    [
        "pointer",
        "traversal",
        "manifest",
        "checksum",
        "json",
        "duplicate",
        "missing_title",
        "extra_field",
        "schema",
        "source",
        "count",
        "missing_file",
    ],
)
def test_corrupt_catalogue_is_a_clear_503(tmp_path, records, damage):
    if damage == "duplicate":
        records.append(copy.deepcopy(records[0]))
    if damage == "missing_title":
        del records[0]["title"]
    if damage == "extra_field":
        records[0]["invented"] = True
    if damage == "source":
        records[1]["source"]["publisher"] = "Conflicting source"

    def change(manifest):
        if damage == "schema":
            manifest["schema_version"] = "future"
        if damage == "count":
            manifest["source_files"]["Occupation Data.txt"]["rows"] = 99

    folder = publish(tmp_path, records, change)
    if damage == "pointer":
        (tmp_path / "CURRENT.json").write_text("[]", encoding="utf-8")
    if damage == "traversal":
        (tmp_path / "CURRENT.json").write_text('{"generation":"../outside"}', encoding="utf-8")
    if damage == "manifest":
        (folder / "manifest.json").write_text("{}", encoding="utf-8")
    if damage == "checksum":
        catalogue = folder / "catalogue.jsonl"
        catalogue.write_bytes(
            catalogue.read_bytes().replace(
                b"Fixture coordinator",
                b"Changed coordinator",
            )
        )
    if damage == "json":
        (folder / "catalogue.jsonl").write_bytes(b"broken\n")
    if damage == "missing_file":
        (folder / "catalogue.jsonl").unlink()
    with TestClient(create_app(Settings(_env_file=None, catalogue_path=tmp_path))) as client:
        for _ in range(2):
            response = client.get("/careers")
            assert response.status_code == 503
            assert response.json()["detail"]["code"] == "catalogue_corrupt"
        assert client.get("/health").status_code == 200


def test_cached_index_and_new_generation_recovery(client, tmp_path, records, monkeypatch):
    repository = client.app.state.catalogue
    original = repository._load
    calls = []

    def counted(*args):
        calls.append(True)
        return original(*args)

    monkeypatch.setattr(repository, "_load", counted)
    for _ in range(3):
        assert client.get("/careers?q=fixture").status_code == 200
        assert client.get("/careers/11-0000.00").status_code == 200
    assert len(calls) == 1
    snapshot = repository.snapshot()
    snapshot.path.write_bytes(b"broken\n")
    assert client.get("/careers").status_code == 503
    assert client.get("/careers").status_code == 503
    assert len(calls) == 2
    records[0]["title"] = "Replacement fixture"
    publish(tmp_path, records)
    assert client.get("/careers?q=replacement").json()["total"] == 1
    assert len(calls) == 3


def test_catalogue_path_resolves_from_repository_root(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    assert Settings(_env_file=None, catalogue_path="data/processed/onet-31.0").catalogue_path == (
        PROJECT_ROOT / "data/processed/onet-31.0"
    )


def test_source_zero_false_and_suppression_are_not_unknown(tmp_path, records):
    records[0]["essential_skills"][0].update(
        n=0,
        standard_error=0.0,
        recommend_suppress=True,
        not_relevant=False,
    )
    publish(tmp_path, records)
    with TestClient(create_app(Settings(_env_file=None, catalogue_path=tmp_path))) as client:
        row = client.get("/careers/11-0000.00").json()["career"]["essential_skills"][0]
        assert row["n"] == 0 and row["standard_error"] == 0.0
        assert row["recommend_suppress"] is True and row["not_relevant"] is False
        assert row["value"] == 3.0  # API retains observation even when UI withholds it.


def test_a_family_narrows_the_list_and_every_family_stays_counted(client):
    everything = client.get("/careers").json()
    assert everything["family"] is None
    assert [(f["code"], f["count"]) for f in everything["families"]] == [
        ("11", 1),
        ("19", 1),
        ("27", 1),
        ("29", 1),
    ]
    arts = client.get("/careers?family=27").json()
    assert [row["occupation_id"] for row in arts["items"]] == ["27-0000.00"]
    assert arts["total"] == 1 and arts["families"] == everything["families"]
    # The search decides which families are worth offering.
    found = client.get("/careers?q=alpha art&family=19").json()
    assert found["total"] == 1 and [f["code"] for f in found["families"]] == ["19", "27"]
    assert client.get("/careers?family=99").json()["items"] == []
    assert client.get("/careers?family=art").status_code == 422
