"""Transient, reviewed non-personal documents. Never open real student files."""

import io
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile

import pytest

from backend.app.repositories.catalogue import SkillConcept
from backend.app.routes.resumes import MAX_BYTES
from backend.app.services import resume_parser
from backend.tests import test_careers

records = test_careers.records
client = test_careers.client
URL = "/resumes/review"
PDF = "application/pdf"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
LINES = [
    "Skills: Fixture essential skill",
    "Education",
    "Design studies",
    "Projects",
    "Print layout",
    "Certifications",
    "Design workshop",
]


def pdf(lines=LINES, *, scan=False, encrypted=False, script=False, pages=1, unicode_map=False):
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject, NumberObject

    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    for _ in range(pages - 1):
        writer.add_blank_page(width=612, height=792)
    resources = page["/Resources"]
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    if unicode_map:
        # Map two ASCII fixture bytes to the glyphs returned by PDF text extraction.
        cmap = DecodedStreamObject()
        cmap.set_data(
            b"1 begincodespacerange\n<00> <FF>\nendcodespacerange\n"
            b"2 beginbfchar\n<7E> <F0B7>\n<5E> <00AD>\nendbfchar\n"
        )
        font[NameObject("/ToUnicode")] = writer._add_object(cmap)
    resources[NameObject("/Font")] = DictionaryObject({NameObject("/F1"): font})
    stream = DecodedStreamObject()
    if scan:
        image = DecodedStreamObject()
        image.set_data(b"\x80")
        for key, value in {
            "Type": "XObject",
            "Subtype": "Image",
            "ColorSpace": "DeviceGray",
        }.items():
            image[NameObject("/" + key)] = NameObject("/" + value)
        for key, value in {"Width": 1, "Height": 1, "BitsPerComponent": 8}.items():
            image[NameObject("/" + key)] = NumberObject(value)
        resources[NameObject("/XObject")] = DictionaryObject(
            {NameObject("/Img"): writer._add_object(image)}
        )
        stream.set_data(b"q 612 0 0 792 0 0 cm /Img Do Q")
    else:
        stream.set_data(
            (
                "BT /F1 12 Tf 40 740 Td "
                + "".join(f"({line}) Tj 0 -18 Td " for line in lines)
                + "ET"
            ).encode()
        )
    page[NameObject("/Contents")] = writer._add_object(stream)
    if encrypted:
        writer.encrypt("fixture-only")
    if script:
        from pypdf.actions import JavaScript

        writer.add_open_action(JavaScript("void(0)"))
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def docx(lines=LINES, *, extra=None, prefix=""):
    out = io.BytesIO()
    with ZipFile(out, "w", ZIP_DEFLATED) as archive:
        archive.writestr(
            "[Content_Types].xml",
            """
        <Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
        <Default Extension="rels"
          ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
        <Override PartName="/word/document.xml"
        ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
        </Types>""",
        )
        archive.writestr(
            "_rels/.rels",
            """
        <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
        <Relationship Id="rId1" Target="word/document.xml"
        Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"/>
        </Relationships>""",
        )
        paragraphs = "".join(f"<w:p><w:r><w:t>{escape(line)}</w:t></w:r></w:p>" for line in lines)
        archive.writestr(
            "word/document.xml",
            prefix
            + '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            f"<w:body>{paragraphs}</w:body></w:document>",
        )
        if extra:
            archive.writestr(*extra)
    return out.getvalue()


def send(client, data, mime=DOCX, consent="review"):
    response = client.post(
        URL, content=data, headers={"Content-Type": mime, "X-Resume-Consent": consent}
    )
    assert response.headers["cache-control"] == "no-store"
    return response


@pytest.fixture
def parsers():
    for name in ("psutil", "pypdf", "defusedxml"):
        pytest.importorskip(name)


@pytest.mark.parametrize(("make", "mime"), [(pdf, PDF), (docx, DOCX)])
def test_local_review(client, make, mime, tmp_path, caplog, parsers):
    before = set(tmp_path.rglob("*"))
    response = send(client, make(), mime)
    assert response.status_code == 200
    data = response.json()
    assert not data["persisted"] and data["skills"][0]["mapping"]["status"] == "exact"
    assert "possession" not in response.text and "proficiency" not in response.text
    for field, line in (("qualifications", 3), ("projects", 5), ("certifications", 7)):
        assert data[field] == [{"text": LINES[line - 1], "line": line}]
        assert LINES[line - 1] not in caplog.text
    assert before == set(tmp_path.rglob("*"))


@pytest.mark.parametrize(
    ("data", "mime", "code"),
    [
        (b"", PDF, 415),
        (b"%PDF-truncated", PDF, 422),
        (b"PK\x03\x04bad", DOCX, 422),
        (b"PK\x03\x04", PDF, 415),
        (b"%PDF-", DOCX, 415),
        (b"%PDF-", "text/plain", 415),
        (b"x" * (MAX_BYTES + 1), PDF, 413),
    ],
    # Without names, the last test is called after its two megabytes, which Windows refuses.
    ids=["empty", "cut", "broken zip", "zip as pdf", "pdf as docx", "text", "too large"],
)
def test_invalid_uploads(client, data, mime, code, parsers):
    assert send(client, data, mime).status_code == code


def test_no_consent_and_chunked_limit(client, monkeypatch):
    monkeypatch.setattr(resume_parser, "parse", lambda *_: pytest.fail("unexpected parse"))
    assert send(client, b"data", consent="false").status_code == 403
    assert send(client, iter([b"%PDF-", b"x" * MAX_BYTES]), PDF).status_code == 413


@pytest.mark.parametrize("options", [{"scan": True}, {"lines": []}])
def test_no_ocr(client, options, parsers):
    response = send(client, pdf(**options), PDF)
    assert response.status_code == 422 and "Scanned" in response.text


@pytest.mark.parametrize("options", [{"encrypted": True}, {"script": True}, {"pages": 13}])
def test_pdf_rejected(client, options, parsers):
    assert send(client, pdf(**options), PDF).status_code == 422


@pytest.mark.parametrize(
    "options",
    [
        {"lines": []},
        {"extra": ("../outside", "fixture")},
        {"extra": ("word/vbaProject.bin", "fixture")},
        {"extra": ("word/media/oversize", b"a" * 1000000)},
        {"prefix": '<!DOCTYPE x [<!ENTITY hidden "fixture">]>'},
        {
            "extra": (
                "word/_rels/document.xml.rels",
                '<Relationships><Relationship TargetMode="External" Type="image"/></Relationships>',
            )
        },
        {"prefix": "<broken>"},
    ],
)
def test_docx_rejected(client, options, tmp_path, parsers):
    before = set(tmp_path.rglob("*"))
    assert send(client, docx(**options)).status_code == 422
    assert before == set(tmp_path.rglob("*"))


def test_review_only_and_contact_filter():
    concepts = (
        SkillConcept("1", "Writing", None),
        SkillConcept("2", "Writing", "Different definition"),
        SkillConcept("3", "Active Listening", None),
    )
    result = resume_parser.proposals(
        "Skills: Writing, Active Listenng, Unsupported\nNo Writing\n"
        "Education\ncontact@example.invalid\n"
        "Projects\nLayout with Writing\nReferences\nPrivate heading",
        concepts,
    )
    assert not result["qualifications"]
    assert result["projects"] == [{"line": 6, "text": "Layout with Writing"}]
    assert [s["mapping"].status for s in result["skills"]] == ["ambiguous", "candidates"]
    assert all(s["mapping"].canonical_element_id is None for s in result["skills"])
    assert not resume_parser.proposals("Skills: no Writing", concepts)["skills"]


def test_confirmed_concept_in_comparison_and_plan(client, tmp_path, records):
    records[0]["transferable_skills"][0]["name"] = "Fixture essential skill"
    test_careers.publish(tmp_path, records)
    skill = {
        "name": "Fixture essential skill",
        "possession": "has_skill",
        "source": "resume_self_reported",
        "canonical_element_id": "2.A.1.a",
    }
    profile = {"skills": [skill], "projects": ["Layout"]}
    assert client.post("/profiles/validate", json=profile).status_code == 200
    url = "/careers/11-0000.00/"
    gap = client.post(url + "skill-gaps", json={"profile": profile}).json()
    assert gap["comparisons"][0]["status"] == "has_skill" and not gap["learning_need_ids"]
    plan = client.post(url + "roadmap", json={"profile": profile}).json()
    assert not plan["objectives"]
    skill["canonical_element_id"] = "stale"
    gap = client.post(url + "skill-gaps", json={"profile": profile}).json()
    assert gap["comparisons"][0]["status"] == "unknown" and gap["unresolved"]
    skill["source"] = "externally_verified"
    assert client.post("/profiles/validate", json=profile).status_code == 422


def test_optional_parser_unavailable(client, monkeypatch):
    def missing(*args):
        raise ImportError

    monkeypatch.setattr(resume_parser, "parse", missing)
    assert send(client, b"%PDF-", PDF).status_code == 503
    assert client.post("/profiles/validate", json={}).status_code == 200


def test_worker_timeout_is_reaped_and_private(monkeypatch, parsers):
    import subprocess
    from unittest.mock import MagicMock

    import psutil

    worker = MagicMock()
    worker.__enter__.return_value = worker
    worker.poll.return_value = None
    worker.communicate.side_effect = subprocess.TimeoutExpired("worker", 0.05)
    fake = MagicMock(return_value=worker)
    monkeypatch.setattr(subprocess, "Popen", fake)
    monkeypatch.setattr(psutil, "Process", MagicMock())
    monkeypatch.setattr(resume_parser, "monotonic", iter([0, 9]).__next__)
    with pytest.raises(resume_parser.InvalidDocument):
        resume_parser.parse(b"test only", "pdf")
    worker.kill.assert_called_once()
    worker.wait.assert_called_once()
    assert "LLM_API_KEY" not in fake.call_args.kwargs["env"]
    assert fake.call_args.kwargs["stderr"] == subprocess.DEVNULL


def test_slots_are_bounded_and_released(client):
    from backend.app.routes.resumes import SLOTS

    with SLOTS, SLOTS:
        assert send(client, b"invalid").status_code == 429
    assert send(client, b"invalid").status_code == 415


def test_real_canonical_label_active_learning_is_not_negation():
    result = resume_parser.proposals(
        "Skills: Active Learning", [SkillConcept("1", "Active Learning", None)]
    )
    assert result["skills"][0]["mapping"].status == "exact"


@pytest.mark.parametrize(
    "prefix", ["No experience", "Learning to", "Not yet", "person@example.org"]
)
def test_skill_prefix_is_checked_before_colon_removal(prefix):
    concepts = [SkillConcept("1", "Writing", None)]
    result = resume_parser.proposals(f"Skills\n{prefix}: Writing", concepts)
    assert not result["skills"]


def test_recognize_label_before_proficiency_without_inferring_level():
    concepts = [SkillConcept("1", "Writing", None)]
    result = resume_parser.proposals("Skills\nWriting: beginner", concepts)
    assert [r["mapping"].input for r in result["skills"]] == ["Writing"]


def test_pdf_list_markers_and_discretionary_hyphens():
    concepts = [SkillConcept("1", "Writing", None), SkillConcept("2", "Reading", None)]
    for divider in ("\uf0b7", "\uf0a7", "\uf0d8", "\u00ad"):
        data = resume_parser.proposals(
            f"\uf0b7 Skil\u00adls\n\uf0b7 Writ\u00ading{divider}Reading", concepts
        )
        assert [(v["line"], v["mapping"].input, v["mapping"].status) for v in data["skills"]] == [
            (2, "Writing", "exact"),
            (2, "Reading", "exact"),
        ]


def test_unicode_document_review(client, parsers):
    lines = [
        "Skills",
        "\uf0b7Fixture essen\u00adtial skill",
        "Projects",
        "\uf0b7 Print\u00adlayout",
    ]
    response = send(client, docx(lines))
    assert response.status_code == 200
    result = response.json()
    assert result["skills"][0]["mapping"]["status"] == "exact"
    assert result["projects"] == [{"text": "Print layout", "line": 4}]


@pytest.mark.parametrize(
    "line",
    [
        "N\u00adot Writing",
        "No\u00adWriting",
        "www\u00ad.example.org Writing",
        "Writing\u202e",
        "Writing\x00",
        "Writing\ue123",
        "Writing" + "\u00ad" * 500,
    ],
)
def test_unicode_cleanup_preserves_exclusions(line):
    assert not resume_parser.proposals("Skills\n" + line, [SkillConcept("1", "Writing", None)])[
        "skills"
    ]


def test_pdf_unicode_map_review(client, parsers):
    document = pdf(
        ["~Skills", "~Fixture essen^tial skill", "~Projects", "~Print layout"], unicode_map=True
    )
    extracted = resume_parser.parse(document, "pdf")
    assert "\uf0b7" in extracted and "\u00ad" in extracted
    response = send(client, document, PDF)
    assert response.status_code == 200
    result = response.json()
    assert result["skills"][0]["mapping"]["status"] == "exact"
    assert result["projects"] == [{"text": "Print layout", "line": 4}]


def test_soft_hyphen_contact_heading_ends_project_section():
    result = resume_parser.proposals(
        "Projects\nCon\u00adtact: name@example.invalid\nPrivate line", []
    )
    assert not result["projects"]


def test_worker_exits_between_timeout_and_memory_sample(monkeypatch, parsers):
    import subprocess
    from unittest.mock import MagicMock

    import psutil

    worker = MagicMock()
    worker.__enter__.return_value = worker
    worker.poll.return_value = worker.returncode = 0
    worker.communicate.side_effect = [
        subprocess.TimeoutExpired("worker", 0.05),
        (b'"Skills"', None),
    ]
    monitor = MagicMock()
    monitor.memory_info.side_effect = psutil.NoSuchProcess(1)
    monkeypatch.setattr(subprocess, "Popen", MagicMock(return_value=worker))
    monkeypatch.setattr(psutil, "Process", MagicMock(return_value=monitor))
    assert resume_parser.parse(b"test only", "pdf") == "Skills"
    worker.kill.assert_not_called()


def test_very_long_list_and_invisible_marks_are_read():
    concepts = [SkillConcept(str(i), f"Skill {i}", None) for i in range(80)]
    line = ", ".join(c.name for c in concepts[:48])
    assert len("Skills: " + line * 2) > 500
    rows = resume_parser.proposals(f"Skills: {line}, {'x' * 90}, {'y' * 90}", concepts)["skills"]
    assert {r["mapping"].input for r in rows} == {c.name for c in concepts[:48]}
    denied = f"Skills\nNo experience with {line}, {'x' * 90}, {'y' * 90}"
    assert not resume_parser.proposals(denied, concepts)["skills"]
    marked = "Skills\n\u200bSkill 1, Sk\u200bill 2\n\uf095 Skill 3"
    rows = resume_parser.proposals(marked, concepts)["skills"]
    assert [r["mapping"].input for r in rows] == ["Skill 1", "Skill 2", "Skill 3"]


def test_unranked_tools_are_marked_like_typed_ones(monkeypatch):
    """MySQL from a résumé needs the same note as MySQL typed by hand."""
    from types import SimpleNamespace

    from backend.app.routes.resumes import flag
    from backend.app.services import concept_review
    from backend.app.services.ranking import ModelUnavailable

    lookup = {n.lower(): [SkillConcept(n, n, "fixture")] for n in ("MySQL", "Python")}
    found = resume_parser.proposals("Skills: MySQL, Python", [], lookup)["skills"]
    mappings = [row["mapping"] for row in found]
    snapshot = SimpleNamespace(generation="fixture")

    def missing(_):
        raise ModelUnavailable

    monkeypatch.setattr(concept_review, "bundle", missing)
    flag(mappings, snapshot)
    assert all(c.used_in_ranking is None for m in mappings for c in m.candidates)

    monkeypatch.setattr(concept_review, "identifier", lambda node: node["name"])
    nodes = {"nodes": [{"kind": "Software", "name": "Python"}]}
    monkeypatch.setattr(concept_review, "bundle", lambda _: (None, nodes, None))
    flag(mappings, snapshot)
    assert {c.name: c.used_in_ranking for m in mappings for c in m.candidates} == {
        "MySQL": False,
        "Python": True,
    }
