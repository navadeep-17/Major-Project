# CC-SK10 · confirmation plan

Committed after the first evaluation and before any confirmation occupation was scored.

**First evaluation.** On 230 test occupations the [locked ranker](../first/lock.json) raised graded NDCG@8 by .0826 over CC-SK4 (95% interval .0711 to .0943) and passed eight of nine rules. It failed rule 5. With two skills and context, the correlation between graph degree and exposure rose from .000 to .055 against an allowed rise of .05. Under the [protocol](../protocol.md) that candidate was **not adopted**. The [full record](../first/results.json) stays published. The exact code is at commit 6d07e73.

**Diagnosis, development occupations only.** The effect repeated (.056 against .008). Direct evidence had no correction for occupations with long attribute lists, although the earlier CC-SK3 evidence head did. Three placements of one correction, √(median degree ÷ degree) capped at 1, were compared at seed 44. Applying it to every direct term gave −.013 and cost .0015 of development NDCG. It is the only change. No threshold, label, query, control, budget or selection rule moves.

**Fresh occupations.** The first test group is spent and joins training. Python seed 10011 shuffles the 552 occupations that were used for training in the first round. The first 230 become the confirmation group and leave training entirely. They have never been scored as held-out occupations. Development is unchanged at 138 and training stays at 552. All 24 models are fitted again from their seeds with this partition, so no confirmation label reaches any of them.

**What this can show.** The design was informed by the first round, so this is a replication on new occupations inside the same O*NET release, not evidence from students. The adoption rules and component rules of the protocol apply unchanged to this group alone. If any adoption rule fails, CC-SK4 stays. There is no third round.
