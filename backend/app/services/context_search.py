"""Find reviewed context concepts and the careers that document them."""

from collections import defaultdict
from functools import lru_cache

from backend.app.repositories.occupation_facts import label_key
from backend.app.services.context_graph import graph, unique


@lru_cache(maxsize=1)
def columns(identity):
    z = graph()
    indices = defaultdict(dict)
    for code in z["rows"]:
        for r, n in unique(z, code):
            if n["kind"] == "Knowledge":
                score = (r["value"] - 1) / 4
            elif n["kind"] == "DWA":
                score = 1.0
            else:
                continue
            indices[r["key"]][code] = (score, r)
    return indices


def strengths():
    return columns(id(graph()))


def search(query):
    if not any(ch.isalnum() for ch in query):
        return []
    z = graph()
    keys = list(strengths())
    exact = [k for k in keys if label_key(query) == label_key(z["nodes"][k]["name"])]
    # From the start of a word, so "art" does not find "start".
    typed = " " + label_key(query)
    literal = [k for k in keys if typed in " " + label_key(z["nodes"][k]["name"])]
    if not exact:
        from backend.app.services.embeddings import EmbeddingsUnavailable, encode, local_encoder

        try:
            sims = vectors(id(z)) @ encode(local_encoder(), [query])[0]
            literal = literal[:3] + [keys[i] for i in (-sims).argsort()[:6] if sims[i] >= 0.35]
        except EmbeddingsUnavailable:
            pass
    return [dict(key=k, **z["nodes"][k]) for k in list(dict.fromkeys(exact + literal))[:6]]


@lru_cache(maxsize=1)
def vectors(identity):
    from backend.app.services.embeddings import encode, local_encoder

    z = graph()
    return encode(local_encoder(), [z["nodes"][k]["name"] for k in strengths()])
