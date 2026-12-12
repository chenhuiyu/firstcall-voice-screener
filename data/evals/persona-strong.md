# FirstCall screen — Maya Rao (fictional) (persona-strong)

Role: Applied AI Engineer — Meridian Labs (fictional — replace with the real hiring company)
Call: eval-persona-strong · Duration: 420.0s
Overall: 4.8/5 — **Strong yes**

## Scores
- Technical depth: 5.0/5 (3 answers)
- Problem-solving / follow-up quality: 4.7/5 (3 answers)
- Communication clarity: 4.5/5 (2 answers)
- Motivation / role fit: 5.0/5 (1 answers)

## Strengths
- Technical depth
- Problem-solving / follow-up quality
- Communication clarity
- Motivation / role fit

## Risks
- No dimension scored below 3; no major risk flagged in this screen.

## Answers
- [q1_build_0_to_1] I built a product search assistant from zero to one at ShopLane, owning retrieval, ranking, and offline evals. The hardest trade-off was latency versus recall: a larger cross-encoder re-ranker lifted recall at ten by eight points but pushed p95 latency from 180 to 420 milliseconds, over our 250 budget, so we shipped a distilled model and cached the top ten thousand queries.
- [q2_retrieval] Two stages. First, embeddings for recall over ten million items with an approximate nearest neighbour index, chunked by category so we can filter before ranking. Then a cross-encoder re-ranks the top two hundred. I measure with a labelled relevance set of two thousand queries plus live click-through on a holdout, and I track recall at ten and p95 latency separately.
- [q3_evals] I keep a fixed golden set of five hundred prompts with expected outputs, run it on every model change, and require no regression on accuracy plus a human review of twenty random diffs. Then a five percent live holdout. I only ship when offline evals and the holdout agree; if they disagree I trust the holdout and dig into the failing slice.
- [q4_production] Once our answer quality dropped after a prompt change. I compared the failing slice against the golden set, found the new prompt truncated long product descriptions, rolled back in twenty minutes, and added a monitor on truncation rate and a canary that blocks rollout if the golden set drops more than two points.
- [q5_motivation] I want this role because it is shipping LLM products end to end, not just notebooks. In the first three months I want to own retrieval quality — the golden set, the latency budget, and one measurable win on recall.

## Red flags
- None flagged.

## Next steps for the human interviewer
- [Communication clarity] Explain your last project to a non-technical stakeholder in 60 seconds — context, decision, result.
- [Communication clarity] Your last answer was hard to follow — ask them to restate it as context, decision, result.
- [Problem-solving / follow-up quality] Here is a scenario: offline evals improve but live feedback worsens — walk me through your first three checks.

## Suggested next steps
- Explain your last project to a non-technical stakeholder in 60 seconds — context, decision, result.
- Your last answer was hard to follow — ask them to restate it as context, decision, result.
- Here is a scenario: offline evals improve but live feedback worsens — walk me through your first three checks.