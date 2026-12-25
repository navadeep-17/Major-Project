"""How widely each skill and tool is listed across careers. Public counts only."""

import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import lru_cache
from math import log
from statistics import median

from backend.app.repositories.catalogue import CatalogueUnavailable, file_stamp, software_id
from backend.app.schemas.gaps import Priority

IMPORTANT = 3  # The same cut the ranker uses for a listed skill.


@dataclass(frozen=True)
class CareerCounts:
    """Counts by (SOC major group, identifier). The group "" covers every career."""

    listed: dict
    careers: dict
    typical: dict


@lru_cache(maxsize=2)
def _read(path, stamp):
    listed = Counter()
    careers = Counter()
    ratings = defaultdict(list)
    with path.open("rb") as stream:
        if file_stamp(path) != stamp:
            raise CatalogueUnavailable("catalogue_corrupt")
        for line in stream:
            row = json.loads(line)
            groups = ("", row["occupation_id"][:2])
            tools = {
                software_id(s["element_id"], s["workplace_example"])
                for s in row["software_skills"] or []
            }
            rated = {
                s["element_id"]: s["value"]
                for family in ("essential_skills", "transferable_skills")
                for s in row[family] or []
                if s["scale_id"] == "IM"
                and not s.get("recommend_suppress")
                and not s.get("not_relevant")
            }
            for uid, value in rated.items():
                ratings[uid].append(value)
            important = {uid for uid, value in rated.items() if value >= IMPORTANT}
            for group in groups:
                careers[group, "tool"] += bool(tools)
                careers[group, "skill"] += bool(rated)
                listed.update((group, uid) for uid in tools | important)
    return CareerCounts(
        dict(listed), dict(careers), {uid: median(values) for uid, values in ratings.items()}
    )


def career_counts(snapshot):
    return _read(snapshot.path, snapshot.fingerprint)


def _shares(counts, code, uid, kind):
    group = code[:2]
    return dict(
        shared_by=counts.listed.get(("", uid), 0),
        careers=max(1, counts.careers.get(("", kind), 0)),
        family_shared_by=counts.listed.get((group, uid), 0),
        family_careers=max(1, counts.careers.get((group, kind), 0)),
    )


def skill_priority(counts, code, uid, importance):
    """Importance first, raised when this career needs the skill more than most careers do."""
    typical = counts.typical.get(uid, importance)
    excess = importance - typical
    level = "low"
    if importance >= IMPORTANT:
        level = "high" if importance >= 4 or excess >= 0.5 else "medium"
    basis = [f"O*NET rates it {importance:g} out of 5 for importance in this career."]
    if abs(excess) >= 0.25:
        word = "higher" if excess > 0 else "lower"
        basis.append(f"That is {word} than the typical career, at {typical:.2g}.")
    return (importance >= IMPORTANT, importance + excess), dict(
        level=level,
        basis=basis,
        typical_importance=typical,
        **_shares(counts, code, uid, "skill"),
    )


def tool_priority(counts, code, uid, in_demand, hot):
    """Job posting flags first, then tools that mark out this family of careers."""
    shares = _shares(counts, code, uid, "tool")
    near = shares["family_shared_by"] / shares["family_careers"]
    overall = shares["shared_by"] / shares["careers"]
    lift = near / overall if overall else 0
    typical = lift >= 1.5 and (near >= 0.2 or bool(hot))
    basis = []
    if in_demand:
        basis.append("O*NET marks it in demand: frequent in US job postings for this career.")
    if hot:
        basis.append("O*NET marks it a hot technology: frequent across all US job postings.")
    if typical:
        basis.append(
            f"Listed for {near:.0%} of careers in the same job family and {overall:.0%} of all "
            "careers."
        )
    if not basis:
        basis.append("One of the software examples O*NET lists for this career.")
    level = "high" if in_demand else "medium" if typical else "low"
    # Cap the lift. Rare products in a small family would otherwise outrank its main tools.
    order = ({"high": 2, "medium": 1, "low": 0}[level], near * log(min(lift, 4)) if lift else 0)
    return order, dict(level=level, basis=basis, in_demand=in_demand, hot_technology=hot, **shares)


def ranked(rows):
    """Attach a stable rank to (order, details, name, uid) rows, highest order first."""
    rows = sorted(rows, key=lambda r: (*(-x for x in r[0]), r[2].casefold(), r[3]))
    return {uid: Priority(rank=i, **info) for i, (_, info, _, uid) in enumerate(rows, 1)}
