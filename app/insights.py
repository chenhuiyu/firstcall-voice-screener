"""Interview insights: red-flag detection, adaptive difficulty, next steps.

Pure Python, no LLM calls, no app imports — so the tests can exercise it
in isolation and the live call can use it on every turn without adding
latency. Everything here is a *heuristic* shown to the hiring manager
as a flag, never a verdict: the rubric score is still the source of
truth, and flags are only ever surfaced with the transcript that
produced them.

Three features live here:
1. ``detect_red_flags`` — thin, vague, dodging, or self-contradicting
   answers, flagged on the dashboard and in the summary.
2. ``estimate_score`` + ``adaptive_follow_up`` — a strong answer earns a
   harder follow-up, a weak answer earns a simpler rephrase; mid-range
   answers get no follow-up at all (the screen moves on).
3. ``next_step_questions`` — three tailored questions for the human
   interviewer, aimed at the weakest dimension(s) in the summary.
"""
from __future__ import annotations

import re

# Phrases that carry no information about the candidate's work. Matched
# case-insensitively, whole-phrase.
VAGUE_PHRASES = (
    "pretty good",
    "you know",
    "just getting it to work",
    "ai stuff",
    "or something",
    "kind of",
    "sort of",
    "feels better",
    "just test it",
)

# Hedging / dodging language.
DODGE_PHRASES = (
    "i don't know",
    "not sure",
    "ask someone",
    "restart it",
    "i would probably",
)

# Words that signal a concrete, measurable answer.
STRONG_MARKERS = (
    "trade-off", "tradeoff", "versus", "instead", "because", "measured",
    "monitor", "compared", "budget", "latency", "recall", "golden",
    "holdout", "canary", "rollback", "p95", "p99",
)

NUMBER_WORDS = {
    "one", "two", "three", "four", "five", "six", "seven", "eight",
    "nine", "ten", "twenty", "fifty", "hundred", "thousand", "million",
    "percent", "points",
}

# Questions where a strong answer is expected to name a number (a metric,
# a latency, a scale, a percentage). The closing motivation question is
# deliberately excluded — it is about intent, not measurement.
NUMBER_EXPECTED = {"q1_build_0_to_1", "q2_retrieval", "q3_evals"}

# No-incident language for the production question (Q4).
NO_INCIDENT_PHRASES = (
    "not really had", "never happened", "haven't", "hasn't happened",
    "not really", "never really",
)


def word_count(text: str) -> int:
    return len((text or "").strip().split())


def has_number(text: str) -> bool:
    """A digit, or a number word ("ten", "percent", "million", ...)."""
    if re.search(r"\d", text or ""):
        return True
    words = {w.strip(".,;:!?").lower() for w in (text or "").split()}
    return bool(words & NUMBER_WORDS)


def estimate_score(text: str) -> int:
    """Heuristic 1-5 quality estimate for an answer, used only to pick
    the follow-up difficulty when no LLM score exists yet (mock mode, or
    before the live model's score lands). It is *not* the recorded score:
    the rubric draft score is what the summary uses.

    3 is the default. +1 for a number, +1 for a long, specific answer
    (50+ words with a number and a strong marker). -1 for < 15 words,
    -1 for vague / filler language. Clamped to 1-5.
    """
    text = text or ""
    words = word_count(text)
    if words <= 2:
        return 1
    score = 3
    low = text.lower()
    if has_number(text):
        score += 1
    if words >= 50 and has_number(text) and any(
            m in low for m in STRONG_MARKERS):
        score += 1
    if words < 15:
        score -= 1
    if any(p in low for p in VAGUE_PHRASES + DODGE_PHRASES):
        score -= 1
    return max(1, min(5, score))


def detect_red_flags(text: str, question_id: str,
                     candidate: dict | None = None,
                     jd: dict | None = None,
                     is_follow_up: bool = False) -> list[dict]:
    """Return red flags for one answer. Empty list means nothing flagged.

    Each flag is {"code", "severity" ("high"|"medium"), "label", "detail"}.
    ``candidate`` / ``jd`` are optional; the contradiction check only runs
    when the candidate profile supplies years_experience. Follow-up
    answers skip the no-numbers check: a follow-up is an elaboration,
    not the primary evidence — the numbers check applies to core answers.
    """
    text = text or ""
    words = word_count(text)
    low = text.lower()
    flags: list[dict] = []

    if words < 15:
        flags.append({
            "code": "too_short",
            "severity": "high" if words <= 2 else "medium",
            "label": "Too short to judge",
            "detail": f"Only {words} words — not enough signal to score fairly.",
        })

    if (question_id in NUMBER_EXPECTED and not is_follow_up
            and words >= 15 and not has_number(text)):
        flags.append({
            "code": "no_numbers",
            "severity": "medium",
            "label": "No numbers",
            "detail": ("No metric, latency, scale, or percentage — strong "
                       "answers name a number."),
        })

    vague_hit = next((p for p in VAGUE_PHRASES if p in low), None)
    if vague_hit:
        flags.append({
            "code": "vague",
            "severity": "medium",
            "label": "Vague / filler language",
            "detail": f"Contains filler: '{vague_hit}'.",
        })

    dodge_hit = next((p for p in DODGE_PHRASES if p in low), None)
    if dodge_hit:
        flags.append({
            "code": "dodge",
            "severity": "high",
            "label": "Dodged the question",
            "detail": f"Deflects instead of answering: '{dodge_hit}'.",
        })

    if question_id == "q4_production" and any(
            p in low for p in NO_INCIDENT_PHRASES):
        flags.append({
            "code": "no_example",
            "severity": "high",
            "label": "No production incident example",
            "detail": ("The role requires production debugging, but no "
                       "incident was described."),
        })

    if candidate:
        years = candidate.get("years_experience")
        m = re.search(r"(\d+)\s+years", low)
        if years is not None and m:
            claimed = int(m.group(1))
            if claimed != years:
                flags.append({
                    "code": "contradiction",
                    "severity": "high",
                    "label": "Contradicts profile",
                    "detail": (f"Claims {claimed} years of experience; "
                               f"profile says {years}."),
                })

    return flags


def adaptive_follow_up(question: dict, answer_text: str,
                       score: int) -> tuple[str, str]:
    """Pick the follow-up difficulty for one answer.

    Returns (kind, text): kind is "harder" (score 5), "simpler"
    (score <= 2) or "standard" (anything else). The caller decides
    whether a follow-up is warranted at all — this only picks which one.
    """
    if score >= 5:
        return ("harder",
                question.get("hard_follow_up") or question["follow_up"])
    if score <= 2:
        return ("simpler",
                question.get("simple_follow_up") or question["follow_up"])
    return ("standard", question["follow_up"])


# Tailored human-interviewer questions, keyed by rubric dimension.
# Each list is ordered most-probing first; next_step_questions() takes
# two from the weakest dimension and one from the second-weakest.
NEXT_STEP_TEMPLATES: dict[str, list[str]] = {
    "technical_depth": [
        "Walk me through the exact retrieval stack you would build for a "
        "10M-item catalog — what breaks first at that scale?",
        "Your last answer named a trade-off but no number — ask for the "
        "metric that decided it.",
        "Give me a failure mode of your approach and how you would detect "
        "it in production.",
    ],
    "problem_solving": [
        "Here is a scenario: offline evals improve but live feedback "
        "worsens — walk me through your first three checks.",
        "Describe a time a follow-up question changed your mind "
        "mid-answer — what did you rethink?",
        "What assumption in your last answer is riskiest, and how would "
        "you test it?",
    ],
    "communication": [
        "Explain your last project to a non-technical stakeholder in 60 "
        "seconds — context, decision, result.",
        "Your last answer was hard to follow — ask them to restate it as "
        "context, decision, result.",
        "Give me the one-sentence version of your answer, then the "
        "evidence for it.",
    ],
    "motivation_fit": [
        "What part of this role would you find hardest in month one, and "
        "why?",
        "What do you want to own in the first three months — and what "
        "would success look like in numbers?",
        "Why this team and product, specifically — not just any LLM role?",
    ],
}

_GENERIC_NEXT_STEPS = [
    "Human interviewer: probe the lowest-scoring dimension with a live "
    "coding or system-design exercise.",
    "Ask for a second concrete example in the area flagged under risks.",
    "Confirm availability, notice period, and compensation expectations "
    "before advancing.",
]


def next_step_questions(dimension_scores: dict,
                        rubric: dict | None = None) -> list[dict]:
    """Three tailored questions for the human interviewer.

    Two target the weakest dimension, one targets the second-weakest.
    Returns [{"dimension", "dimension_name", "question"}]. Falls back to
    generic steps if there are no scores at all.
    """
    if not dimension_scores:
        return [{"dimension": "", "dimension_name": "General",
                 "question": q} for q in _GENERIC_NEXT_STEPS]
    # dimension_scores is keyed by dimension id; values carry "name".
    ranked_ids = sorted(
        dimension_scores.keys(),
        key=lambda d: (dimension_scores[d].get("score", 3.0),
                       dimension_scores[d].get("n_answers", 0)),
    )
    weakest_id = ranked_ids[0]
    second_id = ranked_ids[1] if len(ranked_ids) > 1 else ranked_ids[0]
    # Two questions for the weakest dimension, one for the second-weakest.
    picks = [(weakest_id, 0), (weakest_id, 1), (second_id, 0)]
    out: list[dict] = []
    for dim_id, template_idx in picks:
        templates = NEXT_STEP_TEMPLATES.get(dim_id) or _GENERIC_NEXT_STEPS
        question = templates[template_idx % len(templates)]
        out.append({
            "dimension": dim_id,
            "dimension_name": dimension_scores[dim_id].get("name", "General"),
            "question": question,
        })
    return out
