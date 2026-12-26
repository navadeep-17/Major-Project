"""Student-facing facts about a finished ranking. Nothing here can change an order."""

from backend.app.schemas.guidance import Family, Preparation, ProfileStrength
from backend.app.services.context_graph import graph, unique
from backend.app.services.families import FAMILIES

# A concept listed by at most a tenth of the panel separates careers from one another.
DISTINCTIVE = 0.10


def family(code):
    return Family(code=code[:2], title=FAMILIES[code[:2]])


def most_common(levels):
    """The largest published share, or None when a withheld level could be larger.

    O*NET withholds imprecise shares. In 55 careers those could exceed every published one.
    """
    if not levels:
        return None
    name, share = max(levels, key=lambda level: level[1])
    withheld = 100 - sum(value for _, value in levels)
    return (name, share) if share > 0 and share >= withheld else None


def preparation(code):
    """Read the reviewed overlay. Missing observations stay missing."""
    zone = None
    levels = []
    for row, node in unique(graph(), code):
        if node["kind"] == "JobZone":
            zone = (row["key"].split(":")[1], node["name"].split(": ", 1)[-1])
        if node["kind"] == "Education":
            levels.append((node["name"], row["value"]))
    if zone is None:
        return None
    best = most_common(levels)
    return Preparation(
        zone=zone[0],
        label=zone[1],
        education=best[0] if best else None,
        education_share=best[1] if best else None,
    )


def profile_strength(found, choices, counts, jobs):
    """Describe how much the ranker had to work with. This is not a confidence score."""
    skills = [i for i, (field, _) in found.items() if field == "skills"]
    distinctive = sum(counts[i] <= DISTINCTIVE * jobs for i in skills)
    if not skills:
        level = "none"
    elif len(skills) < 3:
        level = "sparse"
    elif len(skills) < 5 or not distinctive:
        level = "limited"
    else:
        level = "good"
    tips = []
    if len(skills) < 5:
        tips.append("Add more skills or tools you have used. Five or more give a clearer picture.")
    if skills and not distinctive:
        tips.append(
            "Your skills are shared by many careers. A specific tool or method helps tell them "
            "apart."
        )
    if not choices:
        tips.append("Add a field you study or an activity you enjoy to steer the list.")
    return ProfileStrength(
        level=level,
        recognized=len(skills),
        distinctive=distinctive,
        context=len(choices),
        suggestions=tips,
    )
