# Research history

The application serves CC-SK10 only. This page lists what came before it, what was rejected and where to find the exact code, plans and results. Nothing here is needed to run the project.

| Snapshot | Holds |
|---|---|
| [`522dd1a`](https://github.com/navadeep-17/Major-Project/tree/522dd1ab708dcc03012050ba70313e826def5051), tag `archive/pre-cleanup-522dd1a` | Everything before this cleanup: CC-SK1 to SK4, CC-SK10 and CC-SK11 |
| [`8514cfe`](https://github.com/navadeep-17/Major-Project/tree/8514cfe487a5445526dd615a8b9f3d47231ab086), tag `archive/pre-consolidation-8514cfe` | Everything before December 2026: questionnaire studies, CC-SK5 to SK9 |

## Studies

| Study | Question | Outcome | Record |
|---|---|---|---|
| SCIBS | Do GCN and GMF predict students' stated interest in jobs? | A simple ridge regression did best. Fusion chose GMF alone | [Results](https://github.com/navadeep-17/Major-Project/blob/8514cfe487a5445526dd615a8b9f3d47231ab086/evaluation/scibs_results.md) |
| Joint GCN and GMF | Does training them together help on the same questionnaire? | No clear gain over the ridge baseline on 43 students | [Results](https://github.com/navadeep-17/Major-Project/blob/8514cfe487a5445526dd615a8b9f3d47231ab086/docs/methodology/joint/results.md) |
| CC-KG1 | Does TransE recover hidden graph links? | Partly. Link recovery was modest | [Results](https://github.com/navadeep-17/Major-Project/blob/8514cfe487a5445526dd615a8b9f3d47231ab086/docs/methodology/joint/translation/results.md) |
| CC-OC1 | Can the graph rank jobs nobody rated? | It beat a scrambled graph but not a plain text description | [Report](https://github.com/navadeep-17/Major-Project/blob/8514cfe487a5445526dd615a8b9f3d47231ab086/docs/cold_start/README.md) |
| CC-SK1 | Can confirmed skills replace student identities? | Yes. The first skills model | [Report](https://github.com/navadeep-17/Major-Project/blob/8514cfe487a5445526dd615a8b9f3d47231ab086/docs/skill_model/README.md) |
| CC-SK2 | Does a masked training task help? | Not adopted. The gain was not clear | [Report](https://github.com/navadeep-17/Major-Project/blob/8514cfe487a5445526dd615a8b9f3d47231ab086/docs/skill_model/sk2/README.md) |
| CC-SK3 | Does a direct-evidence head help? | Adopted then | [Report](https://github.com/navadeep-17/Major-Project/blob/8514cfe487a5445526dd615a8b9f3d47231ab086/docs/skill_model/sk3/README.md) |
| CC-SK4 | Can study areas and activities be added? | Adopted then. Served until 25 December 2026 | [Report](https://github.com/navadeep-17/Major-Project/blob/8514cfe487a5445526dd615a8b9f3d47231ab086/docs/skill_model/sk4/README.md) |
| CC-SK5 | Does neural context help? | Not adopted. Retrieval fell | [Report](https://github.com/navadeep-17/Major-Project/blob/8514cfe487a5445526dd615a8b9f3d47231ab086/docs/skill_model/sk5/README.md) |
| CC-SK6 | Can GMF factors be generated from the graph? | Not adopted. The idea returned in CC-SK10 | [Report](https://github.com/navadeep-17/Major-Project/blob/8514cfe487a5445526dd615a8b9f3d47231ab086/docs/skill_model/sk6/README.md) |
| CC-SK7 | Can unseen occupations be ranked? | Not adopted. Four rules failed | [Report](https://github.com/navadeep-17/Major-Project/blob/8514cfe487a5445526dd615a8b9f3d47231ab086/docs/skill_model/sk7/README.md) |
| CC-SK8 | Do graded labels help? | Not adopted. Below its matched control | [Report](https://github.com/navadeep-17/Major-Project/blob/8514cfe487a5445526dd615a8b9f3d47231ab086/docs/skill_model/sk8/README.md) |
| CC-SK9 | How much should a chosen activity count? | Not adopted. Overlap and variety limits missed | [Report](https://github.com/navadeep-17/Major-Project/blob/8514cfe487a5445526dd615a8b9f3d47231ab086/docs/skill_model/sk9/README.md) |
| **CC-SK10** | Graded labels, one joint model, generated factors | **Adopted** in the third round, after two failed | [Evaluation](evaluation.md) |
| CC-SK11 | Should "I have" and "I want" be separate? | Not adopted. Two rules failed | [Report](https://github.com/navadeep-17/Major-Project/blob/522dd1ab708dcc03012050ba70313e826def5051/docs/skill_model/sk11/README.md) |

The sealed SCIBS test part was never opened. The 25 problems found in the December 2026 review, and their fixes, are in the [review findings](https://github.com/navadeep-17/Major-Project/blob/522dd1ab708dcc03012050ba70313e826def5051/docs/improvements.md).

## CC-SK11

CC-SK11 gave known and wanted things separate vectors. On 138 development careers its mean NDCG@8 was .199 against .186 for CC-SK10 (+.013, 98.75% interval .004 to .022). It failed two of eight rules fixed beforehand:

- Skills-only profiles could be ranked worse by more than .01.
- Careers with long attribute lists gained too much exposure.

About 50 trial fits were compared on those careers, so its figures are optimistic. The reserved careers were not scored. In that model the GCN helped GMF (+.008) and GMF did not help the GCN, the reverse of CC-SK10.

## Repeat an old result

```sh
git worktree add --detach ../Career-Compass-history archive/pre-cleanup-522dd1a
```

Work inside that folder and follow its own documents. CC-SK1 to SK4, CC-SK10 and its controls can be refitted there from public data on a Mac with Apple Silicon. The original weights, including those of the two rejected CC-SK10 rounds and CC-SK11, are kept privately by the project owner with checksums and are not published. To remove the folder later, run `git worktree remove ../Career-Compass-history`.

## Where files moved

| Before | Now |
|---|---|
| `ml/sk10/data.py`, `model.py`, `train.py` | `ml/data.py`, `ml/model.py`, `ml/train.py` |
| `ml/representations.py` and part of `ml/sk10/train.py` | `ml/embeddings.py` |
| `ml/sk4/build.py` | `ml/graph.py` |
| `ml/sk10/report.py` | `evaluation/ranking.py` |
| `docs/skill_model/sk10/*.json`, plans | `evaluation/records/` |
| `docs/skill_model/sk10/lock.json`, `sk4/graph.json` | `ml/locks/model.json`, `ml/locks/graph.json` |
| `backend/app/services/ranking/skills.py` | `ranking/inference.py` |
| `backend/app/services/ranking/graph.py` | `services/graph_service.py` |
| `backend/app/services/context_rank.py` | `context_search.py` |
| `evaluation/primary_trace.py`, `primary_index.py`, `primary_workflow.py`, `verify.py` | `trace.py`, `evidence_index.py`, `workflow.py`, `graph.py` |
| `scripts/model_assets.py` | `scripts/pack_model.py` |
| `scripts/ingest_evidence.py`, `build_evidence_index.py`, `refresh_evidence.py` | `scripts/build_evidence.py` |
| `docs/primary_methodology.md`, `docs/skill_model/sk10/README.md` | `docs/methodology.md`, `docs/evaluation.md` |
| `docs/skill_model/restore.md`, `docs/reuse.md`, `data/README.md` | `docs/data.md` |
| `private/cc-sk10` on each computer | `storage/model` |
| `private/cc-sk4/context.json.gz` on each computer | `data/processed/context.json.gz` |

`ml/skills`, `ml/sk2`, `ml/sk3`, the rest of `ml/sk4`, and `ml/sk11` were removed. They served only the comparison with CC-SK4 or a rejected study.
