"""Importer regression checks use reviewed synthetic tables, never network access."""

import csv
import io
import json
import zipfile
from pathlib import Path

import pytest

from scripts import import_onet as importer


@pytest.fixture
def tables():
    return json.loads(
        (Path(__file__).parent / "fixtures/onet31_synthetic.json").read_text(encoding="utf-8")
    )


def archive_at(path, tables, mutate=None):
    with zipfile.ZipFile(path, "w") as archive:
        for name, rows in tables.items():
            stream = io.StringIO(newline="")
            writer = csv.writer(stream, delimiter="\t")
            headers = list(rows[0]) if rows else importer.HEADERS[name]
            writer.writerow(headers)
            writer.writerows([row[key] for key in headers] for row in rows)
            text = stream.getvalue()
            if mutate:
                text = mutate(name, text)
            archive.writestr(f"db_31_0_text/{name}", text)
    return path


@pytest.fixture
def source(tmp_path, tables, monkeypatch):
    archive = archive_at(tmp_path / "synthetic.zip", tables)
    monkeypatch.setattr(importer, "ARCHIVE_SHA256", importer.digest(archive.read_bytes()))
    return archive


def test_normalization_preserves_unknowns_source_and_original_scales(tables):
    provenance = {"kind": "synthetic_fixture"}
    records, elements, scales, report = importer.build_catalogue(tables, provenance)
    assert report["status"] == "validated"
    assert report["source_record_counts"] == report["imported_record_counts"]
    assert len(records) == 2
    assert records[0]["description"] == "Synthetic occupation for parser tests."
    assert records[0]["source"] == provenance
    skill = records[0]["essential_skills"][0]
    assert skill["value"] == 3.0 and skill["scale_id"] == "IM"
    assert skill["n"] == 8 and skill["standard_error"] is None
    assert skill["not_relevant"] is None and skill["recommend_suppress"] is False
    assert skill["source_file"] == "Essential Skills.txt" and skill["source_row"] == 2
    assert records[0]["software_skills"][0]["in_demand"] is True
    assert records[1]["essential_skills"] is None
    assert elements["1.B.1.a"]["Description"] is None
    assert scales["IM"]["Minimum"] == 1
    assert report["occupations_missing_relationships"]["essential_skills"] == 1
    assert report["missing_field_counts"]["Essential Skills.txt"]["Standard Error"] == 1
    assert set(report["soc_major_groups"]) == {"11", "29"}


@pytest.mark.parametrize(
    "file,key,value,error",
    [
        ("Occupation Data.txt", "Title", " ", "missing_required_field"),
        ("Occupation Data.txt", "Description", "n/a", "missing_required_field"),
        ("Occupation Data.txt", importer.CODE, "bad", "invalid_occupation_id"),
        ("Essential Skills.txt", importer.CODE, "99-9999.99", "broken_relationship"),
        ("Essential Skills.txt", importer.ELEMENT, "missing", "broken_relationship"),
        ("Essential Skills.txt", "Element Name", "wrong", "inconsistent_element_name"),
        ("Essential Skills.txt", "Scale ID", "missing", "broken_scale_relationship"),
        ("Essential Skills.txt", "Scale ID", "OI", "unexpected_element_or_scale"),
        ("Essential Skills.txt", "Data Value", "NaN", "invalid_number"),
        ("Essential Skills.txt", "Data Value", "Infinity", "invalid_number"),
        ("Essential Skills.txt", "Data Value", "", "missing_required_field"),
        ("Essential Skills.txt", "Data Value", "6", "rating_outside_scale"),
        ("Essential Skills.txt", "N", "1.5", "invalid_number"),
        ("Essential Skills.txt", "Standard Error", "-1", "negative_statistic"),
        ("Essential Skills.txt", "Recommend Suppress", "maybe", "invalid_flag"),
        ("Essential Skills.txt", "Date", "13/2026", "invalid_date"),
        ("Software Skills.txt", "Hot Technology", "maybe", "invalid_flag"),
        ("Scales Reference.txt", "Minimum", "10", "invalid_scale_range"),
    ],
)
def test_invalid_source_fails_without_inventing_records(tables, file, key, value, error):
    tables[file][0][key] = value
    with pytest.raises(importer.ImportFailure) as caught:
        importer.build_catalogue(tables, {})
    report = caught.value.report
    assert report["status"] == "failed"
    assert report["error_counts"][error] >= 1


@pytest.mark.parametrize(
    "file,error",
    [
        ("Occupation Data.txt", "duplicate_id"),
        ("Content Model Reference.txt", "duplicate_id"),
        ("Scales Reference.txt", "duplicate_id"),
        ("Essential Skills.txt", "duplicate_relationship"),
        ("Software Skills.txt", "duplicate_relationship"),
    ],
)
def test_duplicate_keys_are_rejected(tables, file, error):
    tables[file].append(tables[file][0].copy())
    with pytest.raises(importer.ImportFailure) as caught:
        importer.build_catalogue(tables, {})
    assert caught.value.report["error_counts"][error] == 1


@pytest.mark.parametrize("mode", ["extra", "renamed", "reordered", "short_row", "empty"])
def test_text_schema_changes_are_rejected(tmp_path, tables, mode):
    def mutate(name, text):
        if name != "Occupation Data.txt":
            return text
        lines = text.splitlines()
        if mode == "extra":
            lines[0] += "\tUnexpected"
        elif mode == "renamed":
            lines[0] = lines[0].replace("Title", "Changed")
        elif mode == "reordered":
            lines[0] = "Title\tO*NET-SOC Code\tDescription"
        elif mode == "short_row":
            lines[1] = "11-0000.00\tFixture"
        else:
            lines = lines[:1]
        return "\n".join(lines) + "\n"

    archive = archive_at(tmp_path / "bad.zip", tables, mutate)
    with pytest.raises(importer.ImportFailure):
        importer.read_tables(archive)


def test_missing_archive_member_and_no_zip_path_extraction(tmp_path, tables):
    tables.pop("Software Skills.txt")
    archive = archive_at(tmp_path / "missing.zip", tables)
    with zipfile.ZipFile(archive, "a") as z:
        z.writestr("../../escape.txt", "no extraction")
    with pytest.raises(importer.ImportFailure, match="Expected one archive member"):
        importer.read_tables(archive)
    assert not (tmp_path.parent / "escape.txt").exists()


def test_rerun_is_identical_and_manifest_hashes_match(source, tmp_path):
    output = tmp_path / "output"
    report, destination = importer.import_release(source, output, "2026-10-11")
    before = {p.name: p.read_bytes() for p in destination.iterdir()}
    pointer = (output / "CURRENT.json").read_bytes()
    second_report, second_destination = importer.import_release(source, output, "2026-10-11")
    assert second_report == report and second_destination == destination
    assert before == {p.name: p.read_bytes() for p in destination.iterdir()}
    assert (output / "CURRENT.json").read_bytes() == pointer
    assert len(list(output.iterdir())) == 2  # one generation and pointer
    manifest = json.loads(before["manifest.json"])
    for name, record in manifest["outputs"].items():
        assert record["sha256"] == importer.digest(before[name])
    assert manifest["source"]["archive_sha256"] == importer.digest(source.read_bytes())
    assert manifest["source"]["india_pathway_applicability"] == "unassessed"


def test_bad_checksum_preserves_previous_generation(source, tmp_path):
    output = tmp_path / "output"
    _, destination = importer.import_release(source, output, "2026-10-11")
    pointer = (output / "CURRENT.json").read_bytes()
    source.write_bytes(b"not the pinned release")
    with pytest.raises(importer.ImportFailure, match="checksum"):
        importer.import_release(source, output, "2026-10-11")
    assert (output / "CURRENT.json").read_bytes() == pointer
    assert (destination / "catalogue.jsonl").exists()
    assert (
        json.loads((output / "validation_failure.json").read_text(encoding="utf-8"))["status"]
        == "failed"
    )


def test_validation_failure_preserves_previous_generation(source, tables, tmp_path, monkeypatch):
    output = tmp_path / "output"
    importer.import_release(source, output, "2026-10-11")
    pointer = (output / "CURRENT.json").read_bytes()
    tables["Occupation Data.txt"][0]["Title"] = ""
    archive_at(source, tables)
    monkeypatch.setattr(importer, "ARCHIVE_SHA256", importer.digest(source.read_bytes()))
    with pytest.raises(importer.ImportFailure):
        importer.import_release(source, output, "2026-10-11")
    assert (output / "CURRENT.json").read_bytes() == pointer
    report = json.loads((output / "validation_failure.json").read_text(encoding="utf-8"))
    assert report["missing_field_counts"]["Occupation Data.txt"]["Title"] == 1
    assert report["error_counts"]["missing_required_field"] == 1


def test_corrupt_existing_generation_is_not_silently_reused(source, tmp_path):
    output = tmp_path / "output"
    _, destination = importer.import_release(source, output, "2026-10-11")
    (destination / "catalogue.jsonl").write_bytes(b"corrupt")
    with pytest.raises(importer.ImportFailure, match="corrupt"):
        importer.import_release(source, output, "2026-10-11")


def test_relative_paths_are_root_based(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    assert importer.resolve_path("data/raw/db_31_0_text.zip") == (
        importer.ROOT / "data/raw/db_31_0_text.zip"
    )


def test_zero_rating_is_not_missing_and_suppression_is_retained(tables):
    row = tables["Transferable Skills.txt"][0]
    row["Data Value"] = "0.00"
    row["Recommend Suppress"] = "Y"
    records, _, _, _ = importer.build_catalogue(tables, {})
    rating = records[0]["transferable_skills"][0]
    assert rating["value"] == 0.0
    assert rating["recommend_suppress"] is True
    assert records[1]["transferable_skills"] is None


def test_duplicate_archive_members_are_rejected(tmp_path, tables):
    archive = archive_at(tmp_path / "duplicate.zip", tables)
    with zipfile.ZipFile(archive, "a") as z, pytest.warns(UserWarning, match="Duplicate name"):
        z.writestr("db_31_0_text/Occupation Data.txt", "ambiguous")
    with pytest.raises(importer.ImportFailure, match="Expected one archive member"):
        importer.read_tables(archive)


def test_failed_publication_keeps_pointer(source, tmp_path, monkeypatch):
    output = tmp_path / "output"
    importer.import_release(source, output, "2026-10-11")
    pointer = (output / "CURRENT.json").read_bytes()
    replace = importer.os.replace

    def fail_generation(src, dst):
        if Path(src).name == "generation":
            raise OSError("simulated publication failure")
        return replace(src, dst)

    monkeypatch.setattr(importer.os, "replace", fail_generation)
    with pytest.raises(importer.ImportFailure, match="simulated publication failure"):
        importer.import_release(source, output, "2026-10-12")
    assert (output / "CURRENT.json").read_bytes() == pointer
    assert not list(output.glob(".import-*"))


def test_cli_checksum_failure_returns_nonzero(source, tmp_path, monkeypatch, capsys):
    source.write_bytes(b"modified")
    monkeypatch.setattr(
        "sys.argv",
        [
            "import_onet",
            "--source-zip",
            str(source),
            "--output-dir",
            str(tmp_path / "failed"),
            "--retrieved-at",
            "2026-10-11",
        ],
    )
    assert importer.main() == 1
    assert "checksum" in capsys.readouterr().err
