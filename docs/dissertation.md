# Dissertation guide

## Research question

Can a jointly trained GCN and GMF ranker over an occupational knowledge graph suggest related careers to a student who has no interaction history, and does each part of the method contribute?

## Contribution

1. A student encoder over confirmed skills and context, in place of the user identities in the [base paper](primary_methodology.md#relation-to-the-base-paper).
2. Occupation factors generated from the graph, so an occupation without a training label can still be ranked.
3. Graded training on published occupational relatedness. This replaced a target that overlap counting alone could solve.
4. Explanations in which every sentence quotes a source row, kept separate from ranking.

## Main result

On 322 occupations never scored before, graded NDCG@8 rose from .130 for CC-SK4 to .196 (gain .066, 98.33% interval .057 to .075). All ten rules fixed in advance passed. [Full tables](skill_model/sk10/README.md).

Report these with it:

- Two earlier rounds improved relevance by similar amounts and were rejected by the same kind of rules.
- TransE, true graph structure, graded labels and the learned network each helped in all three rounds.
- **Adding the GCN branch to GMF showed no benefit** in the final round (+.001, interval −.001 to .003). Adding GMF to GCN helped by .005.
- A rarity-weighted overlap count, with nothing learned, beat CC-SK4 on this target. It reached .151 against .196 for CC-SK10.

## How to describe the evaluation

Say "retrieval of documented related occupations". Do not say accuracy, suitability or recommendation success. Queries are synthetic, drawn from O*NET. A student study would need consent, new labels, independent splits and the same baselines.

## Limits to state

- Labels and inputs come from the same publisher and partly overlap in origin.
- Earlier, rejected models trained on the final test occupations and shaped the general design.
- O*NET describes US work. Education and licensing differ in India.
- Profiles with only one or two general skills give weak lists. [Failure cases](skill_model/sk10/README.md#where-it-still-fails).
- The model does not separate what a student has from what they want. A [study that tried](skill_model/sk11/README.md) gained overall on development but failed two of its fixed rules, so it was not adopted.
- The questionnaire (SCIBS) work is separate. Its sealed partition was not opened.

## Suggested chapters

| Chapter | Source |
|---|---|
| Problem and related work | Base paper, project deck |
| Method | [Methodology](primary_methodology.md), sections 1 to 6 |
| Diagnosis of the earlier model | [The problem in CC-SK4](skill_model/sk10/README.md#the-problem-in-cc-sk4) |
| Experiments | [Protocol](skill_model/sk10/protocol.md), [second plan](skill_model/sk10/second/confirmation.md), [final plan](skill_model/sk10/final.md), [results](skill_model/sk10/README.md) |
| System | [After ranking](primary_methodology.md#after-ranking), [status](implementation_status.md) |
| Discussion | Limits above |
