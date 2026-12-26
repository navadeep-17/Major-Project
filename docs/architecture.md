# Architecture

One system, built in two phases. The first runs once and trains the model. The second runs each time a student asks, and trains nothing.

~~~mermaid
flowchart TD
  subgraph offline [Offline, once per computer]
    A[O*NET 31.0 archive] --> B[Import and validate]
    B --> C[Occupational graph<br/>920 occupations, 10,842 concepts, 93,805 links]
    C --> D[Word2Vec]
    D --> E[TransE]
    E --> F[Frozen occupation, concept<br/>and relation vectors]
    F --> G[Joint training<br/>GCN + GMF + evidence weights]
    R[O*NET Related Occupations<br/>graded labels] --> G
    G --> H[(Model file)]
    B --> I[(Search index<br/>30,782 cited passages)]
  end
  subgraph online [Online, each request]
    S[Typed skills or résumé] --> T[Student confirms every item]
    T --> U[Match to O*NET concepts]
    U --> V[Student encoder]
    V --> W[GCN score]
    V --> X[GMF score]
    U --> Y[Direct evidence]
    W --> Z[Joint score for 920 occupations]
    X --> Z
    Y --> Z
    Z --> K[Eight careers]
    K --> L[Cited explanation<br/>Gemini optional]
    K --> M[Skill comparison]
    M --> N[Learning plan]
  end
  H -. loaded, never changed .-> V
  I -. passages .-> L
~~~

The GCN and GMF run side by side. Both read the same student vector and the same graph vectors, and they are trained together under one loss. The [methodology](methodology.md) gives the equations.

## Where is each step?

| Question | File | What to read |
|---|---|---|
| Where is the dataset processed? | [`scripts/import_onet.py`](../scripts/import_onet.py) | Checks the archive digest and writes the catalogue |
| Where is the knowledge graph built? | [`ml/graph.py`](../ml/graph.py), [`ml/data.py`](../ml/data.py) | `build` adds knowledge, tasks and activities. `load` makes the graph the model trains on |
| Where are Word2Vec and TransE? | [`ml/embeddings.py`](../ml/embeddings.py) | `word2vec`, then `embed` |
| Where is the student encoder? | [`ml/model.py`](../ml/model.py) | `Ranker.student` |
| Where is the GCN? | [`ml/model.py`](../ml/model.py) | `Ranker.forward`, from `message` to `gcn` |
| Where is the GMF? | [`ml/model.py`](../ml/model.py) | `Ranker.occupations` makes the factors. `Ranker.forward` computes `gmf` |
| Where are they trained together? | [`ml/train.py`](../ml/train.py) | `fit` |
| Where does a real request get its ranking? | [`backend/app/services/ranking/inference.py`](../backend/app/services/ranking/inference.py) | `recommend`, which calls `score` |
| Where are RAG and Gemini? | [`retrieval.py`](../backend/app/services/retrieval.py), [`explanations.py`](../backend/app/services/explanations.py), [`synthesis.py`](../backend/app/services/synthesis.py), [`sentence_check.py`](../backend/app/services/sentence_check.py) | Search, local explanation, Gemini request, check of each sentence |

## Offline stages

| Stage | Input | Output | Code |
|---|---|---|---|
| Import | O\*NET 31.0 ZIP | `data/processed/onet-31.0` | [`scripts/import_onet.py`](../scripts/import_onet.py) |
| Context graph | Catalogue and the same ZIP | `data/processed/context.json.gz` | [`ml/graph.py`](../ml/graph.py) |
| Graph for training | Both files above | Links in memory | [`ml/data.py`](../ml/data.py) |
| Embeddings | Links and concept names | Frozen vectors | [`ml/embeddings.py`](../ml/embeddings.py) |
| Joint training | Vectors and graded labels | `storage/model` | [`ml/train.py`](../ml/train.py) |
| Search index | Catalogue and context graph | `data/evidence`, `storage/chroma` | [`scripts/build_evidence.py`](../scripts/build_evidence.py) |

[`scripts/restore_model.py`](../scripts/restore_model.py) runs every stage except the last and compares each file with [`ml/locks`](../ml/locks). See [Data](data.md).

## Online stages

| Stage | Endpoint | Code |
|---|---|---|
| Read a résumé | `POST /resumes/review` | [`resume_parser.py`](../backend/app/services/resume_parser.py) |
| Match words to concepts | `POST /skills/normalize` | [`skill_normalizer.py`](../backend/app/services/skill_normalizer.py), [`concept_review.py`](../backend/app/services/concept_review.py) |
| Find study areas and activities | `POST /recommendations/context` | [`context_search.py`](../backend/app/services/context_search.py) |
| Rank | `POST /recommendations/skills` | [`ranking/inference.py`](../backend/app/services/ranking/inference.py) |
| Break a score into parts | `POST /recommendations/skills/inspect` | [`ranking/inspection.py`](../backend/app/services/ranking/inspection.py) |
| Explain | `POST /recommendations/explain/local`, or `/explain` for Gemini | [`explanations.py`](../backend/app/services/explanations.py) |
| Compare skills | `POST /careers/{id}/skill-gaps` | [`gap_service.py`](../backend/app/services/gap_service.py) |
| Plan learning | `POST /careers/{id}/roadmap` | [`learning_plan.py`](../backend/app/services/learning_plan.py), [`resource_matcher.py`](../backend/app/services/resource_matcher.py) |

Ranking finishes before any explanation is written. No later stage can change the order.

## What is not part of the ranking

- **Gemini** receives numbered evidence for one career and never sees a score or a rank.
- **ChromaDB** finds passages for explanations and free-text search.
- **Neo4j** is an optional viewer of the same graph. The model's inputs come from the catalogue, and `python -m evaluation.trace` rebuilds them from all 93,805 links.
- **Résumé files, names and notes** are never read by the model. It receives only confirmed concepts.

## Folders

| Folder | Contents |
|---|---|
| `backend/app/routes` | HTTP endpoints |
| `backend/app/schemas` | Request and response validation |
| `backend/app/services` | Ranking, explanation, comparison, plans and résumé reading |
| `backend/app/repositories` | Catalogue and account storage |
| `backend/tests` | Backend and model tests |
| `frontend/src` | React interface |
| `frontend/tests` | Browser tests |
| `ml` | The model and its training |
| `ml/locks` | Digests of the published graph and model |
| `evaluation` | Commands that repeat published results |
| `evaluation/records` | Plans, results and digests, kept as published |
| `scripts` | Setup and start commands |
| `data` | Reviewed learning resources and one fictional profile. Downloads stay out of Git |
| `docs` | These pages |

The backend uses `ml/model.py` for the forward pass, so training and serving share one definition of the model.
