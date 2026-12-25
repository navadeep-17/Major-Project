"""Fictional students from many disciplines. Never real people, labels or training data."""

from backend.app.schemas.profiles import StudentProfile
from backend.app.services.context_graph import graph

# Field labels are narrative only. Never score the label itself.
CASES = [
    ("Computer Science", "Programming|Python|Git|SQL|Systems Analysis", None),
    (
        "Software Engineering",
        "Python|Django|Docker|Git|PostgreSQL|Programming",
        "Design software applications.",
    ),
    (
        "Artificial Intelligence",
        "Python|PyTorch|TensorFlow|Mathematics|Programming",
        "Computers and Electronics",
    ),
    (
        "Data Science",
        "SQL|Python|NumPy|pandas|Tableau|Mathematics",
        "Analyze data to identify trends or relationships among variables.",
    ),
    (
        "Cybersecurity",
        "Wireshark|Python|Troubleshooting|Systems Analysis",
        "Implement security measures for computer or information systems.",
    ),
    (
        "Electronics and Communication",
        "LabVIEW|National Instruments Multisim|Troubleshooting|MATLAB",
        "Telecommunications",
    ),
    (
        "Electrical Engineering",
        "Science|Mathematics|MATLAB|Troubleshooting",
        "Design electrical equipment or systems.",
    ),
    (
        "Mechanical Engineering",
        "AutoCAD|MATLAB|Science|Operations Analysis|Mechanical Design",
        "Mechanical",
    ),
    ("Civil Engineering", "AutoCAD|Revit|Mathematics|Science", "Design structures or facilities."),
    (
        "Commerce and Finance",
        "Excel|QuickBooks|Management of Financial Resources|Mathematics",
        "Analyze business or financial data.",
    ),
    (
        "Healthcare and Life Sciences",
        "Science|IBM SPSS Statistics|Active Listening|Reading Comprehension",
        "Biology",
    ),
    ("Agriculture", "Science|Esri ArcGIS|Excel", "Evaluate quality of plants or crops."),
    (
        "Arts and Design",
        "Photoshop|Adobe Illustrator|Adobe InDesign",
        "Create images or other visual displays.",
    ),
    ("Humanities", "Writing|Reading Comprehension|Speaking", "Conduct historical research."),
    ("Sparse", "Writing", None),
    ("Interdisciplinary", "Python|SQL|Science|Mathematics", "Medicine and Dentistry"),
    ("Conflicting", "SQL|!Structured query language SQL|Python|?Writing", None),
    ("Tool alone", "Wireshark", None),
    (
        "Tool with general skills",
        "Wireshark|Writing|Active Listening|Critical Thinking|Speaking",
        None,
    ),
    ("General skills", "Writing|Active Listening|Critical Thinking|Speaking", None),
]

EXTRA = [
    ("Computer Science", "Programming|Systems Analysis", None),
    ("Software Engineering", "Git|PostgreSQL", "Develop software or computer applications."),
    (
        "AI and Data Science",
        "Python|Mathematics|Writing",
        "Analyze data to identify trends or relationships among variables.",
    ),
    (
        "Cybersecurity",
        "Wireshark|Troubleshooting",
        "Implement security measures for computer or information systems.",
    ),
    ("Electronics", "Repairing|Equipment Maintenance", "Computers and Electronics"),
    (
        "Electrical Engineering",
        "Troubleshooting|Technology Design",
        "Design electrical equipment or systems.",
    ),
    (
        "Mechanical Engineering",
        "AutoCAD|Equipment Selection",
        "Analyze design or requirements information for mechanical equipment or systems.",
    ),
    ("Civil Engineering", "AutoCAD|Critical Thinking", "Design structures or facilities."),
    ("Commerce and Finance", "Excel|Writing", "Analyze business or financial data."),
    ("Healthcare", "Service Orientation|Social Perceptiveness", "Medicine and Dentistry"),
    (
        "Agriculture",
        "Operations Monitoring|Quality Control Analysis",
        "Evaluate quality of plants or crops.",
    ),
    ("Arts and Design", "Writing|Photoshop", "Create images or other visual displays."),
    ("Humanities", "Reading Comprehension|Critical Thinking", "Conduct historical research."),
    (
        "Competing directions",
        "QuickBooks|Management of Financial Resources",
        "Design software applications.",
    ),
    (
        "Alias conflict",
        "SQL|!Structured query language SQL|Writing",
        "Design structures or facilities.",
    ),
    ("Project tool and academic subject", "Python|SQL", "Biology"),
]


def profile(terms, label):
    rows = []
    for term in terms.split("|"):
        rows.append(
            dict(
                name=term.lstrip("!?"),
                possession={"!": "does_not_have_skill", "?": "unknown"}.get(term[0], "has_skill"),
            )
        )
    contexts = []
    if label:
        ((uid, node),) = [
            (k, n)
            for k, n in graph()["nodes"].items()
            if n["name"] == label and n["kind"] in ("Knowledge", "DWA")
        ]
        contexts.append(
            dict(
                name=label,
                key=uid,
                role="activity" if node["kind"] == "DWA" else "field",
                confirmed=True,
            )
        )
    return StudentProfile(skills=rows, contexts=contexts)
