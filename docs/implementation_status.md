# Implementation status

Updated 25 December 2026. Academic sign-off is pending.

| Area | State |
|---|---|
| Ranking | **CC-SK10** is the only ranker served. No model selector and no fallback |
| Profile | Typed skills, pasted lists, or a PDF or DOCX read locally. The student confirms every item |
| Direction | Study areas, activities and interests are optional and never exclude a career |
| Explanation | Local and cited by default. Gemini is an opt-in for adults and only chooses which evidence leads |
| Evidence search | Optional. Needs the MiniLM and Chroma index |
| Skill comparison | Has, does not have, and unknown stay separate. Priorities state their reason |
| Learning plan | 62 reviewed resources plus practice steps from the career's own tasks |
| Accounts | Optional. Consent before storage, then save, progress, removal and deletion |
| Restore | `restore_model` rebuilds the ranker from public data on a Mac with Apple Silicon. Windows and Linux use `--pack` |
| Checks | GitHub runs the tests on Windows and Linux for every push |

Nothing is stored without an account and consent. Refreshing the page clears unsaved work.

A session ends after 30 minutes without typing or pointer use. Answers that came from the account are then hidden until the same student signs in again. If a session ends while the student is working, the answers stay on screen. Signing out, deleting the account or turning saving off clears every open tab.

## Not implemented

- No student study. Rankings are evaluated on occupational data only.
- 151 tools filed twice by O*NET, such as MySQL and SolidWorks, count in comparisons but not in ranking.
- No Indian qualification, licensing or labour-market data.
- No résumé reading from scanned images.
- No deployment. The application runs on one computer.
- Live Gemini calls were not made in this round. Its behaviour is checked with a simulated provider.

See the [method](primary_methodology.md), [results](skill_model/sk10/README.md), [review findings](improvements.md) and [verification](verification.md).
