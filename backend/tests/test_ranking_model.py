"""Synthetic checks of the deployed ranker plus integrity of its published record."""

import json
from hashlib import sha256
from types import SimpleNamespace

import pytest

torch = pytest.importorskip("torch")

JOBS = 7


def ranker(arm="joint"):
    from ml.model import Ranker, means

    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(5)
        kind = torch.tensor([0, 1, 2, 3, 0])
        triples = torch.tensor(
            [[j, r, i] for j in range(JOBS) for i, r in enumerate((2, 5, 6, 7, 3)) if (i + j) % 3]
        )
        entity = torch.randn(JOBS + len(kind), 32)
        typed, present = means(entity, triples, JOBS)
        strength = torch.linspace(0.3, 1, len(triples))
        links = triples[:, [0, 2]].T
        return Ranker(entity, torch.randn(8, 32), typed, present, links, strength, kind, arm).eval()


def test_order_padding_and_repeats_do_not_change_scores():
    model = ranker()
    none = torch.tensor([[-1]])
    base = model(torch.tensor([[0, 1, 4]]), none)
    torch.testing.assert_close(base, model(torch.tensor([[4, 0, 1]]), none))
    torch.testing.assert_close(base, model(torch.tensor([[0, 1, 4, -1, -1]]), none))
    torch.testing.assert_close(base, model(torch.tensor([[0, 1, 4]]), torch.tensor([[-1, -1]])))


def test_no_parameter_belongs_to_one_occupation():
    assert all(JOBS not in p.shape for p in ranker().parameters())


def test_both_branches_learn_and_respond_to_the_student():
    model = ranker()
    trace = {}
    x, c = torch.tensor([[0, 1], [4, -1]]), torch.tensor([[2, 3], [-1, -1]])
    scores = model(x, c, trace)
    for name in ("student", "gcn", "gmf", "attention"):
        assert not torch.allclose(trace[name][0], trace[name][1])
    assert (trace["attention"] * (model.present[None] == 0)).sum() == 0
    torch.testing.assert_close(trace["attention"].sum(-1), torch.ones(2, JOBS))
    scores[:, 0].sum().backward()
    for p in (model.message.weight, model.factor.weight, model.relation, model.skill.weight):
        assert p.grad.norm() > 0


def test_graph_only_and_factor_only_controls_differ():
    x, c = torch.tensor([[0, 1]]), torch.tensor([[-1]])
    scores = [ranker(arm)(x, c) for arm in ("joint", "gcn", "gmf", "evidence")]
    assert all(not torch.allclose(a, b) for a, b in zip(scores, scores[1:], strict=False))


def test_breakdown_adds_up_and_fails_closed():
    from backend.app.services.ranking import ModelUnavailable
    from backend.app.services.ranking.inspection import decompose

    model = ranker()
    nodes = [dict(name=str(i)) for i in range(5)]
    found = {0: ("skills", "a"), 1: ("skills", "b"), 3: ("interests", "c")}
    trace = {}
    with torch.inference_mode():
        scores = model(torch.tensor([[0, 1]]), torch.tensor([[3, 2]]), trace)[0]
    args = (model, trace, nodes, found, {("field", 2): "d"}, "job", 4)
    row = decompose(*args, scores[4].item())
    assert row.gcn + row.gmf + sum(row.evidence.values()) == pytest.approx(row.score, abs=1e-4)
    assert row.concepts == ["0", "1"] and row.context == ["3", "2"]
    with pytest.raises(ModelUnavailable):
        decompose(*args, scores[4].item() + 1)


def test_same_label_in_two_roles_never_crosses():
    from backend.app.schemas.profiles import StudentProfile
    from backend.app.services.ranking.inference import features, reviewed

    nodes = [
        dict(kind="Skill", name="Mathematics", uid="s", element_id="2.A.1.e"),
        dict(kind="Knowledge", name="Mathematics", uid="Knowledge:2.C.4.a"),
        dict(kind="DWA", name="Design things.", uid="DWA:1"),
    ]
    student = StudentProfile(
        skills=[dict(name="Mathematics", possession="has_skill")],
        contexts=[
            dict(role="field", key="Knowledge:2.C.4.a", name="Mathematics", confirmed=True),
            dict(role="activity", key="DWA:1", name="Changed label", confirmed=True),
            dict(role="activity", key="DWA:404", name="Missing", confirmed=True),
        ],
    )
    assert features(student, nodes) == ({0: ("skills", "Mathematics")}, [])
    choices, omitted = reviewed(student, nodes)
    assert choices == {("field", 1): "Mathematics"}
    assert omitted == ["Changed label", "Missing"]


def test_reserved_occupations_were_never_scored_before():
    import random

    from ml.data import partition

    parts = {k: set(v) for k, v in partition(920).items()}
    assert {k: len(v) for k, v in parts.items()} == dict(train=460, development=138, test=322)
    assert set.union(*parts.values()) == set(range(920)) and sum(map(len, parts.values())) == 920
    order = list(range(920))
    random.Random(10010).shuffle(order)
    rest, first = order[:552], order[690:]
    random.Random(10011).shuffle(rest)
    assert not parts["test"] & {*first, *rest[:230]}


def test_metric_gives_no_credit_for_the_source_occupation():
    from ml.train import ndcg, without

    grades = torch.tensor([[0.0, 3.0, 1.0, 0.0]])
    own = torch.tensor([0])
    good = without(torch.tensor([[9.0, 3.0, 2.0, 1.0]]), own)
    poor = without(torch.tensor([[9.0, 1.0, 2.0, 3.0]]), own)
    assert ndcg(good, grades, 2).item() == pytest.approx(1)
    assert ndcg(poor, grades, 2).item() < 0.5


def test_relatedness_is_a_label_and_never_an_edge(monkeypatch):
    from ml import data

    row = dict(source_file="f", source_row=2)
    overlay = dict(
        nodes={"Knowledge:k": dict(name="Law"), "DWA:d": dict(name="Draft"), "Occupation:b": {}},
        rows={
            "a": [
                dict(row, key="Occupation:b", tier="Primary-Long"),
                dict(row, key="Knowledge:k", value=4.0),
                dict(row, key="DWA:d"),
            ],
            "b": [dict(row, key="Knowledge:k", value=2.0)],
        },
    )
    monkeypatch.setattr(data, "graph", lambda: overlay)
    edge = dict(type=data.REL[2], properties=dict(scale_id="IM", value=4.0))
    nodes = [dict(kind="Skill", name="Writing", uid="w")]
    monkeypatch.setattr(data, "screen", lambda s: (["a", "b"], nodes, [{"w": edge}, {"w": edge}]))
    panel = data.load(SimpleNamespace(generation="fixture"))
    assert [n["kind"] for n in panel.nodes] == ["Skill", "Knowledge", "DWA"]
    assert panel.edges == {(0, 0): (2, 0.8), (0, 1): (6, 0.75), (0, 2): (7, 1.0), (1, 0): (2, 0.8)}
    assert panel.grades.tolist() == [[0, 2], [0, 0]]


def test_published_decision_matches_its_own_rules():
    from ml.data import LOCK, RECORDS

    def record(name):
        return json.loads((RECORDS / name).read_bytes())

    lock = json.loads(LOCK.read_bytes())
    for key, name in (("protocol", "protocol.md"), ("plan", "final.md")):
        assert sha256((RECORDS / name).read_bytes()).hexdigest() == lock[key]
    joint = [r for r in lock["runs"] if r["arm"] == "joint"]
    best = max(joint, key=lambda r: r["mean"])
    assert (best["file"], best["sha256"]) == (lock["selected"], lock["checkpoint"])
    for name, group in (("readiness.json", "development"), ("results.json", "test")):
        rows = record(name)
        assert (rows["group"], rows["checkpoint"]) == (group, lock["checkpoint"])
        assert len(rows["gates"]) == 10 and all(rows["gates"].values())
    assert rows["adopted"] and rows["gain"][0] >= 0.03 and rows["gain"][1] > 0


def test_rejected_rounds_stay_on_the_record():
    from ml.data import RECORDS

    for folder, failed in (("first", {"degree"}), ("second", {"own_occupation", "degree"})):
        rows = json.loads((RECORDS / folder / "results.json").read_bytes())
        assert not rows["adopted"]
        assert {k for k, v in rows["gates"].items() if not v} == failed


def test_the_first_question_splits_belief_and_the_second_adds_something_new():
    from backend.app.services.ranking.questions import informative

    scores = torch.zeros(4)
    observed = torch.tensor(
        [[1, 1, 1, 1], [1, 1, 0, 0], [1, 1, 0, 0], [1, 0, 1, 0], [0, 0, 0, 1]]
    ).float()
    free = torch.ones(5, dtype=torch.bool)
    # Everyone lists 0, so it teaches nothing. 2 repeats 1, so 3 comes next.
    assert informative(scores, observed, free, 2) == [1, 3]
    free[1] = False
    assert informative(scores, observed, free, 1) == [2]
    assert informative(scores, observed, free * 0 > 0, 3) == []
    # A leading career makes a question about the others less useful.
    assert informative(torch.tensor([0, 0, 9.0, 9.0]), observed, free, 1)[0] in (3, 4)


def test_questions_never_repeat_an_answer_of_any_kind():
    from backend.app.schemas.profiles import StudentProfile
    from backend.app.services.ranking.inference import follow_up

    names = ["Writing", "Speaking", "Python", "Plan work.", "Design things."]
    kinds = ["Skill", "Skill", "Software", "DWA", "DWA"]
    nodes = [
        # As in the served mapping, an activity has no element_id.
        dict(name=n, kind=k, uid=f"DWA:{i}")
        if k == "DWA"
        else dict(name=n, kind=k, uid=f"u{i}", element_id=f"e{i}")
        for i, (n, k) in enumerate(zip(names, kinds, strict=True))
    ]
    model = SimpleNamespace(observed=torch.ones(5, 6) * torch.tensor([1, 1, 1, 1, 1, 0]))
    student = StudentProfile(
        skills=[
            dict(name="Writing", possession="has_skill"),
            dict(name="speaking", possession="does_not_have_skill"),
            dict(name="Python", possession="unknown"),
        ]
    )
    found, choices = {0: ("skills", "Writing")}, {("activity", 3): "Plan work."}
    asked = follow_up(student, model, nodes, torch.zeros(6), found, choices)
    assert [(q.kind, q.name, q.key) for q in asked] == [("activity", "Design things.", "DWA:4")]


def test_shown_links_must_rebuild_the_stored_neighbourhood():
    from backend.app.services.ranking import ModelUnavailable
    from backend.app.services.ranking.inspection import neighbours
    from ml.model import Ranker, means

    # Kinds and element ids decide the relation, as in the served mapping.
    nodes = [
        dict(name="Reading", kind="Skill", element_id="2.A.1.a"),
        dict(name="Planning", kind="Skill", element_id="2.B.5.a"),
        dict(name="Python", kind="Software", element_id="s"),
        dict(name="Biology", kind="Knowledge"),
    ]
    triples = torch.tensor([[0, 2, 0], [0, 3, 1], [0, 5, 2], [1, 5, 2], [1, 6, 3]])
    entity = torch.randn(6, 32)
    typed, present = means(entity, triples, 2)
    strength = torch.tensor([0.4, 0.5, 1, 1, 0.8])
    kind = torch.tensor([0, 0, 1, 2])
    links = triples[:, [0, 2]].T
    model = Ranker(entity, torch.randn(8, 32), typed, present, links, strength, kind).eval()
    trace = {}
    model(torch.tensor([[0]]), torch.tensor([[-1]]), trace)
    rows = neighbours(model, trace, nodes, 0)
    assert [(r.relation, r.examples) for r in rows] == [
        ("HAS_ESSENTIAL_SKILL", ["Reading"]),
        ("HAS_TRANSFERABLE_SKILL", ["Planning"]),
        ("USES_SOFTWARE", ["Python"]),
    ]
    assert sum(r.attention for r in rows) == pytest.approx(1)
    assert torch.tensor([r.score for r in rows]).softmax(0).tolist() == pytest.approx(
        [r.attention for r in rows]
    )
    model.typed[0, 2] += 0.01
    with pytest.raises(ModelUnavailable):
        neighbours(model, trace, nodes, 0)
