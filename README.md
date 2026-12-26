# Career Compass

Career Compass helps students from any discipline explore occupations using skills they confirm. No résumé or work experience is needed. It ranks 920 O*NET occupations, shows eight, explains each one from cited public facts, compares the skills involved and drafts a learning plan. A score measures closeness to documented occupational attributes. It is not a success prediction or an eligibility check.

## Install and run

You need Python 3.12 and Node 22.12 or newer. Run everything from the repository root.

**Windows (PowerShell)**

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install ".[dev,training,resume,embeddings,retrieval,llm,graph]"
npm --prefix frontend ci --no-audit --no-fund
python -m scripts.restore_model --pack Career-Compass-CC-SK10-offline-assets.zip
python -m scripts.fetch_encoder
python -m scripts.start
```

If PowerShell refuses to run the activation script, first run `Set-ExecutionPolicy -Scope Process RemoteSigned`. In Command Prompt, use `.venv\Scripts\activate.bat`.

**Mac with Apple Silicon**

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -c constraints-macos-arm64.txt ".[dev,training,resume,embeddings,retrieval,llm,graph]"
npm --prefix frontend ci --no-audit --no-fund
python -m scripts.restore_model
python -m scripts.fetch_encoder
python -m scripts.start
```

**Linux**

As on a Mac, but leave out `-c constraints-macos-arm64.txt` and add `--pack` to `restore_model` as on Windows. To avoid the large GPU build of PyTorch, add `--extra-index-url https://download.pytorch.org/whl/cpu`.

Open http://127.0.0.1:5173. The API runs on port 8000 and Ctrl+C stops both.

- **`restore_model`** retrains the ranker from public O*NET data on a Mac and checks every digest. Other processors round differently, so they need the [prepared pack](docs/skill_model/restore.md#windows-linux-and-intel-macs). Without a pack, use `--local` instead of `--pack …` to train a near-identical model there.
- **`fetch_encoder`** downloads a small public language model once (about 90 MB), so that "maths" finds Mathematics.
- **Evidence search** needs [one more step](docs/skill_model/restore.md#evidence-search).
- **Gemini** is off unless configured and started with `--gemini`.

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
