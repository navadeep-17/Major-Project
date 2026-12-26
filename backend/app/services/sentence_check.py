"""Decide whether one generated sentence may be shown, by comparing its words with its sources.

Every word must come from the cited rows or from the short list of ordinary words below, so an
invented name, number, tool, qualification or duty is refused without knowing it in advance. The
check is lexical. It cannot prove that the sources entail a sentence, so the interface prints the
cited text under each one.
"""

import re

MAX_CHARS = 280
MAX_WORDS = 40
MIN_WORDS = 5
# Words found neither in the cited rows nor in the ordinary list. Allowing one let 25 of 102
# written false sentences through instead of 1. See docs/verification.md.
MAX_OUTSIDE = 0

WORD = re.compile(r"[^\W_]+(?:['’.*&][^\W_]+)*[+#]*")
MARKS = re.compile(r"[\s,.&'’()/®–—-]*")

FUNCTION = frozenset(
    """a about across after along also am among an and any are as at be because been before being
    between both but by can could did do does during each either for from had has have having
    here how i if in into is it its itself just may might more of on one or other our out
    over own rather same since so some such than that the their them then there these they
    this those through to together too under up us was way ways we were what when where
    whether which while who whose why will with within would you your yours yourself
    o*net""".split()
)
# For talking about a student and a career. None of these states a fact on its own.
ORDINARY = FUNCTION | frozenset(
    """activities activity aim aims align aligns alongside area areas associated build career
    careers choice choose chose chosen confirm confirmed connect connected connection
    connects consider considering course courses cover covers describe described describes
    documentation drawn draws example explore explored exploring far field first goal goals
    guide guides help helpful helps include included includes including interest interested
    interests involve involved involves job kind knowledge learn learning like line lines
    link linked links list listed lists look looking looks mean means mention mentioned name
    named names next occupation occupations option page part people place places point
    practice practise practising preparation prepare preparing record recorded records relate
    related relates relevant resource resources reviewed role said say says selected skill
    skills software start started starting stated step student students study studying
    subject subjects support supports task tasks told tool tools topic try turn turns typical
    typically use used useful uses using want wish work working works worth yet""".split()
)

# Refused even when the source uses the word, unless the whole row is copied exactly.
CLAIMS = re.compile(
    r"\b(?:suit(?:s|ed|ab\w*)?|ideal(?:ly)?|perfect(?:ly)?|(?:meant|made|cut out) for"
    r"|(?:right|good|great|strong|natural|excellent|close|clear) (?:career|choice|fit|match|path)"
    r"|start(?:s|ing)? (?:\w+ ){0,2}(?:career|job|occupation|role|work)|o\*net (?:has )?confirm\w*"
    r"|your (?:career|job|occupation)(?! goal)|guarante\w*|assur\w*|promis\w*|you(?: will|['’]ll)"
    r"|succe(?:ed|ss)\w*|salar\w*|wages?|pay(?:s|ing)?|paid|earn\w*|income|lucrative"
    r"|licen[cs]\w*|eligib\w*|percent\w*|probab\w*|(?:un)?likel\w*|chances?|odds"
    r"|scor(?:e|es|ed|ing)|rank\w*|rat(?:ed|ings?)|lack\w*|missing|gaps?|deficien\w*)\b"
)
# All a sentence may say about the student. "You know" or "you can" would be a guess.
YOU = re.compile(
    r"\byou\b(?! (?:(?:have )?(?:also )?(?:confirmed|chose|chosen|said|stated|selected|named)"
    r"|have not|are not sure|may|might|could|would|want|wish|like|choose)\b)"
)
# In these topics nothing may be described as the student's own.
OPEN_TOPICS = ("preparation", "resources")
# Having a skill is not wanting it, so neither topic may use the other's words for the student.
OTHER_ROLE = {
    "skills": re.compile(r"\b(?:interest(?:s|ed)?|aims?|goals?|want|wish)\b"),
    "interests": re.compile(r"\b(?:skills?|knowledge)\b"),
}
ENDINGS = """ations ation ators ating ated ates ator ate ments ment ings ing ions ion ers er ed es
    is s ly e y""".split()


def words(text):
    text = text.casefold().replace("’", "'").replace("data base", "database")
    return [word.removesuffix("'s") for word in WORD.findall(text)]


def stem(word):
    """Crude on purpose: analyze, analysis and analysing meet. No dictionary is involved."""
    word = re.sub(r"(?<=\w{2})ie[sd]$", "y", word.replace("z", "s"))
    while ending := next((e for e in ENDINGS if word.endswith(e) and len(word) > len(e) + 2), ""):
        word = word.removesuffix(ending)
        if word[-1] == word[-2] and word[-1] not in "aeiouls":
            word = word[:-1]
    return word


def stems(text, leave_out=ORDINARY):
    return [stem(word) for word in words(text) if word not in leave_out]


def without_copies(text, rows):
    """Leave out names and statements copied exactly from a cited row."""
    for row in sorted(rows, key=lambda r: -len(r.text)):
        text = re.sub(rf"(?<!\w){re.escape(row.text.rstrip('.'))}(?![\w+#])", " ", text)
    return text


def outside(text, rows, career):
    """Words that neither the cited rows, the career title nor the ordinary list contain."""
    known = {word for row in rows for word in stems(f"{row.text} {row.note} {row.student}")}
    known.update(stems(career))
    return [word for word in stems(text) if word not in known]


def reordered(text, rows, career):
    """Whether words of the one cited task left its order. A swap can reverse the meaning."""
    (task,) = [row for row in rows if row.topic == "work"]
    # Words that the career title or another cited row also has may stand anywhere.
    others = [f"{r.text} {r.note} {r.student}" for r in rows if r is not task]
    free = set(stems(" ".join([career, *others])))
    source = [word for word in stems(task.text) if word not in free]
    rest = iter(source)
    return any(word not in rest for word in stems(text) if word in source)


def problem(topic, text, rows, career):
    """The first rule that a sentence breaks, or None. `rows` are the rows it cites."""
    rest = without_copies(text, rows)
    lower = rest.casefold()
    if (
        len(text) > MAX_CHARS
        or not MIN_WORDS <= len(words(text)) <= MAX_WORDS
        or not text.endswith(".")
        or re.search(r"\.\s|//", rest)
        or not MARKS.fullmatch(WORD.sub("", rest))
    ):
        return "shape"
    if CLAIMS.search(lower):
        return "claim"
    # The wording of an open item is fixed, so an unknown is never called an absence.
    if any(row.student.startswith("not ") and row.student not in lower for row in rows):
        return "student"
    if YOU.search(lower) or topic in OPEN_TOPICS and re.search(r"\byour\b", lower):
        return "student"
    if topic in OTHER_ROLE and OTHER_ROLE[topic].search(lower):
        return "student"
    if len(outside(text, rows, career)) > MAX_OUTSIDE:
        return "source"
    used = set(stems(text, leave_out=FUNCTION))
    for row in rows:
        if row.in_full and row.text.casefold() not in text.casefold():
            return "source"
        if not used & set(stems(row.text, leave_out=FUNCTION)):
            return "evidence"
    tasks = sum(row.topic == "work" for row in rows)
    return "order" if tasks > 1 or tasks and reordered(text, rows, career) else None
