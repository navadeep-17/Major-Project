# Career Compass

Career Compass helps students from any discipline explore occupations using skills they confirm. No résumé or work experience is needed. It ranks 920 O*NET occupations, shows eight, explains each one from cited public facts, compares the skills involved and drafts a learning plan. A score measures closeness to documented occupational attributes. It is not a success prediction or an eligibility check.

## Install and run

Python 3.12 and Node 22.12 or newer. On Apple Silicon, from the repository root:

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -c constraints-macos-arm64.txt '.[dev,training,resume,embeddings,retrieval,llm,graph]'
npm --prefix frontend ci --no-audit --no-fund
python -m scripts.restore_model
python -m scripts.start
```

Open http://127.0.0.1:5173. The API runs on port 8000 and Ctrl+C stops both.

`restore_model` downloads the public O*NET archive, retrains the served ranker and checks every digest, in about 30 seconds plus the download. On other platforms leave out the constraints file. If the digests differ there, use the [prepared asset pack](docs/skill_model/restore.md#a-machine-that-cannot-rebuild). Evidence search needs [one more step](docs/skill_model/restore.md#evidence-search). Gemini is off unless configured and started with `--gemini`.

## Reading guide

| Question | Read |
| --- | --- |
| How is a score produced? | [Methodology, equations and a worked example](docs/primary_methodology.md) |
| What was measured, and what failed? | [CC-SK10 results](docs/skill_model/sk10/README.md) |
| What can the dissertation claim? | [Dissertation guide](docs/dissertation.md) |
| How do I demonstrate and defend it? | [Demo and viva](docs/viva.md) |
| Which file does what? | [Model code map](ml/README.md) |
| What is implemented and checked? | [Status](docs/implementation_status.md), [review findings](docs/improvements.md) and [verification](docs/verification.md) |
| What data may I reuse? | [Data policy](data/README.md) and [attribution](docs/reuse.md) |
