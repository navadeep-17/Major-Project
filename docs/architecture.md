# Architecture

One system, built in two phases. The first runs once and trains the model. The second runs each time a student asks, and trains nothing.

~~~mermaid
flowchart TD
  subgraph offline [Offline, once per computer]
    A[O*NET 31.0 archive] --> B[Import and validate]
    B --> C[Occupational graph<br/>920 occupations, 10,842 concepts, 93,805 links]
    C --> D[Word2Vec]
    D --> E[TransE]
    E --> F[Frozen occupation and concept vectors,<br/>starting relation vectors]
    F --> Q[Neighbourhood averages]
    Q --> G[Joint training<br/>GCN + GMF + evidence weights]
    P[Profiles drawn from<br/>training occupations] --> G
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
    Z -- thin profile --> F2[Follow-up questions]
    F2 -- student ticks some --> T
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

Each row feeds the next. B is the number of students in a batch.

| Stage | Code | Input | Output | What it does |
|---|---|---|---|---|
| Import | [`import_onet.py`](../scripts/import_onet.py) | O\*NET 31.0 ZIP | `data/processed/onet-31.0` | Checks the digest and every table, keeps source rows |
| Context graph | [`ml/graph.py`](../ml/graph.py) `build` | The same ZIP | `data/processed/context.json.gz` | Adds knowledge, tasks and detailed activities |
| Training graph | [`ml/data.py`](../ml/data.py) `load` | Both files | 93,805 links, labels 920 × 920 | Drops weak and suppressed ratings |
| Word2Vec | [`ml/embeddings.py`](../ml/embeddings.py) `word2vec` | Concept names | 11,762 × 32 | Skip-gram, then the mean of each name's words |
| TransE | [`ml/embeddings.py`](../ml/embeddings.py) `embed` | Word2Vec vectors, links | Entities 11,762 × 32, relations 8 × 32 | Moves occupation + relation close to concept |
| Neighbourhoods | [`ml/model.py`](../ml/model.py) `means` | Entities, links | 920 × 8 × 64 | Averages concepts and their other occupations |
| Student profiles | [`ml/data.py`](../ml/data.py) `Sampler.training` | Links | Up to 16 skills and 4 context items | Draws partial profiles. No real student |
| Joint training | [`ml/train.py`](../ml/train.py) `fit` | All of the above | `storage/model`, 21,925 trained numbers | Listwise loss, AdamW, best development epoch |
| Search index | [`build_evidence.py`](../scripts/build_evidence.py) | Catalogue, context graph | `data/evidence`, `storage/chroma` | Embeds 30,782 passages with MiniLM. Separate from the model |

[`scripts/restore_model.py`](../scripts/restore_model.py) runs every stage except the last and compares each file with [`ml/locks`](../ml/locks). See [Data](data.md).

## Online stages

| Stage | Endpoint | Code | Output |
|---|---|---|---|
| Read a résumé | `POST /resumes/review` | [`resume_parser.py`](../backend/app/services/resume_parser.py) | Suggestions the student must confirm |
| Match words to concepts | `POST /skills/normalize?supported=true` | [`concept_review.py`](../backend/app/services/concept_review.py) `review` | O\*NET names to choose from |
| Find study areas and activities | `POST /recommendations/context` | [`context_search.py`](../backend/app/services/context_search.py) | Items for the picker |
| Rank | `POST /recommendations/skills` | [`inference.py`](../backend/app/services/ranking/inference.py) `recommend` | Eight careers, and questions if the profile is thin |
| Show the calculation | `POST /recommendations/skills/inspect` | [`inspection.py`](../backend/app/services/ranking/inspection.py) `decompose` | Every part of the score |
| Explain | `POST /recommendations/explain/local`, or `/explain` for Gemini | [`explanations.py`](../backend/app/services/explanations.py) | Sentences with source rows |
| Compare skills | `POST /careers/{id}/skill-gaps` | [`gap_service.py`](../backend/app/services/gap_service.py) | Has, not yet, unknown |
| Plan learning | `POST /careers/{id}/roadmap` | [`learning_plan.py`](../backend/app/services/learning_plan.py) | Steps from reviewed resources |

Inside the rank step:

| Step | Code | Shape |
|---|---|---|
| Confirmed answers to concept numbers | `inference.py`, `features` and `reviewed` | Lists of numbers |
| Student vector p | `Ranker.student` | B × 32 |
| Occupation roots, messages and GMF factors | `Ranker.occupations` | 920 × 32, 920 × 8 × 32, 920 × 32 |
| Attention over the 8 relations | `Ranker.forward` | B × 920 × 8 |
| GCN and GMF scores | `Ranker.forward` | B × 920 each |
| Direct evidence | `Ranker.features` | B × 920 × 4 |
| Final score and order | `Ranker.forward`, then `recommend` | B × 920, then the first eight |

Ranking finishes before any explanation is written. No later stage can change the order.

## What is not part of the ranking

- **Gemini** receives numbered evidence for one career and never sees a score or a rank.
- **ChromaDB** finds passages for explanations and free-text search.
- **Neo4j** is an optional viewer of the same graph. The GCN needs the averages of all neighbours for all 920 occupations at once, and these never change after training. They are therefore computed once and stored with the model, so a request needs no database. `python -m evaluation.trace` rebuilds them from all 93,805 links to show that nothing differs.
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
