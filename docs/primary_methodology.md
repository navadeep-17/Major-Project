# Career Compass methodology

This page describes the ranker the application serves, CC-SK10. Its evaluation is in the [results page](skill_model/sk10/README.md). The CC-SK4 method it replaced is preserved in the [earlier version of this page](https://github.com/navadeep-17/Major-Project/blob/07152780e841032726a7634de2ef6de03bc5a07e/docs/primary_methodology.md).

**Scope.** A student confirms skills, tools and, if they wish, study areas and activities they like. The system orders 920 occupations and shows eight. The score measures closeness to documented occupational attributes. It is not a percentage, a prediction of success or a check of eligibility.

## The whole system

~~~mermaid
flowchart LR
  subgraph Build once
    A[O*NET 31.0] --> B[Knowledge graph<br/>920 occupations, 10,842 concepts<br/>93,805 links, 8 relations]
    B --> C[Word2Vec<br/>starting vectors]
    C --> D[TransE<br/>relation-aware vectors]
    D --> E[Joint training<br/>GCN + GMF + evidence]
    R[Related Occupations<br/>graded labels] --> E
    A --> F[30,782 cited passages<br/>MiniLM + Chroma]
  end
  subgraph Each request
    S[Student confirms skills<br/>and context] --> P[Student encoder]
    P --> G[GCN branch]
    P --> M[GMF branch]
    G --> J[Joint logit]
    M --> J
    S --> V[Direct evidence]
    J --> O[Score and rank 920]
    V --> O
    O --> X[Cited explanation]
    O --> Y[Skill comparison]
    Y --> Z[Learning plan]
  end
  E -.frozen weights.-> P
  F -.source rows.-> X
~~~

Related Occupations is used only as a training label. It is never a graph link, a feature or something shown to the network about a student.

## 1. Knowledge graph

[Code](../ml/sk10/data.py). The catalogue import is pinned by archive hash. The panel keeps 920 occupations with at least 12 distinct attributes and a skill or software observation. Links marked suppressed or not relevant are dropped.

| Relation | Links | Kept when |
|---|---|---|
| Career interest | 1,950 | Interest rating ≥ 4 of 7 |
| Specific interest | 2,123 | Interest rating ≥ 4 of 7 |
| Essential skill | 5,909 | Importance ≥ 3 of 5 |
| Transferable skill | 6,974 | Importance ≥ 3 of 5 |
| Work activity | 22,564 | Importance ≥ 3 of 5 |
| Software | 28,788 | Listed |
| Knowledge area | 6,966 | Importance ≥ 3 of 5, strength (IM − 1)/4 |
| Detailed activity, through tasks | 18,531 | Linked |

"Mathematics" is both a skill and a knowledge area. They are separate concepts, and a knowledge area can only be reached by its confirmed identifier.

## 2. Word2Vec, then TransE

[Code](../ml/sk10/train.py). Skip-gram runs over concept labels, one document per occupation and one per concept. Vocabulary 11,268, context window 2, five negative samples, five epochs, width 32. It minimises softplus(−w·c) + Σ softplus(w·n). An occupation or concept starts as the normalised mean of its word vectors.

TransE then learns that *occupation + relation ≈ concept*. For each true link (j, r, i) it draws an occupation j′ without that concept and minimises

max(0, 1 + ‖eⱼ + r − eᵢ‖₁ − ‖eⱼ′ + r − eᵢ‖₁)

for 12 epochs. A concept linked to every occupation has no false example, so it is skipped. Loss fell from .422 to .091. These vectors are then frozen.

## 3. Student encoder

A student is a set of confirmed concepts. No identity is learned, so a new student needs no history.

- Attention over skills and tools: aᵢ = softmax(a·eᵢ + ln idfᵢ). Rare concepts start with more weight and training can change that.
- p = tanh(Wₛ Σ aᵢeᵢ + W꜀ c̄ + b), where c̄ is the mean vector of confirmed study areas, activities and interests. Width 32.

idfᵢ = 1 + ln(921 / (occupations with i + 1)).

## 4. Two branches that share the student vector

For occupation j and relation r, tⱼᵣ holds two means side by side: its concepts of that relation, and the occupations that share those concepts. That is a two-hop neighbourhood.

**GCN branch.** Messages mⱼᵣ = tanh(Wₘtⱼᵣ + bₘ). The student decides which relations matter: αⱼᵣ = softmax over present relations of p·r. The occupation becomes oⱼ = Wᵣeⱼ + Σᵣ αⱼᵣ mⱼᵣ, and gⱼ = (p ⊙ oⱼ)·h_G.

**GMF branch.** The occupation factor is generated from the graph, qⱼ = √2 · normalise(W_q [tⱼ₁ … tⱼ₈]), and fⱼ = (p ⊙ qⱼ)·h_F.

No weight belongs to one occupation. This is why an occupation without a training label is scored like any other. The model has 21,925 trained weights.

## 5. Joint prediction

The joint logit is ℓⱼ = gⱼ + fⱼ. It is standardised once across the 920 occupations and added to four direct-evidence terms:

**Sⱼ = s · (ℓⱼ − μ)/σ + dⱼ Σₖ wₖ xⱼₖ**, with s, wₖ > 0 learned.

| Evidence xⱼₖ | Meaning | Learned weight |
|---|---|---|
| Skills | idf-weighted share of the student's skills found, times n/(n + 2) | 4.86 |
| Importance | Rated importance of matched general skills | 1.59 |
| Knowledge | Strength of matched study areas | 1.77 |
| Direction | Share of chosen activities the occupation performs | 2.54 |

n/(n + 2) stops one lucky match on a short profile from dominating. dⱼ = min(1, √(median links / links of j)) stops occupations with long lists from winning by chance. Ties resolve by occupation code.

## 6. Training

[Code](../ml/sk10/train.py). For a synthetic profile drawn from occupation y, the target puts mass on y (12) and its related occupations (3, 2 or 1 by published tier). The loss is −Σⱼ target̂ⱼ · log softmax(S)ⱼ over the 460 training occupations. The 138 development and 322 test occupations have no column in this loss, positive or negative.

Profiles have 1 to 15 terms, up to two study areas and two activities, and an unrelated common skill in 30% of cases. AdamW .003, weight decay .001, dropout .2, 40 epochs. All network and evidence weights learn together. Seed 44, epoch 34 had the best development score.

## Worked example

Fictional student: Programming, SQL, Python and "Design software applications." The top career is Blockchain Engineers. [Full vectors](skill_model/sk10/trace.json).

1. Attention: Programming .406, Python .324, SQL .270.
2. The student vector starts (−.280, −.255, −.393, .131).
3. Relation attention for this career: software .738, specific interest .069, detailed activity .054, the rest below .05.
4. Raw GCN 1.403 and raw GMF 1.063, so ℓ = 2.465. With μ = .356, σ = .801 and s = 1.287, the network adds **3.391** (GCN 1.723, GMF 1.668, each centred separately).
5. Size correction .938. All three skills match: 3/(3 + 2) × .938 = .563, times 4.859 gives **2.736**. Importance .274 × 1.592 gives **.436**. The chosen activity .938 × 2.540 gives **2.383**. No study area was given.
6. 3.391 + 2.736 + .436 + 2.383 = **8.946**.

`python -m evaluation.primary_trace` repeats this from stored weights without calling the model, for 21 profiles and all 920 occupations. The largest difference was 1.5 × 10⁻⁶. The application shows the same breakdown under each career.

## After ranking

~~~mermaid
flowchart TD
  K[Ranked career] --> L[Join each match to its exact O*NET row]
  L --> C[Compose sentences on this machine]
  V[Vector search over tasks] --> C
  C --> Q{Quote and source row<br/>recheck}
  Q -->|pass| E[Cited explanation]
  Q -->|fail| N[No explanation shown]
  C -.optional, adult consent.-> G[Gemini orders public quotes]
  G -->|identifier, quote and citation must match| C
  G -->|failure| E2[Local explanation and ranking stay]
~~~

- **Explanation.** The [service](../backend/app/services/explanations.py) writes every sentence locally from a cited source row. Gemini is optional. It receives the career title and public quotes, never the profile, résumé or scores, and may only choose which evidence comes first.
- **Retrieval.** Ranked matches join their exact source row. [MiniLM and Chroma](../backend/app/services/retrieval.py) serve free-text search and find tasks close to a student's tools. They shortlist passages of one occupation, then compare single statements, with a cosine floor of .35. They never affect the score.
- **Skill comparison.** [Unknown stays unknown](../backend/app/services/gap_service.py). A skill the student did not mention is an open question. Reading order comes from O*NET importance, how distinctive an item is, and job-posting flags.
- **Learning plan.** [Plans](../backend/app/services/learning_plan.py) use reviewed resources only and say when none exists. Each goal also gets a practice step that quotes one of the career's own tasks. A resource is flagged 90 days after review and withdrawn after a year.
- **Résumé.** [Parsing](../backend/app/services/resume_parser.py) runs in a local worker. It proposes, and the student confirms.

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

## Earlier experiments

| Study | Outcome |
|---|---|
| CC-SK1 to SK4 | Joint network, then an evidence head, then context. Served until December 2026. |
| CC-SK5 | Neural context lowered source retrieval. Not adopted. |
| CC-SK6, SK7 | Generated factors work for unlabelled occupations. The idea returned in SK10. |
| CC-SK8 | Graded shared activities did not beat the matched SK7 control. |
| CC-SK9 | Better activity retrieval, but missed its overlap and variety limits. |
| CC-SK10 | Two rounds not adopted, the final round adopted. |

Reports for SK5 to SK9 are in the [archived tree](https://github.com/navadeep-17/Major-Project/tree/8514cfe487a5445526dd615a8b9f3d47231ab086/docs/skill_model). The SCIBS questionnaire studies are separate and their sealed partition was not opened.
