"""Only explicit software names or reviewed abbreviations. Never fuzzy-select software."""

import re

from backend.app.repositories.occupation_facts import label_key
from backend.app.services.skill_normalizer import map_skill

ALIASES = {
    "sql": "Structured query language SQL",
    "css": "Cascading style sheets CSS",
    "html": "Hypertext markup language HTML",
    "matlab": "The MathWorks MATLAB",
    "labview": "National Instruments LabVIEW",
    "power bi": "Microsoft Power BI",
    "autocad": "Autodesk AutoCAD",
    "revit": "Autodesk Revit",
    "quickbooks": "Intuit QuickBooks",
    "photoshop": "Adobe Photoshop",
    "visual studio": "Microsoft Visual Studio",
    "nodejs": "Node.js",
    "excel": "Microsoft Excel",
}


def key(text):
    name = label_key(text)
    return label_key(ALIASES.get(name, name))


def identifier(node):
    return (
        "sw:" + node["element_id"] + ":" + node["uid"].split(":")[-1]
        if node["kind"] == "Software"
        else node["element_id"]
    )


def software_match(term, lookup):
    items = lookup.get(key(term))
    if items:
        # O*NET files some products under two categories. They share a name, so either one will do.
        match = map_skill(items[0].name, items[:1])
        return match.model_copy(update={"input": term})
    if label_key(term) == "java":
        choices = lookup.get("oracle java", []) + lookup.get("sun microsystems java", [])
        if choices:
            from backend.app.schemas.skills import SkillMapping

            return SkillMapping(
                input=term,
                status="ambiguous",
                candidates=[map_skill(c.name, [c]).candidates[0] for c in choices],
            )
    return None


# Limit free prose to distinctive product names. Common words and single letters
# remain list-only. Every hit must still resolve in the loaded source.
PROSE_NAMES = (
    "Python",
    "JavaScript",
    "TypeScript",
    "Java",
    "Django",
    "PostgreSQL",
    "MongoDB",
    "Docker",
    "Kubernetes",
    "Git",
    "GitHub",
    "GitLab",
    "Node.js",
    "C++",
    "C#",
    "NumPy",
    "pandas",
    "PyTorch",
    "React Native",
    "React",
    "TensorFlow",
    "ngspice",
    "Tableau",
    "Microsoft Excel",
    "Adobe Photoshop",
    "Adobe Illustrator",
    "Microsoft Power BI",
    "Microsoft Visual Studio",
    "Autodesk AutoCAD",
    "The MathWorks MATLAB",
    *ALIASES,
)
PROSE = re.compile(
    r"(?<![\w+#])(?:"
    + "|".join(re.escape(t) for t in sorted(PROSE_NAMES, key=len, reverse=True))
    + r")(?![\w+#]|\.\w)",
    re.I,
)


def mentions(line, lookup):
    for match in PROSE.finditer(line):
        text = match.group()
        if text in ("react", "excel", "git", "pandas", "tableau"):
            continue
        if software_match(text, lookup):
            yield text
