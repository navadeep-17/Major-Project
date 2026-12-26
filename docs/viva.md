# Demonstration and viva

## Five minutes

Start with `python -m scripts.start`. Use a fictional student.

1. **Profile.** Add Programming, Python and SQL by typing, or upload a fictional résumé. Point out that the résumé only proposes and the student confirms.
2. **Direction.** Add "Design software applications." and show the matches.
3. **Why this career.** Open the first match. Each sentence quotes an O*NET row. This runs on the laptop.
4. **How the score is made.** Open the score breakdown and read out GCN, GMF and direct evidence. They add up to the score. The [worked example](methodology.md#worked-example) has the same numbers.
5. **Next steps.** Compare two careers, show that an unmentioned skill is "unknown", and build a plan.

`python -m evaluation.workflow` runs the same path without a browser. It also shows an invented skill and a provider outage being refused while the ranking stays the same.

## Show the code

| Asked about | Open |
|---|---|
| GCN, GMF and the joint score | `ml/model.py`, `Ranker.forward` |
| Word2Vec and TransE | `ml/embeddings.py` |
| Joint training | `ml/train.py`, `fit` |
| A real request | `backend/app/services/ranking/inference.py`, `recommend` |
| Everything else | [Where is each step?](architecture.md#where-is-each-step) |

`python -m evaluation.trace` recomputes the scores without the model's own code, in a few seconds.

## Questions to expect

**What does the model learn?** Which occupations O*NET lists as related to the one a synthetic profile came from. No student data was used.

**Why did you replace your own model?** Its target could be solved by counting overlaps, so it learned to count overlaps. We changed the target, retrained everything together and fixed the acceptance rules first.

**You evaluated three times. Is that fair?** The first two rounds failed rules we had fixed, so we kept the old model. The third used 322 occupations that had never been scored, one stated change and wider intervals. All three rounds are published.

**Does the GCN help?** The graph does: removing or scrambling it lowers the result. The separate GCN branch adds nothing measurable over GMF, because our GMF factors are generated from the same graph.

**Why is GMF not the paper's GMF?** The paper learns a vector per user and per item. We have no users to learn from, so the student vector comes from skills and the occupation vector from the graph.

**How accurate is it?** We cannot say how accurate it is for students. We can say how well it retrieves published related occupations.

**Can Gemini change the ranking?** No. It never sees a score or rank, and its text is shown apart from the ranking and the calculation.

**Can Gemini invent facts?** It can try. Every word of a sentence must come from the rows it cites or from a short list of ordinary words, so an invented tool, number, qualification or duty is refused. It is a word check, not proof. A sentence can still combine true words wrongly, so each one is printed with its source, and our own explanation stays below it.

**Why not let a second model judge the first?** That would be one more model to trust and one more request with student data. A word check gives the same answer every time and can be explained on paper.

**What happens with very few skills?** The list is weak and the interface says so.

**Does the GCN add anything beyond GMF?** Not measurably in the served model. In the rejected CC-SK11 it did on development careers (+.008, .004 to .012), but there GMF added nothing measurable to the GCN. We report both.

**Why was CC-SK11 rejected when its average was higher?** Its rules were fixed before scoring. It might rank skills-only profiles worse and favoured careers with long attribute lists. An average cannot excuse that.

**Is Neo4j part of the ranking?** The graph is, the database is not. Both come from the same catalogue, and a check rebuilds the model's inputs from all 93,805 links.
