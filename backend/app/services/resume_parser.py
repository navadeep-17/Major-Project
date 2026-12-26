"""Bounded local parsing and section-based proposals. No uploads are written to disk."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from time import monotonic
from unicodedata import category, normalize

from backend.app.repositories.occupation_facts import label_key
from backend.app.services.skill_normalizer import map_skill


class InvalidDocument(Exception):
    pass


def memory(process):
    """Bytes held by the worker. On Windows a venv python.exe starts the real one as a child."""
    total = process.memory_info().rss
    if sys.platform == "win32":
        import psutil

        for child in process.children(recursive=True):
            try:
                total += child.memory_info().rss
            except psutil.NoSuchProcess:
                pass
    return total


def parse(data, kind):
    import psutil

    worker = Path(__file__).with_name("resume_worker.py")
    # Isolated interpreter, no inherited credentials, no bytecode or diagnostic output.
    with subprocess.Popen(
        [sys.executable, "-IB", str(worker), kind],
        env={"SystemRoot": os.environ["SystemRoot"]} if sys.platform == "win32" else {},
        cwd=worker.parent,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    ) as proc:
        try:
            monitor = psutil.Process(proc.pid)
            deadline = monotonic() + 8
            while True:
                try:
                    output, _ = proc.communicate(data, timeout=0.05)
                    break
                except subprocess.TimeoutExpired:
                    data = None
                    if monotonic() > deadline:
                        raise InvalidDocument from None
                    try:
                        rss = memory(monitor)
                    except psutil.NoSuchProcess:
                        # The worker can exit between the pipe timeout and RSS sampling.
                        # The process table can report that before waitpid does, so allow a
                        # moment for Popen to confirm the exit. Then drain the pipes.
                        try:
                            proc.wait(timeout=1)
                        except subprocess.TimeoutExpired:
                            raise InvalidDocument from None
                        continue
                    if rss > 256 * 1024 * 1024:
                        raise InvalidDocument from None
            if proc.returncode == 3:
                raise ImportError
            if proc.returncode:
                raise InvalidDocument from None
            return json.loads(output)
        except (psutil.Error, ValueError, OSError):
            raise InvalidDocument from None
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()


HEADINGS = {
    "skills": (
        "skills",
        "technical skills",
        "core skills",
        "soft skills",
        "key skills",
        "skills and abilities",
        "competencies",
        "professional skills",
    ),
    "qualifications": (
        "education",
        "education and training",
        "academic background",
        "qualifications",
        "educational qualifications",
        "academic qualifications",
        "educational background",
        "qualification",
    ),
    "projects": (
        "projects",
        "project",
        "academic projects",
        "personal projects",
        "selected projects",
    ),
    "certifications": (
        "certifications",
        "certificates",
        "certification",
        "licenses and certifications",
    ),
    "experience": (
        "experience",
        "work history",
        "employment",
        "internship",
        "internships",
        "work experience",
        "professional experience",
    ),
    "other": (
        "contact",
        "references",
        "summary",
        "interests",
        "languages",
        "activities",
        "awards",
        "achievements",
        "hobbies",
        "objective",
        "profile",
        "personal details",
        "personal information",
        "contact information",
        "social links",
        "publications",
    ),
}
SECTIONS = {name: key for key, names in HEADINGS.items() for name in names}
CONTACT = re.compile(r"@|https?://|www\.|(?:\d[ ()+.-]*){8}|linkedin\.|github\.", re.I)
NEGATIONS = ("no", "not", "lack", "lacking", "without", "learning to", "not yet", "never")
NEGATION = re.compile(
    r"\b(?:"
    + "|".join(NEGATIONS)
    + r"|cannot|unfamiliar|haven[’']t|didn[’']t|don[’']t|can[’']t|isn[’']t)\b",
    re.I,
)


# Common Symbol/Wingdings list markers. Keep separators inside skill lists.
PDF_BULLETS = str.maketrans(dict.fromkeys("\uf0b7\uf0a7\uf0d8", "•"))
# Zero-width marks, and icon-font glyphs that stand alone. A glyph inside a word is unreadable
# text, so that line is still left out.
INVISIBLE = re.compile("[\u200b\u2060\ufeff]|(?<!\\S)[\ue000-\uf8ff]+(?!\\S)")
SOFT_WORD = re.compile(r"\w+(?:\u00ad+\w+)+")


def review_line(raw, words):
    text = INVISIBLE.sub("", normalize("NFKC", raw).translate(PDF_BULLETS))
    line = " ".join(text.split()).strip("•·▪*- ")
    if len(line) > 500:
        return ""
    if "\u00ad" in line:
        # Recover known words (including headings and negations). For unknown splits
        # preserve a boundary rather than silently inventing a compound token.
        def restore(match):
            parts = re.split("\u00ad+", match[0])
            tokens = []
            start = 0
            while start < len(parts):
                end = start + 1
                word = parts[start]
                while word.casefold() not in words and end < len(parts) and len(word) < 120:
                    word += parts[end]
                    end += 1
                if word.casefold() not in words:
                    word, end = parts[start], start + 1
                tokens.append(word)
                start = end
            return " ".join(tokens)

        compact = line.replace("\u00ad", "")
        # Keep contact headings visible to section handling and contact filters.
        line = (
            compact
            if CONTACT.search(compact)
            else " ".join(SOFT_WORD.sub(restore, line).replace("\u00ad", " ").split())
        )
    return "" if any(category(ch).startswith("C") for ch in line) else line


def pieces(raw):
    """Split one very long list at its separators. A denial must stay with what it denies."""
    if len(raw) <= 500 or NEGATION.search(raw) or CONTACT.search(raw):
        return [raw]
    rows = [""]
    for part in re.split(r"(?<=[,;|•·])", raw):
        if len(rows[-1]) + len(part) > 480:
            rows.append("")
        rows[-1] += part
    return rows


def proposals(text, concepts, software=None):
    from backend.app.services.software import PROSE_NAMES, mentions, software_match

    result = {key: [] for key in HEADINGS if key not in ("other", "experience")}
    seen = set()
    section = "other"
    labels = sorted({c.name for c in concepts}, key=len, reverse=True)
    label_keys = {label_key(label) for label in labels}
    words = {
        w.casefold()
        for name in (*labels, *PROSE_NAMES, *SECTIONS, *NEGATIONS)
        for w in name.split()
    }
    pattern = (
        re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, labels)) + r")(?!\w)", re.I)
        if labels
        else None
    )
    attempts = 0
    numbered = ((n, part) for n, raw in enumerate(text.splitlines(), 1) for part in pieces(raw))
    for number, raw in numbered:
        line = review_line(raw, words)
        if not line:
            continue
        heading, colon, rest = line.partition(":")
        key = heading.strip().casefold().replace("&", "and")
        if key in SECTIONS:
            section = SECTIONS[key]
            line = rest.strip()
        elif colon and section == "skills":
            # Check the whole statement before discarding a category prefix.
            if NEGATION.search(line) or CONTACT.search(line):
                continue
            # In "Writing: beginner" retain the skill, never infer proficiency.
            line = (
                f"{heading.strip()}, {rest.strip()}"
                if label_key(heading) in label_keys or software_match(heading, software or {})
                else rest.strip()
            )
        if not line or CONTACT.search(line):
            continue
        if section in ("qualifications", "projects", "certifications") and len(line) <= 120:
            identity = (section, line.casefold())
            if identity not in seen and len(result[section]) < 15:
                result[section].append({"text": line, "line": number})
                seen.add(identity)
        if NEGATION.search(line) or len(result["skills"]) >= 50:
            continue
        # Fuzzy matching is restricted to short entries in explicit skills lists.
        terms = re.split(r"[,;|•·/]", line) if section == "skills" else []
        if pattern and section in ("skills", "projects", "certifications"):
            terms.extend(m.group() for m in pattern.finditer(line))
        if software and section in ("projects", "certifications", "experience", "skills"):
            terms.extend(mentions(line, software))
        for term in terms:
            term = term.strip(" .-")
            identity = ("skills", term.casefold())
            if not 1 <= len(term) <= 120 or identity in seen:
                continue
            if attempts >= 150 or len(result["skills"]) >= 50:
                break
            attempts += 1
            seen.add(identity)
            mapping = software_match(term, software or {}) or map_skill(term, concepts)
            if mapping.canonical_element_id:
                concept = ("canonical", mapping.canonical_element_id)
                if concept in seen:
                    continue
                seen.add(concept)
            if mapping.candidates:
                result["skills"].append({"line": number, "mapping": mapping})
    return result
