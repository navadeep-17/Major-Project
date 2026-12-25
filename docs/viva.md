# Demonstration and viva

## Five minutes

Start with `python -m scripts.start`. Use a fictional student.

1. **Profile.** Add Programming, Python and SQL by typing, or upload a fictional résumé. Point out that the résumé only proposes and the student confirms.
2. **Direction.** Add "Design software applications." and show the matches.
3. **Why this career.** Open the first match. Each sentence quotes an O*NET row. This runs on the laptop.
4. **How the score is made.** Open the score breakdown and read out GCN, GMF and direct evidence. They add up to the score. The [worked example](primary_methodology.md#worked-example) has the same numbers.
5. **Next steps.** Compare two careers, show that an unmentioned skill is "unknown", and build a plan.

`python -m evaluation.primary_workflow` runs the same path without a browser. It also shows a forged quote and a provider outage being refused while the ranking stays the same.

## Questions to expect

**What does the model learn?** Which occupations O*NET lists as related to the one a synthetic profile came from. No student data was used.

**Why did you replace your own model?** Its target could be solved by counting overlaps, so it learned to count overlaps. We changed the target, retrained everything together and fixed the acceptance rules first.

**You evaluated three times. Is that fair?** The first two rounds failed rules we had fixed, so we kept the old model. The third used 322 occupations that had never been scored, one stated change and wider intervals. All three rounds are published.

**Does the GCN help?** The graph does: removing or scrambling it lowers the result. The separate GCN branch adds nothing measurable over GMF, because our GMF factors are generated from the same graph.

**Why is GMF not the paper's GMF?** The paper learns a vector per user and per item. We have no users to learn from, so the student vector comes from skills and the occupation vector from the graph.

**How accurate is it?** We cannot say how accurate it is for students. We can say how well it retrieves published related occupations.

**Can Gemini change the ranking or invent facts?** No. It sees public quotes and may choose which come first. Text, quote and citation are checked, and the student only ever sees sentences written by our code.

**What happens with very few skills?** The list is weak and the interface says so.
