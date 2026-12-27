# Career Compass

[![Checks](https://github.com/navadeep-17/Major-Project/actions/workflows/checks.yml/badge.svg)](https://github.com/navadeep-17/Major-Project/actions/workflows/checks.yml)

Career Compass helps students from any discipline find careers that use skills they already have. It shows why each career came up, which skills matter there, and what to learn next. No résumé, account or work experience is needed.

It is a final-year B.Tech project inspired by [KGIMCS (Xu and Gao, 2026)](https://link.springer.com/article/10.1007/s44163-026-00996-9), which combines a knowledge graph, a graph network and matrix factorization.

![Eight careers for a fictional student, with a coloured line from each skill to the careers that use it](docs/images/matches.png)

## What a student can do

- **Build a profile.** Type skills, paste a list, or read a PDF or DOCX résumé on this computer. The student confirms every item.
- **See eight careers** ranked from 920, each with the O\*NET records behind it.
- **Answer a few optional questions** when a profile is too thin to tell careers apart.
- **Compare skills** with a career. A skill they haven't mentioned is shown as unknown, never as missing.
- **Browse all 1,016 occupations** by title or career family.
- **Plan learning** from reviewed resources and practice steps based on the career's own tasks.

![Skill comparison for one career, separating skills the student has from skills they have not mentioned](docs/images/compare.png)

## Quick start

You need [Git](https://git-scm.com), [Python 3.12](https://www.python.org/downloads/) and [Node 22.12 or newer](https://nodejs.org). The first setup needs the internet and takes about 5 to 10 minutes. No API key is needed.

**Windows (PowerShell)**

```powershell
git clone https://github.com/navadeep-17/Major-Project.git
cd Major-Project
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install ".[dev,training,resume,embeddings,retrieval,llm,graph]"
npm --prefix frontend ci --no-audit --no-fund
python -m scripts.restore_model --local
python -m scripts.fetch_encoder
python -m scripts.start
```

**Mac with Apple Silicon**

```sh
git clone https://github.com/navadeep-17/Major-Project.git
cd Major-Project
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -c constraints-macos-arm64.txt ".[dev,training,resume,embeddings,retrieval,llm,graph]"
npm --prefix frontend ci --no-audit --no-fund
python -m scripts.restore_model
python -m scripts.fetch_encoder
python -m scripts.start
```

**Linux:** follow the Mac steps, but leave out `-c constraints-macos-arm64.txt` and use `restore_model --local`. Add `--extra-index-url https://download.pytorch.org/whl/cpu` to the `pip install` line to avoid the large GPU build of PyTorch.

Then open **http://127.0.0.1:5173**. Press Ctrl+C to stop. Next time, activate `.venv` and run only `python -m scripts.start`.

### What the model step does

Trained weights are not stored in Git, so each computer gets them once.

| Command | Use it when | Result |
| --- | --- | --- |
| `restore_model` | You have a Mac with Apple Silicon | The exact published model, rebuilt from public data |
| `restore_model --local` | You have any other computer | A near-identical model trained there in a few minutes. The order can differ slightly, and the app says so |
| `restore_model --pack <zip>` | Someone gave you the model zip | The exact published model, without training |

More detail is in [Data and model files](docs/data.md#model).

### Optional features

- **Search inside career evidence:** run `python -m scripts.build_evidence`. It can take up to 10 minutes.
- **Gemini summary:** first run `python -m scripts.fetch_encoder` and `python -m scripts.build_evidence` if you skipped either step. Gemini requires both. Then copy `.env.example` to `.env`, fill in `LLM_MODEL` and `LLM_API_KEY`, and start with `python -m scripts.start --gemini`. Google may charge for its use.

### Check the installation

With the servers running, open [local readiness](http://127.0.0.1:8000/ready).
The first check may take a moment to load local files. Ranking requires
`catalogue`, `model` and `context_graph` to be true. Otherwise the response is HTTP 503.
Every match uses the context graph for career preparation details, even with no
optional profile information. If it is missing, repeat the model restore step above.
If the catalogue is unavailable, its dependent checks are skipped and shown as false.
`encoder` and `evidence_index` are optional for ranking and required for
evidence search and Gemini. This check does not contact Google or verify credentials.
Local cited explanations work without Gemini. `/health` only checks server liveness.

### If something goes wrong

| Problem | Fix |
| --- | --- |
| PowerShell will not run `Activate.ps1` | Run `Set-ExecutionPolicy -Scope Process RemoteSigned`, then try again. In Command Prompt, use `.venv\Scripts\activate.bat` |
| `restore_model` stops and says this processor rounds differently | Add `--local` |
| `restore_model` was interrupted | Run it again. If it says the downloaded file is damaged, delete that file first |
| Careers cannot be ranked | The model step has not finished. Run it again |
| "maths" does not find Mathematics | Run `python -m scripts.fetch_encoder` |
| A port is already in use | Close the other program using port 5173 or 8000 |

## How it works

```mermaid
flowchart LR
  A[Confirmed skills,<br/>study and interests] --> B[Student vector]
  O[(O*NET 31.0<br/>knowledge graph)] --> W[Word2Vec, then TransE]
  W --> B
  W --> G[GCN]
  W --> M[GMF]
  B --> G
  B --> M
  G --> S[Joint score]
  M --> S
  O --> E[Direct evidence]
  A --> E
  E --> S
  S --> T[Eight careers]
  T --> X[Cited explanation]
  T --> C[Skill comparison]
  C --> L[Learning plan]
```

One model, CC-SK10, does all of the ranking. Explanations are written afterwards from cited source rows. Gemini is optional, never sees the scores and cannot change the order. The [methodology](docs/methodology.md) has the equations, a worked example and a comparison with the base paper.

## Results

The test asks how well the ranker finds O\*NET's published related careers for 322 careers it had never been scored on. Higher is better.

| Method | NDCG@8 |
| --- | --- |
| **CC-SK10 (in use)** | **.196** |
| Rarity-weighted skill overlap | .151 |
| CC-SK4 (previous model) | .130 |
| Direct skill overlap | .108 |
| MiniLM text similarity | .083 |

**What this does not show**

- This is not a strict cold-start test. The 322 careers had no training labels, but their O\*NET links were in the graph the model learned from.
- No student has judged these lists. The score is not a prediction of success, suitability or eligibility.
- In CC-SK10, the GCN adds nothing measurable beyond GMF.
- A newer model, CC-SK11, scored higher overall on development careers but failed two rules fixed beforehand, so it was [not adopted](docs/history.md#cc-sk11).
- O\*NET describes work in the United States. Indian qualifications, licences and job-market data are not included.

All rounds, including the failed ones, are in the [evaluation](docs/evaluation.md).

## Privacy

- Nothing is stored unless a student creates an account and agrees. They can delete everything later.
- Résumés are read on this computer and are never sent anywhere.
- Gemini is off by default. It is for adults only, asks for consent each time, and the page lists what would be sent.

## Project layout

| Folder | Contents |
| --- | --- |
| `backend/` | FastAPI server: ranking, explanations, comparison, plans, accounts |
| `frontend/` | React and TypeScript interface, with browser tests |
| `ml/` | The model: graph, embeddings, GCN and GMF, training |
| `scripts/` | Setup, data import and start commands |
| `evaluation/` | Commands that repeat published results, and the records they are compared with |
| `data/` | Reviewed learning resources. Large files stay out of Git |
| `docs/` | The documents listed below |

## Tests

```sh
python -m pytest
ruff check .
npm --prefix frontend run build
python frontend/tests/local.py
```

The last command runs the browser tests and needs Chrome or Edge and the evidence index. GitHub runs all of these on Windows and Ubuntu. See [verification](docs/verification.md).

## Documents

| Question | Read |
| --- | --- |
| How does the whole system fit together, and which file does what? | [Architecture](docs/architecture.md) |
| How is a score calculated? | [Methodology](docs/methodology.md) |
| Where do the data, graph and model come from? | [Data and model files](docs/data.md) |
| What was measured, and what failed? | [Evaluation](docs/evaluation.md) |
| What was checked? | [Verification](docs/verification.md) |
| What can the dissertation claim? | [Dissertation guide](docs/dissertation.md) |
| How do I demonstrate and defend it? | [Demo and viva](docs/viva.md) |
| What is finished, and what is not? | [Status](docs/implementation_status.md) |
| What was tried before? | [Research history](docs/history.md) |

## Data and attribution

This project includes information from the [O\*NET 31.0 Database](https://www.onetcenter.org/database.html) by the U.S. Department of Labor, Employment and Training Administration (USDOL/ETA), used under the [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) licence. O\*NET® is a trademark of USDOL/ETA. The data was modified, and USDOL/ETA has not approved, endorsed or tested these modifications.
