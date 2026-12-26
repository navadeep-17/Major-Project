# CC-SK11 · prospective protocol

Committed before the final models were fitted and before any reserved occupation was scored with them. No student data, no SCIBS partition, no paid or remote inference.

## Why another study

An audit of CC-SK10 confirmed four method problems.

1. **Roles are lost.** The form asks what a student knows and what they want. The model receives concept numbers only, so "I know biology" and "I want to learn biology" are the same input.
2. **Both branches read one summary.** GCN and GMF use the same precomputed means, so attention can weigh eight relation types but never one neighbour. Their scores correlate at .73, and adding GCN to GMF changed NDCG@8 by .001 (−.001 to .003).
3. **Other candidates change a score.** The joint score is standardised over all 920 occupations. Standardising over a different set changed the top eight for 13% to 28% of development profiles.
4. **Word2Vec reads an accidental order.** Concept names are joined in table order, so a window of two mostly pairs a word with whatever happens to be listed next.

**Hypothesis.** Labels that separate preparation from interest, with an encoder that keeps the two apart and attention over individual neighbours, retrieve related careers better than CC-SK10, most of all when a student states what they want.

## Labels

| Table | Published meaning | Teaches | Earlier use here |
|---|---|---|---|
| Related Occupations, O\*NET 31.0 | Alike in tasks, knowledge and titles | Full profiles | CC-SK10 training and evaluation |
| Career Changers Matrix, O\*NET 24.3 | "Similar skills and experience", transfer "with minimal additional preparation" | What a student has | None |
| Career Starters Matrix, O\*NET 24.3 | "Similar general capabilities and interests", for "career explorers" | What a student wants | None |
| CIP 2020 to SOC 2018, NCES and BLS | Occupations a study programme leads to | **Nothing. Evaluation only** | None |

The two matrices use 2010 codes and are converted with O\*NET's own 2010 to 2019 table. 803 of 920 occupations keep labels. 18% of changer pairs are also starter pairs. 47% and 26% of them are in Related Occupations. Rank 1 to 10 becomes a grade from 3 down to .3.

In the programme table, two occupations are related by the programmes they share, each worth one over the number of occupations it leads to. Occupations with one shared SOC code are left out because they match by definition. 892 occupations have labels, and 13% of those pairs are in Related Occupations. NCES and BLS wrote it from descriptions. It is not a record of graduates.

None of these tables is ever an edge, a feature or a student input. None describes a student outcome.

## What is and is not independent

The occupation split is the one CC-SK10 used: 460 training, 138 development, 322 reserved. Reserved occupations have no column in any loss, as in CC-SK10.

- **Related Occupations on the reserved group: exploratory.** These labels were scored once for CC-SK10.
- **Changers and Starters on the reserved group: new labels, used occupations.** No earlier work read them.
- **Programme labels: the independent check.** Another publisher, never used to train, select or design anything. Only their coverage and overlap were counted before this plan.

All of these occupations have appeared in some earlier round, so no result here is a fully independent replication.

## Model

Same catalogue, 920 occupations, eight relations, 32 dimensions. 151 tools that O\*NET files twice join the graph as one concept each.

- Word2Vec reads each occupation's concepts in three random orders. TransE is unchanged. Concept vectors may then move slightly during joint training. Occupation vectors are computed as concept minus relation, so none belongs to an occupation.
- The student has two vectors: *have* (skills, tools, study areas) and *want* (activities, areas, skills to learn, interests).
- GCN: occupations update the concepts they share, then each student vector attends to each occupation's individual concepts, weighted by O\*NET importance.
- GMF: one global factor per occupation and role, the same for every student.
- Fusion: a learned scale per branch and five direct evidence terms, one more than before because a wanted area is not a studied area. No standardisation over candidates. The second hop still reads other occupations: on development, building the graph from 138 occupations instead of 920 moved scores by up to .17 after a three-epoch trial, so the served graph is fixed.
- Loss: listwise cross entropy on the joint score, plus half of the same loss for each branch alone. Queries use Related Occupations half the time and each matrix a quarter. AdamW .0015, 60 epochs, seeds 42 to 44, best development mean.

**Controls, three seeds each:** GCN only, GMF only, evidence only, graph free, randomized graph, no roles, related labels only, one hop, no TransE, CC-SK10 corpus order, and *strict*, where the 460 reserved and development occupations also leave Word2Vec, TransE, rarity and size statistics.

**Existing methods:** CC-SK10, direct overlap, rarity-weighted overlap, mean MiniLM cosine.

**Already seen.** About 40 development fits chose these settings, so development figures are optimistic. Rarity-weighted neighbours, larger dropout and weight decay and equal label shares gave no gain and were dropped. One and two hops scored the same. Two are kept because the base paper propagates over two and the control will be reported.

## Queries

The four CC-SK10 tasks (five or two terms, with and without a studied area and a wanted activity, Related Occupations), *prepared* (five terms and a studied area, Changers) and *aspiring* (one general skill and three aims, Starters). Three draws per occupation, seed 778. Only concepts that CC-SK10 also knows are drawn, so it is never penalised for a missing tool.

## Measures

**Primary:** graded NDCG@8 without the query's own occupation, averaged over the six tasks. **Independent check:** the same queries scored against programme labels. Also NDCG@5 and @10, precision and recall at 8, MRR, own occupation in the top 8, careers with a matched term, coverage, link-count correlation, own family share, branch correlation, latency. Paired bootstrap over occupations, 10,000 draws, seed 1111. This is the fourth evaluation of this family, so intervals are 98.75% wide.

## Adoption

CC-SK11 replaces CC-SK10 only if every rule holds on the reserved group. Development must pass first, without programme labels.

1. Primary gain at least .01 and lower bound above zero.
2. Programme labels: gain above zero and lower bound above −.005.
3. No Related Occupations task has a lower bound below −.01.
4. Own occupation in the top 8 falls by at most .08 in any task.
5. At least 95% of shown careers have a matched term on both five-term tasks.
6. Coverage at least 90% of CC-SK10. Link-count correlation at most .05 higher in any task.
7. No career family with at least eight occupations loses more than .05.
8. Under 100 ms per profile at the 95th percentile.

**Claims are separate from adoption.** Roles help only if joint beats *no roles* on prepared and aspiring together with a lower bound above zero. A branch adds value only if joint beats the other branch alone the same way. The graph helps only if joint beats both graph controls. Otherwise the report says no benefit was shown. If a rule fails, CC-SK10 stays and nothing is tuned further on this group.
