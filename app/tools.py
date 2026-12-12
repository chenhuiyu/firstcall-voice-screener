"""Tools the interviewer LLM can invoke (JSON function calling).

Each tool is a plain Python function over the loaded JSON data and the
live InterviewState — no network, no side effects except recording an
answer and writing the final summary. Tool schemas are given in the
Gemini function-declaration shape so agent.py can hand them to the model.
"""
from __future__ import annotations

from pathlib import Path

from .interview import InterviewState, clamp_score, load_json
from .summary import build_summary


def get_job_description(data_dir: Path) -> dict:
    return load_json(data_dir / "jd.json")


def get_candidate_profile(data_dir: Path) -> dict:
    return load_json(data_dir / "candidate.json")


def record_answer(state: InterviewState, transcript: str,
                  score_draft: int | None = None):
    """Record the candidate's answer to the current question.

    score_draft is a private 1-5 draft against the rubric for the
    dimensions of this question. Never speak it aloud.
    """
    return state.record_answer(transcript, clamp_score(score_draft)
                               if score_draft is not None else None)


def write_summary(state: InterviewState, data_dir: Path) -> dict:
    """Finalise the screen. Call only after all core questions are done."""
    return build_summary(state, data_dir)


TOOL_SCHEMAS = [
    {
        "name": "get_job_description",
        "description": "Return the job description for the role being screened.",
        "parameters": {"type": "OBJECT", "properties": {}},
    },
    {
        "name": "get_candidate_profile",
        "description": "Return the mock candidate profile for this call.",
        "parameters": {"type": "OBJECT", "properties": {}},
    },
    {
        "name": "record_answer",
        "description": (
            "Record the candidate's answer to the current interview question, "
            "with a private 1-5 draft score. Never reveal the score aloud."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "transcript": {"type": "STRING"},
                "score_draft": {"type": "INTEGER"},
            },
            "required": ["transcript"],
        },
    },
    {
        "name": "write_summary",
        "description": (
            "Build the scored summary (per-dimension scores, overall "
            "recommendation, strengths, risks) after all questions are done."
        ),
        "parameters": {"type": "OBJECT", "properties": {}},
    },
]


def dispatch_tool(name: str, args: dict, state: InterviewState,
                  data_dir: Path):
    if name == "get_job_description":
        return get_job_description(data_dir)
    if name == "get_candidate_profile":
        return get_candidate_profile(data_dir)
    if name == "record_answer":
        ans = record_answer(state, args.get("transcript", ""),
                            args.get("score_draft"))
        return {"question_id": ans.question_id, "recorded": True}
    if name == "write_summary":
        return write_summary(state, data_dir)
    raise ValueError(f"unknown tool: {name}")
