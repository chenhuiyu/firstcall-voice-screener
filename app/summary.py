"""Scored summary for the hiring manager.

Built from recorded answers only — never from vibes. Each rubric
dimension gets the mean of the draft scores of the answers mapped to it
(default 3 when an answer was never scored), clamped to 1-5.
Overall recommendation: Strong yes (>= 4.0), Yes (>= 3.0), otherwise No.
"""
from __future__ import annotations

import json
from pathlib import Path

from .insights import detect_red_flags, next_step_questions
from .interview import InterviewState, clamp_score, load_json


def build_summary(state: InterviewState, data_dir: Path) -> dict:
    rubric = load_json(data_dir / "rubric.json")
    questions_data = load_json(data_dir / "questions.json")
    candidate = load_json(data_dir / "candidate.json")
    jd = load_json(data_dir / "jd.json")

    # Map question id -> rubric dimensions.
    q_to_dims: dict[str, list[str]] = {}
    for q in questions_data["questions"]:
        q_to_dims[q["id"]] = q.get("rubric", [])
    if questions_data.get("closing_question"):
        q_to_dims[questions_data["closing_question"]["id"]] = questions_data[
            "closing_question"
        ].get("rubric", [])

    # Collect draft scores per dimension.
    per_dim: dict[str, list[int]] = {d["id"]: [] for d in rubric["dimensions"]}
    for ans in state.answers:
        base_id = ans.question_id.split(":")[0]
        dims = q_to_dims.get(base_id, [])
        score = ans.score_draft if ans.score_draft is not None else 3
        for dim in dims:
            if dim in per_dim:
                per_dim[dim].append(clamp_score(score))

    dimension_scores = {}
    for dim in rubric["dimensions"]:
        scores = per_dim[dim["id"]]
        dimension_scores[dim["id"]] = {
            "name": dim["name"],
            "score": round(sum(scores) / len(scores), 1) if scores else 3.0,
            "n_answers": len(scores),
        }

    overall = round(
        sum(v["score"] for v in dimension_scores.values()) / len(dimension_scores), 1
    )
    if overall >= 4.0:
        recommendation = "Strong yes"
    elif overall >= 3.0:
        recommendation = "Yes"
    else:
        recommendation = "No"

    # v2 insights: red flags per answer (kept with the transcript that
    # produced them) and three next-step questions for the human
    # interviewer, aimed at the weakest dimension(s).
    red_flags = []
    for ans in state.answers:
        base_id = ans.question_id.split(":")[0]
        for flag in detect_red_flags(ans.transcript, base_id,
                                     candidate, jd, ans.was_follow_up):
            red_flags.append({"question_id": base_id, **flag})
    next_steps = next_step_questions(dimension_scores)

    return {
        "call_sid": state.call_sid,
        "candidate_id": state.candidate_id,
        "candidate_name": candidate.get("name", "Mock candidate"),
        "role": jd.get("role", ""),
        "company": jd.get("company", ""),
        "overall_score": overall,
        "recommendation": recommendation,
        "dimension_scores": dimension_scores,
        "answers": [
            {
                "question_id": a.question_id,
                "transcript": a.transcript,
                "score_draft": a.score_draft,
                "was_follow_up": a.was_follow_up,
            }
            for a in state.answers
        ],
        "duration_seconds": round(state.elapsed_seconds, 1),
        "strengths": _strengths(dimension_scores),
        "risks": _risks(dimension_scores),
        "red_flags": red_flags,
        "next_step_questions": next_steps,
        "suggested_next_steps": [q["question"] for q in next_steps],
    }


def _strengths(dimension_scores: dict) -> list[str]:
    return [
        v["name"]
        for v in dimension_scores.values()
        if v["score"] is not None and v["score"] >= 4.0
    ] or ["No dimension scored 4 or above; see transcripts for detail."]


def _risks(dimension_scores: dict) -> list[str]:
    return [
        v["name"]
        for v in dimension_scores.values()
        if v["score"] is not None and v["score"] < 3.0
    ] or ["No dimension scored below 3; no major risk flagged in this screen."]


def to_markdown(summary: dict) -> str:
    lines = [
        f"# FirstCall screen — {summary['candidate_name']} ({summary['candidate_id']})",
        "",
        f"Role: {summary['role']} — {summary['company']}",
        f"Call: {summary['call_sid']} · Duration: {summary['duration_seconds']}s",
        f"Overall: {summary['overall_score']}/5 — **{summary['recommendation']}**",
        "",
        "## Scores",
    ]
    for dim in summary["dimension_scores"].values():
        lines.append(f"- {dim['name']}: {dim['score']}/5 ({dim['n_answers']} answers)")
    lines += ["", "## Strengths"]
    lines += [f"- {s}" for s in summary["strengths"]]
    lines += ["", "## Risks"]
    lines += [f"- {r}" for r in summary["risks"]]
    lines += ["", "## Answers"]
    for a in summary["answers"]:
        lines.append(f"- [{a['question_id']}] {a['transcript']}")
    flags = summary.get("red_flags", [])
    lines += ["", "## Red flags"]
    if flags:
        for f in flags:
            lines.append(
                f"- [{f['question_id']}] {f['label']} ({f['severity']}): "
                f"{f['detail']}")
    else:
        lines.append("- None flagged.")
    lines += ["", "## Next steps for the human interviewer"]
    for q in summary.get("next_step_questions", []):
        lines.append(f"- [{q['dimension_name']}] {q['question']}")
    lines += ["", "## Suggested next steps"]
    lines += [f"- {s}" for s in summary["suggested_next_steps"]]
    return "\n".join(lines)


def save_summary(summary: dict, summaries_dir: Path) -> tuple[Path, Path]:
    summaries_dir.mkdir(parents=True, exist_ok=True)
    json_path = summaries_dir / f"{summary['call_sid']}.json"
    md_path = summaries_dir / f"{summary['call_sid']}.md"
    json_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    md_path.write_text(to_markdown(summary), encoding="utf-8")
    return json_path, md_path
