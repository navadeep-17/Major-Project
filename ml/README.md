# Model code map

Run modules from the repository root with `python -m`.

| Step | File |
|---|---|
| Screen occupations and skills | [skills/data.py](skills/data.py) |
| Build the context graph (knowledge, activities, related occupations) | [sk4/build.py](sk4/build.py) |
| Typed graph, labels, partitions, synthetic profiles | [sk10/data.py](sk10/data.py) |
| Word2Vec | [representations.py](representations.py) |
| TransE, joint training, controls | [sk10/train.py](sk10/train.py) |
| Student encoder, GCN, GMF, evidence, score | [sk10/model.py](sk10/model.py) |
| Adoption rules | [sk10/report.py](sk10/report.py) |
| Serving | [ranking/skills.py](../backend/app/services/ranking/skills.py) |
| Score breakdown | [ranking/inspection.py](../backend/app/services/ranking/inspection.py) |

`ml/skills` (SK1), `ml/sk2`, `ml/sk3` and `ml/sk4` build the CC-SK4 baseline, which the comparison study still scores. No request updates any weight.

The [results page](../docs/skill_model/sk10/README.md) gives the commands to rebuild, verify and refit.
