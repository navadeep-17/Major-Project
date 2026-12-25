# Review findings and improvements, December 2026

An independent review of the project at [0715278](https://github.com/navadeep-17/Major-Project/tree/07152780e841032726a7634de2ef6de03bc5a07e), what was changed, and what was measured. Academic sign-off is open.

## Findings, most serious first

| # | Severity | Finding | Evidence | Files | Status |
|---|---|---|---|---|---|
| 1 | Critical | The ranker's training target could be solved by counting overlaps, so the network barely affected results | Correct answer had overlap 1.0 in 3,025 of 3,025 training queries. Evidence spread scores 6.5 to 8.9 times more than the network | `ml/sk3`, `ranking/skills.py` | Fixed |
| 2 | Critical | No measure of relevance beyond recovering the source occupation. Later alternatives were judged by overlap, the mechanism in question | SK9 rejected for losing overlap | `ml/sk4/report.py`, SK9 records | Fixed |
| 3 | High | A source clone could not rank. Weights existed on one machine | No restore path in Git | `docs/skill_model/restore.md` | Fixed |
| 4 | High | 14% of ranked matches had no citable passage, 46% for software | 243 of 1,752 | `retrieval.py`, `explanations.py` | Fixed |
| 5 | High | Explanations existed only through Gemini and said little | No text without a key and consent | `explanations.py` | Fixed |
| 6 | High | Only 31% of suggested goals had a learning resource, and all would expire on one day in March 2027 | 155 careers with none | `reviewed.json`, `resource_matcher.py` | Mostly fixed |
| 7 | High | Interface exposed internal terms and long forms and gave no reason to trust an order | Screens at 390 and 1440 px | `frontend/src` | Fixed |
| 8 | Medium | Tools were listed alphabetically, so Software Developers began with "3M Post-it App" | Skill comparison output | `gap_service.py` | Fixed |
| 9 | Medium | The page named a "most common" education level when O*NET had withheld a larger one | 55 of 757 careers. Psychiatric Technicians showed 19.77% while a withheld level was 40.12% | `present.py`, `explanations.py` | Fixed |
| 10 | Medium | Skill lookup could not complete a partly typed name and answered nonsense with products | "Pyth" found only PyTorch. "zzqx nonsense" found ZynAddSubFX | `concept_review.py` | Fixed |
| 11 | Medium | A valid PDF was occasionally rejected | 1 of 160 | `resume_parser.py` | Fixed |
| 12 | Medium | GMF factors were one learned row per occupation, so unlabelled occupations could not be ranked fairly | 920 × 32 table | `ml/skills/model.py` | Fixed |
| 13 | Low | A label index was built during setup and never read | No reader in the application | `embeddings.py` | Removed |
| 14 | Open | No student has judged any list | None exists | | Needs a study |

## 1. Ranker (findings 1, 2, 12)

- **Problem.** Evidence overlap decided nearly everything. Python, SQL, Programming, Git and Mathematics did not return Software Developers.
- **Root cause.** Training asked for the occupation a query came from, and every term came from that occupation.
- **Correction.** Graded labels from O*NET Related Occupations, one jointly trained model, generated GMF factors, knowledge and activity links in the graph, and a size correction.
- **Code.** `ml/sk10`, `backend/app/services/ranking`, `evaluation/primary_trace.py`.
- **Mathematics.** Listwise loss over graded relevance. Score = scaled standardised GCN + GMF logit + four corrected evidence terms. [Equations](primary_methodology.md).
- **Evidence.** NDCG@8 .130 → .196 on 322 reserved occupations, 98.33% interval of the gain .057 to .075, ten of ten rules passed. Two earlier rounds were rejected. [All rounds](skill_model/sk10/README.md).
- **Limits.** The target is occupational relatedness, not student benefit. The GCN branch adds nothing measurable over GMF. Arts, agriculture and very short profiles remain weak.

## 2. Reproducible model (finding 3)

- **Problem.** The application could not start its main feature from a clone.
- **Root cause.** Weights were distributed by hand and the catalogue identity includes its import date.
- **Correction.** `python -m scripts.restore_model` rebuilds from the public archive and checks each digest.
- **Code.** `scripts/restore_model.py`, `scripts/model_assets.py`.
- **Architecture.** Training is seeded and single threaded. No lock is ever rewritten.
- **Evidence.** A rebuild from nothing gave byte-identical graph, mapping and model files in 27 seconds.
- **Limits.** Checked on Apple Silicon only. Other processors may need the asset pack.

## 3. Evidence and explanations (findings 4, 5, 9)

- **Problem.** Matches lost their citations, and explanations needed a paid or keyed provider.
- **Root cause.** Exact facts were looked up by approximate search over passages that mix up to six facts.
- **Correction.** Ranked matches join their exact source row. Search compares single statements. Sentences are composed locally. Gemini may only choose the order. An education level is called the most common only when no withheld level could be larger.
- **Code.** `explanations.py`, `career_tasks.py`, `retrieval.py`, `gemini.py`.
- **Architecture.** Ranking, explanation and provider are separate. Every claim is rechecked against its source before it is returned.
- **Evidence.** Lost matches 243 of 1,752 → 0. On 150 held-out careers, recall@4 rose from .799 to .997 for software, .520 to 1.000 for knowledge and .767 to .963 for tasks. 4,823 claims audited against the O*NET archive without a failure.
- **Limits.** Clearer text has not been shown to help students decide.

## 4. Skill comparison and learning plans (findings 6, 8)

- **Problem.** Most goals led nowhere and tool lists began with noise.
- **Root cause.** 21 resources, one 90-day expiry for all, and alphabetical order.
- **Correction.** 62 checked resources, priorities with stated reasons, a practice step quoting the career's own task, and a recheck flag after 90 days with withdrawal after a year.
- **Code.** `gap_service.py`, `career_counts.py`, `learning_plan.py`, `resource_matcher.py`, `reviewed.json`.
- **Architecture.** Unknown skills stay unknown. Priorities describe the career, never the student.
- **Evidence.** Goals with a resource 31.2% → 75.8% over 1,016 careers. Careers with none 155 → 13.
- **Limits.** Nothing yet for AutoCAD, Adobe tools, SAP or equipment repair. O*NET does not link skills to tasks, so some practice steps use a leading task and say so. Plans saved before this change show as outdated.

## 5. Résumé reading (finding 11)

- **Problem.** A valid file was sometimes refused.
- **Root cause.** The monitor treated a worker that had just finished as a failure.
- **Correction.** Wait for the exit status before deciding.
- **Code.** `resume_parser.py`.
- **Architecture.** Memory and time limits are unchanged.
- **Evidence.** 1 of 160 rejected before, 0 of 160 after, with the race still occurring four times.
- **Limits.** Scanned pages are not read.

## 6. Interface (findings 7, 10)

- **Problem.** Students met internal terms, long forms and scores without meaning.
- **Root cause.** Screens followed the order in which the research was built.
- **Correction.** A new interface in which each confirmed skill is a line and each career a stop. Students add, confirm, compare and plan. The calculation has its own page for reviewers. Lookup completes partial names by how many careers list them, so no tool list is kept in the interface.
- **Code.** `frontend/src`, `backend/app/services/concept_review.py`.
- **Architecture.** Every screen reads the real API. Nothing is kept in browser storage. Students see no score or percentage.
- **Evidence.** Four browser suites pass on a production build. No sideways scrolling from 320 to 1280 pixels on the main screens. An automated check of 12 screens found no text below AA contrast and no unnamed control.
- **Limits.** Tested in Chromium only. No screen reader and no student has tried it. A three-career comparison scrolls inside its table on a phone.
