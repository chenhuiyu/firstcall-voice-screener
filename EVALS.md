# FirstCall evals — does the rubric actually separate candidates?

Reproducible, offline, no LLM calls: `python -m app.evals` screens the
three fictional personas in `data/personas.json` through the same
deterministic flow a real call uses, and writes scored summaries to
`data/evals/<persona>.json` + `.md`. Last run: **2026-12-05, 3/3
calibration OK** (v2 run, with red-flag detection + tailored next steps).

| Persona | Who (fictional) | Overall | Recommendation | Technical | Problem-solving | Communication | Motivation |
|---|---|---|---|---|---|---|---|
| Maya Rao | Strong — ships, measures, owns trade-offs | 4.8/5 | **Strong yes** | 5.0 | 4.7 | 4.5 | 5.0 |
| Jordan Lee | Average — correct but generic, few numbers | 3.0/5 | **Yes** | 3.0 | 3.0 | 3.0 | 3.0 |
| Sam Patel | Weak — vague, dodges, no specifics | 1.4/5 | **No** | 1.3 | 1.7 | 1.5 | 1.0 |

## Calibration note — what separates Strong yes from No

It is not vocabulary. The strong persona names a **number and a
trade-off in every answer** (recall@10 +8pts, p95 latency 180→420ms,
a 250ms budget, a 2-point golden-set gate) and says what she would
change next time. The weak persona has no numbers, no mechanism, and
no second example when pushed — "I would use AI to search", "test it
and see if it feels better". The average persona is correct on every
question but generic: right approach, no measurement, no failure mode.
That is exactly the 5 / 3 / 1 split the rubric is written to produce —
and the evals prove the code produces it, instead of every candidate
collapsing to a mushy 3.0.

## v2 — red flags & next steps (same eval run)

The flag detector (`app/insights.py`) fires on the same transcripts,
with no extra scoring:

| Persona | Red flags | What fired |
|---|---|---|
| Maya Rao (strong) | 0 | Nothing — every numbers-expected answer names a metric |
| Jordan Lee (average) | 2 | `no_numbers` on Q1 and Q3 — correct answers, no measurement |
| Sam Patel (weak) | 8 | `vague` ×3, `no_numbers` ×2, `dodge` + `no_example` on Q4, `too_short` on Q5 |

The next-step generator aims the human interviewer's three questions
at the weakest dimension: strong → Communication (4.5, its lowest) +
Problem-solving; average → Motivation (tied 3.0 everywhere, fewest
answers) + Communication; weak → Motivation (1.0) + Technical depth.
The dashboard's comparison table shows the same 4.8 / 3.0 / 1.4 split
side by side.

## Bugs the evals caught

1. **Closing question scored as "closing", not `q5_motivation`.**
   `InterviewState.record_answer()` used the literal id `"closing"` for
   the motivation answer, so `build_summary()` never mapped it to the
   `motivation_fit` dimension and motivation always defaulted to 3.0 —
   the strong persona scored 5.0 on motivation and still showed 3.0.
   Fixed in `app/interview.py`; regression test in
   `tests/test_evals.py::test_closing_answer_maps_to_motivation`.
2. **Live-mode client lifecycle.** The Gemini `Client` was a local
   variable in `InterviewerAgent.__init__`; once it was garbage
   collected, every live turn failed with "client has been closed" and
   silently fell back to the mock flow. Fixed by keeping
   `self._client`; regression tests in `tests/test_agent_live.py`.
   The model also returns native `function_call` parts (not fenced
   JSON), so `generate()` now reads text parts directly and applies a
   `record_answer` call's `score_draft` to the just-recorded answer
   instead of double-recording it.

## Limits (honest)

- The personas are hand-scored: the eval checks that the **scoring
  pipeline** separates known-good from known-bad answers, not that the
  LLM scores real candidates correctly. Live scoring quality still
  needs a human-reviewed sample of real calls.
- Three personas is a smoke test, not a benchmark. Before trusting the
  screen for real hiring decisions, run it on 10–20 past screens with
  known outcomes and check the recommendation matches the human call.
