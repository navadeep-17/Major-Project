# Evaluation

CC-SK10 replaced CC-SK4 on 25 December 2026 after a third, separately planned evaluation passed every adoption rule. This page reports all three rounds, including the two that failed.

**What the numbers mean.** The target is O*NET's published list of related occupations. A query is built from one occupation, that occupation is removed, and the score is graded NDCG@8 over the rest. It measures how well the ranker finds documented career relatives. It does not measure student success, satisfaction or suitability.

## The problem in CC-SK4

The evidence head was trained to recover the occupation a query was drawn from, and every query term came from that occupation. The right answer therefore had an overlap share of 1.0 in all 3,025 training queries. Counting overlaps solves that task, so the head learned to trust overlap and little else. On development queries its evidence term spread the scores 6.5 to 8.9 times more than the learned network. A student with Python, SQL, Programming, Git and Mathematics did not see Software Developers in the top eight.

## What changed

| | CC-SK4 | CC-SK10 |
|---|---|---|
| Training target | The source occupation | Related occupations graded 3, 2, 1 and the source occupation at 12 |
| Training | Network first, evidence head later, context weight by grid | All parts together |
| Graph in the network | 68,308 links, 6 relations | 93,805 links, 8 relations, adding knowledge areas and detailed activities |
| GMF occupation factors | A learned row per occupation | Generated from the graph |
| Context | Fixed bonus of up to 8 points | Part of the student vector, plus two learned evidence weights |
| Evidence spread ÷ network spread | 6.5 to 8.9 | 0.6 to 0.8 |

## Three rounds

| Round | Unseen occupations | CC-SK4 | CC-SK10 | Gain | Rules failed | Decision |
|---|---|---|---|---|---|---|
| [First](../evaluation/records/first/results.json) | 230 | .1346 | .2173 | +.083 (95% .071 to .094) | Popularity | Not adopted |
| [Second](../evaluation/records/second/results.json) | 230 | .1499 | .2284 | +.078 (95% .068 to .089) | Popularity, own occupation | Not adopted |
| [Final](../evaluation/records/results.json) | 322 | .1301 | .1962 | +.066 (98.33% .057 to .075) | None of ten | **Adopted** |

The [first plan](../evaluation/records/protocol.md) and the [second plan](../evaluation/records/second/confirmation.md) each said that a failure keeps CC-SK4. The second also said there would be no third round. The project owner read both results and authorised [one final study](../evaluation/records/final.md) on the 322 occupations that had never been scored. To account for three attempts, its intervals are 98.33% wide. Each plan and each set of checkpoints was committed before scoring.

Changes between rounds, all chosen on development occupations: a size correction on direct evidence before the second, and the source label raised from 6 to 12 before the final. Final training used 460 labelled occupations against 552 earlier, because the reserved group left training.

## Final evaluation

NDCG@8 on 322 reserved occupations.

| Method | Five skills | Five + context | Two skills | Two + context | Mean |
|---|---|---|---|---|---|
| **CC-SK10** | **.151** | **.293** | **.081** | **.260** | **.196** |
| Rarity-weighted overlap | .084 | .242 | .043 | .234 | .151 |
| CC-SK4 | .098 | .184 | .051 | .188 | .130 |
| Direct overlap | .067 | .154 | .040 | .172 | .108 |
| MiniLM cosine | .049 | .112 | .038 | .133 | .083 |

Rarity-weighted overlap has no learned parts and beats CC-SK4 on this target when context is given.

| Guard | CC-SK4 → CC-SK10 | Limit |
|---|---|---|
| Own occupation in top 8, five skills | .577 → .546 | −.08 |
| Popularity correlation, worst task (two skills) | −.140 → −.137 | +.05 |
| Careers with a matched input, five skills | 1.000 → .988 | .95 |
| Different careers shown, five skills | 811 → 841 | 90% |
| Earlier CC-SK4 evaluation queries, NDCG@8 | .246 → .354 | gain above 0 |
| Four general skills only, NDCG@8 | .040 → .058 | gain above 0 |
| Hidden second activity, NDCG@8 (reported, not a rule) | .148 → .205 | none |
| Scoring time, 95th percentile | 1.5 ms | 100 ms |

Every career family improved. The smallest gain in a family with at least eight occupations was .024 (Installation, Maintenance and Repair).

## Which parts help

Mean of three seeds, joint model minus control, 98.33% interval.

| Control | First | Second | Final | Reading |
|---|---|---|---|---|
| Evidence only | +.060 | +.062 | +.044 (.035 to .053) | The network matters |
| Randomized graph | +.042 | +.044 | +.035 (.028 to .043) | True graph structure matters |
| No graph | +.028 | +.021 | +.025 (.018 to .032) | True graph structure matters |
| Word2Vec without TransE | +.036 | +.029 | +.020 (.015 to .026) | TransE matters |
| Source-only labels | +.034 | +.031 | +.019 (.014 to .024) | Graded labels matter |
| GCN only | +.008 | +.010 | +.005 (.003 to .007) | Adding GMF helps a little |
| GMF only | +.001 | +.007 | +.001 (−.001 to .003) | **No demonstrated benefit from adding GCN** |

GMF factors here are generated from the same graph neighbourhoods the GCN branch reads, and the two branch scores correlate at .73. Either one carries most of the graph signal. The joint design is kept because it is the project's stated method and it costs nothing, not because the ablation requires it.

## Where it still fails

A [fictional check](../evaluation/records/disciplines.json) across 28 student profiles asks how many of the top eight fall in career families the author expected. The mean rose from .71 to .83. These expectations are one person's judgement and were not a rule. Weak cases:

- **Arts with general skills.** Writing, Photoshop and "Create images or other visual displays" gave none of the expected careers, against .25 for CC-SK4.
- **Electronics and communication.** Telecommunications pulled the list toward network support, .375 against .875.
- **Agriculture with factory-style skills.** Half the list is machine operation.
- **One or two general skills.** The evidence is thin and the order is close to arbitrary. The interface says so.

**This is not a strict cold-start test.** The 322 test occupations had no training label, but their O*NET links were in the graph when Word2Vec and TransE were trained, and their scores were part of the mean and deviation in every training step. The result shows ranking without labels, not ranking of occupations the system has never met.

Other limits: O*NET describes US work. Related occupations partly derive from tasks and knowledge, so the target is not independent of the inputs. The reserved occupations were training data for the rejected rounds, so the final round is not fully independent of earlier design choices. No student has rated these lists. [152 tools](methodology.md#which-answers-change-the-ranking), among them Microsoft Outlook, SQL Server and MySQL, cannot affect a ranking. The model reads "I know this" and "I want this" as the same input. The [CC-SK11 study](history.md#cc-sk11) tried to separate them and was rejected.

## Follow-up questions

When a profile is thin, the server asks about the concepts that best split the leading careers. On development careers, simulated students who gave two skills went from .109 to .129 NDCG@8 after three questions (+.020, 98.75% interval .008 to .033). Asking about the most common skills instead lowered the result by .014. The simulated student answers perfectly, and an advantage over random questions was not shown (+.008, −.011 to .025). [Record](../evaluation/records/questions.json).

## Reproduce

These commands need the published model. They compare their output with [`evaluation/records`](../evaluation/records) and never change a record.

```sh
python -m evaluation.ranking      # both tables above, except CC-SK4, which is read from the record
python -m evaluation.trace        # 21 × 920 scores by separate arithmetic
python -m evaluation.parity       # 36 × 920 scores against their frozen digests
python -m evaluation.disciplines  # fictional students
python -m evaluation.questions    # follow-up questions
```

"Which parts help" also needs the 23 control models. `python -m ml.train` trains all 24 in about three minutes on a Mac with Apple Silicon. It runs only when `storage/model` is absent and stops if any digest differs, so move that folder aside first. The two rejected rounds and the CC-SK4 comparison can be repeated from [Git history](history.md).

The plans in `evaluation/records` are kept byte for byte. Links inside them point to where files were at the time. The second plan names commit `6d07e73`, which is `762ec1a` here, because commit messages were edited before publication. Contents, dates and order were not.
