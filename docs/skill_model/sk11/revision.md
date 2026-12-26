# Revision trials

Run on the 138 development careers after CC-SK11 was rejected, with 12 simulated profiles per career. All use one graph hop. Differences are from CC-SK10 in NDCG@8, with the lower interval bound in brackets. A pass needs the lower bound of every related task at −.01 or higher and every rise in the popularity link at +.05 or lower. **None of the eleven passed.**

"Labels" is the share of Related Occupations, Changers and Starters. "Own loss" trains each branch to rank alone. "Penalty" is `LEAN` and "fixed length" is `LEVEL`, both in `ml/sk11`. Popularity is rounded, so +.05 may be just over the limit.

| Labels | Own loss | Penalty | Fixed length | Seed | Mean | Five skills | Two skills | Prepared | Aspiring | Largest popularity rise |
|---|---|---|---|---|---|---|---|---|---|---|
| .5/.25/.25 | no | 0 | no | 42 | +.014 | −.007 (−.020) | −.008 (−.020) | +.018 (+.007) | +.029 (+.020) | +.11 |
| .75/0/.25 | no | 0 | no | 42 | +.014 | −.003 (−.017) | −.006 (−.019) | +.005 (−.005) | +.028 (+.018) | +.09 |
| .75/0/.25 | yes | 1 | no | 42 | +.015 | −.003 (−.017) | −.004 (−.018) | +.006 (−.006) | +.028 (+.018) | +.08 |
| .7/.1/.2 | no | 1 | no | 42 | +.017 | −.003 (−.018) | −.005 (−.015) | +.018 (+.006) | +.027 (+.017) | +.08 |
| .75/0/.25 | no | 1 | no | 42 | +.013 | −.007 (−.021) | −.007 (−.020) | +.004 (−.007) | +.033 (+.023) | +.08 |
| .7/.1/.2 | no | 5 | no | 42 | +.012 | −.009 (−.023) | −.008 (−.020) | +.014 (+.002) | +.026 (+.017) | +.06 |
| .7/.1/.2 | yes | 5 | yes | 42 | +.017 | +.001 (−.014) | −.008 (−.018) | +.017 (+.006) | +.031 (+.021) | +.06 |
| .7/.1/.2 | no | 1 | no | 43 | +.011 | −.010 (−.023) | −.013 (−.025) | +.011 (+.001) | +.028 (+.018) | +.09 |
| .7/.1/.2 | no | 5 | yes | 42 | +.013 | +.000 (−.013) | −.007 (−.018) | +.018 (+.006) | +.026 (+.018) | +.05 |
| .7/.1/.2 | no | 5 | yes | 43 | +.013 | −.002 (−.014) | −.007 (−.017) | +.015 (+.004) | +.030 (+.020) | +.07 |
| .7/.1/.2 | no | 1 | yes | 42 | +.016 | +.001 (−.012) | −.006 (−.016) | +.018 (+.007) | +.031 (+.022) | +.05 |
