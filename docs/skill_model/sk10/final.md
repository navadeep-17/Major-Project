# CC-SK10 · final study plan

Committed before any model in this study was fitted. The project owner authorised this study after seeing both earlier results, which overrides the "no third round" statement in the [second plan](second/confirmation.md).

**Record so far.** Two locked rankers beat CC-SK4 on unseen occupations by .083 and .078 graded NDCG@8. Neither was adopted. The [first](first/results.json) failed the popularity rule. The [second](second/results.json) failed the popularity rule (.077 against .025, limit +.05) and the own-occupation rule (.483 against .587 with five skills, limit −.08). A fictional check also showed weak results for profiles that contain only general skills.

**Diagnosis on development occupations only.** Eleven fits, none scored on the reserved group. The occupation that supplied a query had label 6 against 3, 2 and 1 for related occupations, so an exact match was traded away for a neighbour. Labels 12 and 20 were tried. Relative skill importance, importance-weighted graph means and three strengths of the size correction were also tried and gave no measurable gain, so none is used.

**One change.** The own-occupation training label rises from 6 to 12. Architecture, graph, features, controls, seeds, budget and selection rule stay as they were.

**Reserved occupations.** The 322 occupations never scored as held out become the test group. Training uses the 460 occupations opened by the first two evaluations. Development stays at 138. All 24 models are fitted again, so no reserved label reaches a model in this study. Earlier checkpoints did train on those labels and helped choose the general design, so this is not a fully independent replication.

**Rules.** The nine adoption rules in the [protocol](protocol.md) apply with the same margins. Rule 10 is new: with four general skills and no context, the gain over CC-SK4 must have a lower bound above zero. Every interval widens from 95% to 98.33%, which splits the 5% error rate across the three evaluations.

**Order.** Lock and commit the checkpoints. Apply all ten rules to development. If any fails, the reserved group stays unopened and CC-SK4 stays. Otherwise score the reserved group once. If any rule fails there, CC-SK4 stays for good. This is evidence about O*NET relatedness, not about student outcomes.
