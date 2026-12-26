# Data and model files

Git holds code, documents, reviewed learning resources and results. Downloads, weights, accounts and keys stay on each computer.

## Dataset

The only dataset behind the ranking is the [O\*NET 31.0 Database](https://www.onetcenter.org/database.html), August 2026. `restore_model` downloads the official text archive and refuses any file whose SHA-256 is not `6883548adf5fde64cf6f801b35d15519c9225f2732c3cab0e281c652d16b23a9`.

No student data was used for training, and none is supplied. The training labels are O\*NET's published Related Occupations.

## Knowledge graph

The graph is stored in two layers that share occupation codes.

| Layer | Contents | Made by |
|---|---|---|
| Catalogue | 10,050 nodes and 251,592 links: skills, activities, interests, software | `scripts/import_onet.py` |
| Context | Knowledge areas, tasks and detailed activities | `ml/graph.py` |

The model trains on 93,805 of these links, for the 920 occupations with enough evidence. [Selection rules](methodology.md#1-knowledge-graph). `python -m evaluation.graph` checks the catalogue layer against its manifest.

**Neo4j is optional.** It only lets you browse the graph. On a Mac with Apple Silicon and Java 21, an isolated copy can be run from two archives placed in `private/neo-lab`, `neo.tar.gz` and `java.tar.gz`:

```sh
python -m scripts.neo4j_lab init
python -m scripts.neo4j_lab start
python -m scripts.neo4j_lab import
python -m scripts.neo4j_lab verify
python -m scripts.neo4j_lab stop
```

For any other local Neo4j, set the `NEO4J_` values in `.env` and run `python -m scripts.build_graph --import-neo4j`.

## Model

### Mac with Apple Silicon

```sh
python -m scripts.restore_model
```

This imports the archive, builds the graph, fits the embeddings and the model, and compares every file with the [published digests](../ml/locks/model.json). Any difference stops it and nothing is kept. A file that already matches is left alone. If the command is interrupted, run it again. It continues safely, and any folder named `storage/.restore-…` that was left behind can be deleted. The import reuses the recorded download date, 2026-12-23, because the date is part of the catalogue's identity.

### Windows, Linux and Intel Macs

Processors round some sums differently, so these computers cannot repeat the published weights. There are two choices.

**Train a near-identical copy.** It needs the internet once and a few minutes.

```sh
python -m scripts.restore_model --local
```

The copy is kept only if it ranks the development careers within .005 of the published model. The order can differ slightly from the documented examples, and *How matches are calculated* then says that the model was trained on this computer.

**Install the exact model from a pack.** On a Mac where `restore_model` succeeded, run `python -m scripts.pack_model`. It writes an 18 MB ZIP to `artifacts/` and uploads nothing. Give the ZIP to the other computer directly, do not unzip it, and run:

```sh
python -m scripts.restore_model --pack Career-Compass-CC-SK10-offline-assets.zip
```

This works offline. Every file is checked before it is written, and a different model already in place is never replaced.

## Evidence search

Ranking and local explanations work without this. Free-text search inside a career needs it.

```sh
python -m scripts.fetch_encoder
python -m scripts.build_evidence
```

The second command can take up to 10 minutes and builds 30,782 cited passages. The old index is replaced only when the new one is complete.

## Local files

| Path | Contents |
|---|---|
| `data/raw` | The O\*NET archive |
| `data/processed` | Catalogue and context graph |
| `data/evidence` | Cited passages |
| `storage/model` | The model and its concept list |
| `storage/chroma` | Search index |
| `storage/*.sqlite3` | Accounts, only if a student agreed |
| `artifacts` | The model pack |
| `private` | Anything personal or restricted. Never read by the application |

All of these are ignored by Git.

## Rules

- Never commit real profiles, résumés, feedback, request logs or keys.
- `data/demo/profile.example.json` is fictional. `data/resources/reviewed.json` holds public titles, links, facts and activities written for this project.
- The SCIBS questionnaire data from earlier studies is not in this repository or its working folder. Its sealed test part has never been opened.

## Attribution

**O\*NET.** This project includes information from the [O\*NET 31.0 Database](https://www.onetcenter.org/database.html) by the U.S. Department of Labor, Employment and Training Administration (USDOL/ETA), used under the [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) licence. O\*NET® is a trademark of USDOL/ETA. The data was normalised and reorganised. USDOL/ETA has not approved, endorsed or tested these modifications. No O\*NET questionnaire was copied. `backend/tests/fixtures/narrative.json` quotes short O\*NET statements under the same licence.

**Learning resources.** 62 public pages from 28 sites are linked, and no course content is copied. On 25 December 2026 every link answered and its title matched. Which skill a page teaches is the reviewer's judgement.

**Encoder.** `sentence-transformers/all-MiniLM-L6-v2`, at the revision fixed in [`embeddings.py`](../backend/app/services/embeddings.py), Apache 2.0.

**Typeface.** Overpass, copyright 2021 The Overpass Project Authors, under the [SIL Open Font License 1.1](../frontend/src/styles/fonts/overpass-OFL.txt).

**Method.** Adapted from [Xu and Gao, 2026](https://doi.org/10.1007/s44163-026-00996-9). No code from the paper was used. [What was adapted](methodology.md#relation-to-the-base-paper).

No licence has been chosen for this project's own code.
