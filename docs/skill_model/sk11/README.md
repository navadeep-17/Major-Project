# CC-SK11 results: not adopted

CC-SK11 tried to keep what a student **has** apart from what they **want**. It ranked better overall on development careers but failed two of eight rules fixed beforehand. CC-SK10 stays in use. The 322 reserved careers and the independent study-programme labels were never scored, so a later study can still use them.

All figures below are from 138 development careers. About 50 trial fits were compared on them, so they are optimistic. They measure retrieval of related O\*NET careers, not student outcomes.

## Audit of CC-SK10

| Finding | Confirmed | Evidence |
|---|---|---|
| GCN and GMF read the same summary | Yes | Scores correlate at .73 on every task |
| Two-hop means are fixed before training | Yes | `means()` in `ml/sk10/model.py` |
| Roles are lost | Yes | Stating a study area as known or as wanted changes no result (0%) |
| Other candidates change a score | Yes | Standardising over another set changed the top eight for 13% to 28% of profiles |
| Word2Vec reads an accidental order | Yes, new | Concept names were joined in table order |
| Neo4j is not used for ranking | Yes, by design | The tensors come from the same catalogue. All 93,805 links rebuild the stored averages exactly, now checked by `evaluation.primary_trace` |

## What was tried

[Plan](protocol.md), [amendment](amendment.md), [locked weights](lock.json), [full results](readiness.json). Separate *have* and *want* vectors, attention over each career's individual concepts weighted by O\*NET importance, one GMF factor per role, no standardisation over candidates, and two official label tables no earlier round had used: Career Changers (similar skills and experience) and Career Starters (similar capabilities and interests).

| NDCG@8 | CC-SK10 | CC-SK11 | Difference (98.75%) |
|---|---|---|---|
| Five skills | .183 | .175 | −.007 (−.028 to .014) |
| Five + study area and activity | .322 | .345 | +.023 (.006 to .041) |
| Two skills | .112 | .107 | −.005 (−.022 to .012) |
| Two + study area and activity | .272 | .294 | +.022 (.008 to .035) |
| Prepared (Changers) | .111 | .133 | +.022 (.006 to .038) |
| Aspiring (Starters) | .086 | .115 | +.030 (.014 to .046) |
| **Mean** | .186 | .199 | **+.013 (.004 to .022)** |

**Failed rules.** The two skills-only tasks could be worse by more than .01. The link between long attribute lists and exposure rose by more than .05 on three tasks (two + context: −.013 to .107).

## What each part does

Joint model minus control, mean of three seeds.

| Control | Difference (98.75%) | Reading |
|---|---|---|
| GCN only | +.002 (−.001 to .005) | No benefit from adding GMF was shown |
| GMF only | +.008 (.004 to .012) | GCN adds to GMF here. In CC-SK10 it did not |
| No roles | +.004 (.001 to .007) | Small overall. On the two role tasks: .000 (−.005 to .005) |
| Related labels only | +.002 (−.004 to .008) | On the two role tasks: +.019 (.013 to .026) |
| One hop | −.002 (−.004 to .000) | A second hop did not help |
| No TransE | +.009 (.004 to .014) | TransE helps |
| Old Word2Vec order | +.005 (.001 to .009) | Random order helps a little |
| No graph / randomized graph | +.046 / +.036 | The true graph matters |
| Careers unseen in every step | +.014 (.009 to .020) | A career left out of the embeddings ranks worse |

- **Roles.** The new *labels* improved the role tasks. The separate *encoder* did not, so the plan's claim that roles help is not supported.
- **Branches became more alike.** Their correlation rose to .90 to .94. Training each branch to rank alone made both learn the same thing.
- **A revision did not pass either.** One hop, fewer Changers labels, a popularity penalty and a fixed student vector length brought popularity close to its limit, but two-skill profiles stayed .006 to .013 behind in the last round. None of the [eleven trials](revision.md) passed. More rounds on the same careers would only have fitted them better, so work stopped.

## What the study leaves in use

[Follow-up questions](../sk10/questions.json). For a thin profile the server asks about the concepts that best split the careers CC-SK10 puts in front. With two skills and three questions, simulated students went from .109 to .129 (+.020, .008 to .033). Asking about the most common skills instead lowered the result by .014. The simulated student answers perfectly. An advantage over random questions was not shown (+.008, −.011 to .025), though a random question found something to confirm for only one student in eleven.

## Reproduce

Place the Career Changers and Career Starters tables of O\*NET 24.3, O\*NET's 2010 to 2019 crosswalk and the NCES programme table in `private/cc-sk11/labels`. Their digests are in the lock. Then run `python -m ml.sk11.train` (about 18 minutes) and `python -m evaluation.questions`.
