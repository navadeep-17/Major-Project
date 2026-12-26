"""Synthetic source assertions verify ranking traces, not career suitability."""

import copy

import pytest

from backend.app.schemas.guidance import (
    Basis,
    Family,
    GraphReason,
    ProfileStrength,
    Recommendation,
    Recommendations,
)
from backend.app.services.ranking import inference
from backend.tests import test_careers as catalogue_fixtures

records = catalogue_fixtures.records


@pytest.fixture
def catalogue(records):
    result = []
    for group, word in [("19", "agriculture"), ("27", "illustration"), ("29", "nurse")]:
        for number in range(6):
            row = copy.deepcopy(records[1])
            row.update(
                occupation_id=f"{group}-{number:04}.00",
                title=f"Synthetic {word} {number}",
                description="Synthetic biology exposure.",
            )
            # Authored variations of reviewed fixture; not real occupational claims.
            skill = copy.deepcopy(records[0]["essential_skills"][0])
            skill.update(name="Writing", description="Synthetic writing skill definition.")
            row["essential_skills"] = [skill]
            result.append(row)
    return result


@pytest.fixture
def ranked_catalogue(monkeypatch):
    """Stub the private scorer only. Bind the trace to the actual synthetic source row."""

    def predict(profile, state):
        snap = state.catalogue.snapshot()
        job = next(s for s in snap.summaries if s.occupation_id == "19-0000.00")
        fact = next(f for f in snap.facts[job.occupation_id] if f.text == "Writing")
        reason = GraphReason(
            occupation_id=job.occupation_id,
            input_field="skills",
            input_text="WRITING",
            node_uid="fixture",
            node_name=fact.text,
            node_kind="Skill",
            element_id=fact.element_id,
            relationship="HAS_ESSENTIAL_SKILL",
            source_file=fact.source_file,
            source_row=fact.source_row,
            scale_id=fact.scale_id,
            value=fact.value,
            date=fact.date,
            match="exact",
            similarity=1,
            observation_weight=1,
            contribution=0,
        )
        row = Recommendation(
            rank=1,
            occupation=job,
            score=0,
            reasons=[reason],
            basis=Basis(skills=0, context=0, learned=0),
            family=Family(code="19", title="fixture"),
        )
        return Recommendations(
            generation=snap.generation,
            checkpoint="fixture",
            candidates=1,
            encoded=["Writing"],
            excluded=[],
            profile_strength=ProfileStrength(
                level="sparse", recognized=1, distinctive=0, context=0, suggestions=[]
            ),
            suggestions=[row],
            source=job.source,
            attribution="fixture",
        )

    monkeypatch.setattr(inference, "recommend", predict)
