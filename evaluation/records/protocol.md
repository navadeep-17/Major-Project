# CC-SK10 · prospective protocol

Committed before any test occupation was scored. No student data, no SCIBS partition and no paid or remote inference.

## Why another study

Earlier heads were trained to recover the occupation a query was drawn from. Every query term came from that occupation's own visible links, so the correct answer had an overlap share of exactly 1.0 in 3,025 of 3,025 SK3 training queries, and was the only occupation at 1.0 in 66% of them. Overlap alone can solve that task. A saturated gate (mean .9996) and evidence with 4.6 times the spread of the neural term are what that objective asks for. SK5 to SK7 kept the objective. SK8 graded alternatives by shared visible or hidden activities. SK9 changed only the policy around a frozen network and was rejected by a limit on overlap loss, which measures the mechanism in question.

**Hypothesis.** With curated occupational relatedness as graded supervision, a jointly trained GCN and GMF ranker retrieves related careers better than CC-SK4, and the graph contributes measurably to that gain.

## Labels

O*NET 31.0 *Related Occupations*, tiers Primary-Short 3, Primary-Long 2, Supplemental 1, restricted to the 920 occupation panel (mean 19.9 per occupation). SK8 used these pairs to exclude contrastive negatives and SK9 used them for list diversity. No study has used them as the relevance target. They are never an edge, feature, prompt or student input. They are a published judgement that careers are alike. They are not student outcomes. O*NET derives them partly from tasks, knowledge and titles with analyst review, so they correlate with some inputs.

## Partitions

Sorted panel codes shuffled with Python seed 10010. 552 training, 138 development, 230 test occupations. The unit is the occupation. All occupations keep their public attributes in the graph. Labels are held out strictly. Development and test occupations have no column in the training loss, as positives or as negatives, and no query. No parameter belongs to a single occupation. Relatedness is partly symmetric, so removing those columns also prevents a training label from revealing its reverse.

## Queries

Skills and tools are drawn half and half, skills in proportion to importance, tools to the square root of how many occupations list them. Training uses 1 to 15 terms, up to two knowledge areas and two detailed activities, and an unrelated common skill in 30% of profiles. Test tasks are fixed: five or two terms, with and without one knowledge area and one activity, three draws per occupation, seed 778 (development 777).

## Models

One graph of 93,805 typed observations over eight relations. Skip-gram then TransE, 32 wide, existing recipe. One shared student encoder feeds a relation-attentive GCN branch and a GMF branch whose occupation factors are generated from the graph. Their joint logit is standardized once and added to four nonnegative direct-evidence terms. All parts train together with listwise cross entropy over graded labels. The query's own occupation has grade 6. AdamW .003, weight decay .001, dropout .2, batch 64, 40 epochs, seeds 42 to 44. The highest development mean selects epoch and seed.

Controls: GCN only, GMF only, evidence only, graph-free (random occupation vectors), randomized graph (permuted neighbourhoods), untranslated (Word2Vec without TransE), origin labels instead of graded labels. Existing methods: CC-SK4, CC-SK3, its GCN, GMF and joint logits with context, direct overlap, rarity-weighted overlap, mean MiniLM cosine.

**Already seen.** About 25 development fits explored labels, learning rate and own-occupation grade. Development figures are therefore optimistic. Test occupations were not scored.

## Measures

Primary: graded NDCG@8 with the query's occupation removed, averaged over the four tasks. Eight is the list length shown to students. Secondary: own-occupation hit@8, share of shown careers with at least one matched input, catalogue coverage, correlation of graph degree with exposure, share of shown careers in the query's own career family, retrieval of careers sharing a second hidden activity, latency. Repeat the primary measure on the regenerated SK4 evaluation queries that belong to test occupations. Paired bootstrap over occupations, 2,000 draws, seed 1010. Seeds are averaged for controls. The single selected checkpoint is compared with CC-SK4.

## Adoption

Replace CC-SK4 only if all hold on test occupations.

1. Primary gain at least .03, with a 95% lower bound above zero.
2. The gain is positive with a lower bound above zero in each of the four tasks.
3. Own-occupation hit@8 falls by at most .08 in any task.
4. At least 95% of shown careers have a matched input when five terms are given.
5. Coverage at least 90% of CC-SK4 and degree correlation no more than .05 higher.
6. No career family with at least eight test occupations loses more than .05.
7. The primary gain is positive on the SK4 evaluation queries, with a lower bound above zero.
8. Warm single-profile scoring under 100 ms at the 95th percentile.

Direct skill share is reported and is not a gate. Component claims are separate. State that the graph helps only if joint beats both graph-free and randomized with a lower bound above zero, that TransE helps only if joint beats untranslated, and that a branch adds value only if joint beats the other branch alone. Otherwise report no demonstrated benefit. If any adoption rule fails, keep CC-SK4. No further tuning after test access.
