# Verification

Run on 25 December 2026 on Apple Silicon, macOS, Python 3.12.16.

```sh
export HF_HUB_OFFLINE=1
python -m pytest
ruff check .
python -m scripts.restore_model --baseline
python -m evaluation.primary_trace
python -m evaluation.parity
python -m evaluation.verify
python -m evaluation.primary_index
python -m evaluation.primary_workflow
python frontend/tests/launch.py   # start the application, rank once, stop it
python frontend/tests/local.py    # browser suites, on Windows, Linux or a Mac
```

`local.py` finds Chrome by itself. Set `CHROME_PATH` to use another copy, or `BROWSER_CHANNEL=msedge` for Edge.

| Check | Result |
| --- | --- |
| Backend tests | 436 passed on this Mac |
| Backend tests on GitHub | [Passed on Windows and Ubuntu](https://github.com/Astitva183/Major-Project/actions/runs/51828554744), with Ruff, the production build and `evaluation.verify` |
| Application on GitHub | [Passed on Windows and Ubuntu](https://github.com/Astitva183/Major-Project/actions/runs/51828554744): the model trained there with `--local`, the application started and ranked, and the browser suites passed in Chrome and, on Windows, Edge |
| Ruff, TypeScript, production build | Passed |
| Browser suites | Journeys, résumés, accounts and skills passed against a fresh server and database |
| Served scores | Recomputed in float64 without the model's own code for 21 profiles × 920 careers. Largest difference 1.5 × 10⁻⁶ |
| Rebuild from public data | Graph, mapping and model byte-identical |
| CC-SK4 baseline | 36 published score vectors matched exactly |
| Source catalogue and graph | 10,050 nodes and 251,592 relationships matched the manifest |
| Evidence index | 30,782 passages. A separate rebuild gave the same corpus digest |
| Offline workflow | Résumé, ranking, explanation, comparison and plan joined. Missing consent, a forged quote and a provider outage were refused and the ranking did not change |

Not checked: live Gemini calls, Safari, Firefox, screen readers, and use by students.

The recorded results of scripts retired with CC-SK4 remain in `docs/skill_model`. The scripts are at commit `51e7d87`. The [earlier consolidation record](https://github.com/navadeep-17/Major-Project/blob/07152780e841032726a7634de2ef6de03bc5a07e/docs/verification.md) describes the previous cleanup.

## Recovery

The original workstation keeps a private sibling directory named `Career-Compass-Archive-8514cfe`. Its history.bundle contains the archival and academic tags. Verify the bundle with `git bundle verify` inside a repository. For historical work, create a separate checkout with `git worktree add --detach ../Career-Compass-history archive/pre-consolidation-8514cfe`. Check each external .sha256 manifest from the backup root. Copy only authorized paths listed in the corresponding .paths file into that separate checkout at the same relative paths. Never merge historical index generations into the active project. The private review inventory records individual changes, local trees and test counts.
