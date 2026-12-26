# Career Compass methodology

This page gives the mathematics of CC-SK10, the only ranker the application serves. See also the [architecture](architecture.md) for the whole system, the [evaluation](evaluation.md) for results and the [history](history.md) for earlier models.

**Scope.** A student confirms skills, tools and, if they wish, study areas and activities they like. The system orders 920 occupations and shows eight. The score measures closeness to documented occupational attributes. It is not a percentage, a prediction of success or a check of eligibility.

Related Occupations is used only as a training label. It is never a graph link, a feature or something shown to the network about a student.

## 1. Knowledge graph

[Code](../ml/data.py). The catalogue import is pinned by archive hash. The panel keeps 920 occupations with at least 12 distinct attributes and a skill or software observation. Links marked suppressed or not relevant are dropped.

| Relation | Links | Kept when |
|---|---|---|
| Career interest | 1,950 | Interest rating ≥ 4 of 7 |
| Specific interest | 2,123 | Interest rating ≥ 4 of 7 |
| Essential skill | 5,909 | Importance ≥ 3 of 5 |
| Transferable skill | 6,974 | Importance ≥ 3 of 5 |
| Work activity | 22,564 | Importance ≥ 3 of 5 |
| Software | 28,788 | Listed |
| Knowledge area | 6,966 | Importance ≥ 3 of 5 |
| Detailed activity, through tasks | 18,531 | Linked |

The concepts are 8,601 tools, 2,085 detailed activities, 47 interests, 41 work activities, 35 skills and 33 knowledge areas.

Each link also has a strength. It is IM/5 for skills and work activities, (IM − 1)/4 for knowledge areas and 1 where O*NET gives no importance. The two importance formulas differ. They were fixed before training, so they stay as they are. Strength is used only by the direct evidence in section 5, never by the graph averages.

"Mathematics" is both a skill and a knowledge area. They are separate concepts, and a knowledge area can only be reached by its confirmed identifier.

## 2. Word2Vec, then TransE

[Code](../ml/embeddings.py). Skip-gram runs over concept labels, one document per occupation and one per concept. Vocabulary 11,268, context window 2, five negative samples, five epochs, width 32. It minimises softplus(−w·c) + Σ softplus(w·n). An occupation or concept starts as the normalised mean of its word vectors.

TransE then learns that *occupation + relation ≈ concept*. For each true link (j, r, i) it draws an occupation j′ without that concept and minimises

max(0, 1 + ‖eⱼ + r − eᵢ‖₁ − ‖eⱼ′ + r − eᵢ‖₁)

for 12 epochs. A concept linked to every occupation has no false example, so it is skipped. Loss fell from .422 to .091. TransE also learns one 32-number vector for each of the 8 relations.

**What happens to these vectors next.** The occupation and concept vectors are frozen and never change again. The averages of section 4 are computed from them once and are frozen too. The 8 relation vectors are only a starting point: joint training keeps changing them.

## 3. Student encoder

[Code](../ml/model.py), `Ranker.student`. A student is a set of confirmed concepts. No identity is learned, so a new student needs no history.

- Attention over skills and tools: aᵢ = softmax(a·eᵢ + ln idfᵢ). Rare concepts start with more weight and training can change that.
- p = tanh(Wₛ Σ aᵢeᵢ + W꜀ c̄ + b), where c̄ is the mean vector of confirmed study areas, activities and interests. Width 32. If nothing was confirmed, c̄ is zero.

idfᵢ = 1 + ln(921 / (occupations with i + 1)).

### Which answers change the ranking

| Answer | Ranking | Used elsewhere |
|---|---|---|
| Skill or tool marked "I have this" and matched to an O*NET name | Yes | Explanation, comparison, plan |
| Item added under "Study, interests and goals" | Yes | Explanation, in the student's own role |
| Typed interest or activity that is exactly an O*NET name | Yes | Explanation |
| Any other typed interest or activity | No, and the page says so | Saved profile |
| "Not yet" or "Not sure" | No. It also blocks the same skill if it was listed twice | Comparison, plan |
| Suggestion from a résumé | Only after the student confirms it | |
| Skill level | No | Saved profile |
| Education, subjects, goals, qualifications, projects, certificates, places | No | Saved profile |
| One of 152 tools the model lacks | No, and the page says so | Comparison, plan |

**Having and wanting count the same.** The picker offers eight roles, from "I already know about" to "I want to learn". All eight give identical scores for the same item. The role changes only the wording of explanations. A wanted study area is never listed as a skill the student has.

**The 152 tools.** O*NET files 151 of them, such as MySQL and Microsoft Outlook, under more than one category, and training kept only names with one meaning. The last is listed only for an occupation outside the 920. They are matched by exact name and never replaced by a similar tool.

## 4. Two branches that share the student vector

[Code](../ml/model.py), `Ranker.occupations` and `Ranker.forward`. For occupation j and relation r, tⱼᵣ holds two means side by side: its concepts of that relation, and the occupations that share those concepts. That is a two-hop neighbourhood of 2 × 32 = 64 numbers, so the whole table is 920 × 8 × 64.

**GCN branch.** Messages mⱼᵣ = tanh(Wₘtⱼᵣ + bₘ). The student decides which relations matter: αⱼᵣ = softmax over present relations of p·r. The occupation becomes oⱼ = Wᵣeⱼ + Σᵣ αⱼᵣ mⱼᵣ, and gⱼ = (p ⊙ oⱼ)·h_G.

**GMF branch.** The occupation factor is generated from the graph, qⱼ = √2 · normalise(W_q [tⱼ₁ … tⱼ₈]), and fⱼ = (p ⊙ qⱼ)·h_F.

No weight belongs to one occupation. This is why an occupation without a training label is scored like any other. The model has 21,925 trained weights.

## 5. Joint prediction

[Code](../ml/model.py), `Ranker.features` and `Ranker.forward`. The joint logit is ℓⱼ = gⱼ + fⱼ. It is standardised once across the 920 occupations and added to four direct-evidence terms:

**Sⱼ = s · (ℓⱼ − μ)/σ + dⱼ Σₖ wₖ xⱼₖ**, with s, wₖ > 0 learned.

| Evidence xⱼₖ | Meaning | Learned weight |
|---|---|---|
| Skills | idf-weighted share of the student's skills found, times n/(n + 2) | 4.86 |
| Importance | idf-weighted importance of matched general skills | 1.59 |
| Knowledge | idf-weighted strength of matched study areas | 1.77 |
| Direction | idf-weighted share of chosen activities and interests the occupation has | 2.54 |

n/(n + 2) stops one lucky match on a short profile from dominating. dⱼ = min(1, √(median links / links of j)) stops occupations with long lists from winning by chance. Ties resolve by occupation code.

Because μ and σ come from all 920 occupations, a score depends on the whole candidate set. Scores from different profiles cannot be compared.

## 6. Training

[Code](../ml/train.py). For a synthetic profile drawn from occupation y, the target puts mass on y (12) and its related occupations (3, 2 or 1 by published tier). The loss is −Σⱼ target̂ⱼ · log softmax(S)ⱼ over the 460 training occupations. The 138 development and 322 test occupations have no column in this loss, positive or negative.

Profiles have 1 to 15 terms, up to two study areas and two activities, sometimes one interest or work activity, and an unrelated common skill in 30% of cases. Each epoch draws three profiles per training occupation, in batches of 64. AdamW .003, weight decay .001, dropout .2 on the student vector and on the averages that make GMF factors, 40 epochs. Seed 44, epoch 34 had the best development score.

**Backpropagation.** One backward pass sends the error from the loss to the score, then to both branches, their shared student encoder and the evidence weights. It stops at the frozen vectors.

| Part | Shape | Numbers | Learns? |
|---|---|---|---|
| Word2Vec start | 11,762 × 32 | | Only in step 2 |
| Occupation and concept vectors | 11,762 × 32 | | Frozen after TransE |
| Neighbourhood averages | 920 × 8 × 64 | | Frozen |
| Relation vectors | 8 × 32 | 256 | Yes, starting from TransE |
| Student attention a | 32 | 32 | Yes |
| Student skills Wₛ and b | 32 × 32, 32 | 1,056 | Yes |
| Student context W꜀ | 32 × 32 | 1,024 | Yes |
| GCN root Wᵣ | 32 × 32 | 1,024 | Yes |
| GCN message Wₘ and bₘ | 32 × 64, 32 | 2,080 | Yes |
| GMF factors W_q | 32 × 512 | 16,384 | Yes |
| Readouts h_G and h_F | 32 each | 64 | Yes |
| Network scale s | 1 | 1 | Yes |
| Evidence weights w | 4 | 4 | Yes |
| **Total trained** | | **21,925** | |

s and w are stored as raw numbers and pass through softplus, which keeps them positive. During use everything is frozen.

## Worked example

Fictional student: Programming, SQL, Python and "Design software applications." The top career is Blockchain Engineers. [Full vectors](../evaluation/records/trace.json).

1. Attention: Programming .406, Python .324, SQL .270.
2. The student vector starts (−.280, −.255, −.393, .131).
3. Relation attention for this career: software .738, specific interest .069, detailed activity .054, the rest below .05.
4. Raw GCN 1.403 and raw GMF 1.063, so ℓ = 2.465. With μ = .356, σ = .801 and s = 1.287, the network adds **3.391** (GCN 1.723, GMF 1.668, each centred separately).
5. Size correction .938. All three skills match: 3/(3 + 2) × .938 = .563, times 4.859 gives **2.736**. Importance .274 × 1.592 gives **.436**. The chosen activity .938 × 2.540 gives **2.383**. No study area was given.
6. 3.391 + 2.736 + .436 + 2.383 = **8.946**.

`python -m evaluation.trace` repeats this from stored weights without calling the model, for 21 profiles and all 920 occupations. The largest difference was 1.5 × 10⁻⁶ and the check fails above 10⁻⁴. The same command rebuilds every stored neighbourhood from its 93,805 graph links. The application shows this breakdown under each career, with the links the GCN averaged and the attention each kind received.

## After ranking

~~~mermaid
flowchart TD
  K[Ranked career] --> L[Join each match to its exact O*NET row]
  L --> C[Compose sentences on this machine]
  V[Vector search over tasks] --> C
  C --> Q{Quote and source row<br/>recheck}
  Q -->|pass| E[Cited explanation]
  Q -->|fail| N[No explanation shown]
  E -.optional, adult consent.-> G[Gemini writes from numbered evidence]
  G --> W{Every sentence checked<br/>against its cited rows}
  W -->|pass| S[Shown with its sources,<br/>above the local explanation]
  W -->|fail| E2[Local explanation and ranking stay]
~~~

- **Explanation.** The [service](../backend/app/services/explanations.py) writes these sentences locally from cited source rows. Text by Gemini is optional, separate and described below.
- **Retrieval.** Ranked matches join their exact source row. [MiniLM and Chroma](../backend/app/services/retrieval.py) serve free-text search and find tasks close to a student's tools. They shortlist passages of one occupation, then compare single statements, with a cosine floor of .35. They never affect the score.
- **Follow-up questions.** With a thin profile, the [server asks](../backend/app/services/ranking/questions.py) about up to four concepts. It treats the softmax of the scores as belief over careers and picks the concepts whose yes or no answer is least predictable. Nothing is ticked in advance, and a blank answer is never a gap. [Measured](evaluation.md#follow-up-questions) with simulated students only.
- **Skill comparison.** [Unknown stays unknown](../backend/app/services/gap_service.py). A skill the student did not mention is an open question. Reading order comes from O*NET importance, how distinctive an item is, and job-posting flags.
- **Learning plan.** [Plans](../backend/app/services/learning_plan.py) use reviewed resources only and say when none exists. Each goal also gets a practice step that quotes one of the career's own tasks. A resource is flagged 90 days after review and withdrawn after a year.
- **Résumé.** [Parsing](../backend/app/services/resume_parser.py) runs in a local worker. It proposes, and the student confirms.

### Text written by Gemini

An adult can ask for a short summary with five topics: how confirmed skills line up with the career, how it relates to what the student chose, what the work involves, what to explore next, and which reviewed resources fit. [`synthesis.py`](../backend/app/services/synthesis.py) builds the request and [`sentence_check.py`](../backend/app/services/sentence_check.py) decides what is shown.

**Sent.** The career title and up to 27 numbered evidence rows taken from the local explanation: O*NET names and statements, O*NET definitions, and the titles, kinds and providers of resources that the learning plan would pick for the open items. A row about the student adds one label, such as "confirmed skill", "study area" or "not mentioned". Names are O*NET's own, never what was typed. The page lists these names before the student agrees.

**Not sent.** Résumé, notes, education text, account, proficiency, unmatched entries, O*NET ratings, scores, ranks and links.

**Checked.** Gemini returns sentences, each with a topic and the rows it used. A sentence is refused if it breaks one rule:

| Rule | A sentence must |
|---|---|
| Evidence | Cite one to five known rows, at least one of its own topic, and name something from each. A skill may be tied to a task only where the local matcher already tied them |
| Source | Take every word from its cited rows, the career title or a fixed list of about 260 ordinary words such as "involves" or "relates". Word endings may differ. Qualifications and resource titles appear in full |
| Order | Cite one task at most and keep that task's words in order |
| Claim | Never mention suitability, guarantees, pay, licences, likelihood, percentages, scores or missing skills, even if a source does. Only an exact copy of a whole row is exempt |
| Student | Say "not mentioned", "not yet" or "not sure" exactly as the student's answer was. After "you", use only words such as "confirmed", "chose" or "may" |
| Shape | Be one plain sentence of 5 to 40 words, at most 280 characters, without quotes, markup or links |

The source rule replaces separate lists of names, numbers and tools. An invented one is not in the sources, so it is refused.

**Dropped or refused.** One bad sentence removes its topic. The rest is shown only if no other topic failed, at least two remain, and one of them is about the student's own skills or choices. Otherwise nothing by Gemini is shown and the local explanation stays, as it does after a timeout or an unreadable answer.

**Limits.** This compares words, not meaning. A sentence can recombine true words into something false, and one of 102 written false sentences did: "use pruning hooks, shears and knives to repair fences", from a source that lists both but not together. Mild opinions made of ordinary words, such as "this work is worth considering", also pass. The page therefore prints the cited text under every sentence and says that it can still be wrong. The rule is also strict: honest sentences in Gemini's own words are usually refused. [Measurements](verification.md#check-on-text-written-by-gemini).

## Relation to the base paper

[Xu and Gao, 2026](https://link.springer.com/article/10.1007/s44163-026-00996-9), equations in §2.

| Paper | Here | Status |
|---|---|---|
| Career planning graph from documents | O*NET 31.0 with source rows | Adapted |
| Word2Vec, then TransE | Same order and principle | Implemented |
| Eq. 1, student–relation score | p·r | Implemented |
| Eqs. 2–3, neighbour attention | Attention over relations, after averaging neighbours in each | Adapted |
| Eq. 4, fixed-size neighbour sampling | All neighbours, deterministic | Not used |
| Eq. 5, user-specific neighbourhood | p ⊙ oⱼ | Adapted |
| Eq. 6, sum aggregation | Wᵣeⱼ + Σ αm | Adapted |
| Eqs. 7–8, other aggregators | | Not used |
| Eq. 9, GMF element-wise product | p ⊙ qⱼ, with qⱼ generated from the graph | Adapted |
| Eq. 10, combining branches | Sum with a learned weight for each coordinate | Adapted |
| Eq. 11, prediction | Standardised score plus evidence, no sigmoid | Adapted |
| Eq. 12, binary loss on interactions | Listwise loss on graded relatedness, since no student interactions exist | Adapted |
| Student identities | Encoder over confirmed skills | Extended |
| Cited explanation, comparison, plan | | Extended |

The paper reports accuracy and AUC on interaction data. This project has none, so its figures cannot be compared with the paper's.
