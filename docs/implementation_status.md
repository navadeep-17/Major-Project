# Implementation status

Updated 27 December 2026. Academic sign-off is pending.

| Area | State |
|---|---|
| Ranking | **CC-SK10** is the only ranker served. No model selector, no fallback and no earlier model in the code |
| Profile | Typed skills, pasted lists, or a PDF or DOCX read locally. The student confirms every item |
| Direction | Study areas, activities and interests are optional and never exclude a career |
| Explanation | Local and cited by default. Adults may also ask Gemini for a short summary. Each sentence is [checked against its sources](methodology.md#text-written-by-gemini) and shown with them, above the local explanation |
| Browsing | All 1,016 occupations by title, code or official career family |
| Evidence search | Optional. Needs the MiniLM and Chroma index |
| Skill comparison | Has, does not have, and unknown stay separate. Priorities state their reason |
| Learning plan | 62 reviewed resources plus practice steps from the career's own tasks |
| Accounts | Optional. Consent before storage, then save, progress, removal and deletion |
| Restore | `restore_model` rebuilds the ranker from public data on a Mac with Apple Silicon. Elsewhere, `--pack` installs a copy and `--local` trains one |
| Follow-up questions | A thin profile is offered up to four questions that best separate its leading careers. Students can confirm answers up to 50 skills and 16 context entries. When one group fills up, the other stays available. [Measured](evaluation.md#follow-up-questions) on simulated students only |
| Checks | GitHub runs the tests on Windows and Linux for every push |

Nothing is stored without an account and consent. Refreshing the page clears unsaved work.

A session ends after 30 minutes without typing or pointer use. Answers that came from the account are then hidden until the same student signs in again. If a session ends while the student is working, the answers stay on screen. Signing out, deleting the account or turning saving off clears every open tab.

## Local diagnostics

Use `GET /health` for liveness and `GET /ready` for catalogue, ranking model,
required context graph, encoder and evidence index checks. Résumé suggestions show unknown ranking
eligibility when the model cannot be checked. See the [setup guide](../README.md#check-the-installation).

## Not implemented

- The ranker reads "I know this" and "I want this" alike. [CC-SK11](history.md#cc-sk11) tried to separate them and was not adopted.
- No student study. Rankings are evaluated on occupational data only.
- 152 tools, such as MySQL and Microsoft Outlook, count in comparisons but [not in ranking](methodology.md#which-answers-change-the-ranking).
- No Indian qualification, licensing or labour-market data.
- No résumé reading from scanned images.
- No deployment. The application runs on one computer.
- Live Gemini calls were not made in this round. Its behaviour is checked with a simulated provider, so how often a real answer passes the check is unknown.
- The check on Gemini text compares words. It does not prove that a sentence follows from its source.

See the [architecture](architecture.md), [method](methodology.md), [results](evaluation.md), [history](history.md) and [verification](verification.md).
