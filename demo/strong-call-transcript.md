# FirstCall demo call — strong persona (Maya Rao, fictional)

Driven end to end through the real `/ws` ConversationRelay flow (`demo/demo-call.py`), mock mode, no Twilio number. Timestamps are compressed — the real screen runs about 8 minutes; this transcript is the content of the call, not a wall-clock recording.

Call: `demo-strong-001` · Overall: **4.5/5 — Strong yes** · Red flags: 0 · Follow-ups: q1_build_0_to_1=harder, q2_retrieval=harder, q3_evals=harder, q4_production=harder

**FirstCall**: Hi, this is FirstCall, the AI interviewer for the Applied AI Engineer role. Thanks for taking this eight minute first screen.

**Candidate**: Yes, now is good, go ahead.

**FirstCall**: Walk me through an LLM product you built from zero to one. What was the hardest trade-off you made?

**Candidate**: I built a product search assistant from zero to one at ShopLane, owning retrieval, ranking, and offline evals. The hardest trade-off was latency versus recall: a larger cross-encoder re-ranker lifted recall at ten by eight points but pushed p95 latency from 180 to 420 milliseconds, over our 250 budget, so we shipped a distilled model and cached the top ten thousand queries.

**FirstCall**: _[harder follow-up]_ You named the trade-off — now push it: if traffic doubled tomorrow, what breaks first, and what would you sacrifice to keep p95 under budget?

**Candidate**: If traffic doubled, the ANN index would saturate first — p99 recall would drop before latency, because we would fan out to more shards. I would sacrifice the cross-encoder on the tail and keep it only for the top fifty, and pre-warm the cache for the top queries.

**FirstCall**: How would you design retrieval for a product catalog with ten million items, where shoppers describe what they want in plain language?

**Candidate**: Two stages. First, embeddings for recall over ten million items with an approximate nearest neighbour index, chunked by category so we can filter before ranking. Then a cross-encoder re-ranks the top two hundred. I measure with a labelled relevance set of two thousand queries plus live click-through on a holdout, and I track recall at ten and p95 latency separately.

**FirstCall**: _[harder follow-up]_ Your two-stage design is the textbook answer — where does it fail when queries are misspelled, in another language, or for brand-new items with no clicks yet?

**Candidate**: For misspellings and new languages I would add a character-level fallback and a multilingual embedding. For cold-start items with no clicks I would rank on catalog text and attributes first, then bootstrap from similar items.

**FirstCall**: How do you use evals to decide whether a new model version is actually better before you ship it?

**Candidate**: I keep a fixed golden set of five hundred prompts with expected outputs, run it on every model change, and require no regression on accuracy plus a human review of twenty random diffs. Then a five percent live holdout. I only ship when offline evals and the holdout agree; if they disagree I trust the holdout and dig into the failing slice.

**FirstCall**: _[harder follow-up]_ Your golden set and holdout disagree on a Friday afternoon — which do you trust, and what is the first slice you dig into?

**Candidate**: I would trust the holdout — live users are ground truth. The first slice I would dig into is the one that regressed most in the golden set, then I would check whether the prompt change hit long descriptions.

**FirstCall**: Tell me about a time a model got worse in production. How did you find the cause?

**Candidate**: Once our answer quality dropped after a prompt change. I compared the failing slice against the golden set, found the new prompt truncated long product descriptions, rolled back in twenty minutes, and added a monitor on truncation rate and a canary that blocks rollout if the golden set drops more than two points.

**FirstCall**: _[harder follow-up]_ You rolled back in twenty minutes — what would you have done if the rollback itself had failed?

**Candidate**: If the rollback itself had failed I would freeze the rollout, route traffic to the previous model version through the feature flag, and page the on-call — the flag is the real safety net, not the rollback.

**FirstCall**: Last one: why this Applied AI Engineer role, and what do you most want to own in the first three months?

**Candidate**: I want this role because it is shipping LLM products end to end, not just notebooks. In the first three months I want to own retrieval quality — the golden set, the latency budget, and one measurable win on recall.

**FirstCall**: Thank you, that covers everything. The hiring team will review your answers and be in touch about next steps within a few days.

## Summary

Overall: 4.5/5 — **Strong yes**

- Technical depth: 4.5/5
- Problem-solving / follow-up quality: 4.3/5
- Communication clarity: 4.2/5
- Motivation / role fit: 5.0/5

## Next steps for the human interviewer

- [Communication clarity] Explain your last project to a non-technical stakeholder in 60 seconds — context, decision, result.
- [Communication clarity] Your last answer was hard to follow — ask them to restate it as context, decision, result.
- [Problem-solving / follow-up quality] Here is a scenario: offline evals improve but live feedback worsens — walk me through your first three checks.