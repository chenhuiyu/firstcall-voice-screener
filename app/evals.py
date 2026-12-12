"""Offline eval runner: screen 3 mock personas, save scored summaries.

Runs the deterministic interview flow (no LLM, no network) so evals are
reproducible: each persona answers the same 5 questions, each answer
carries a human-style rubric draft score, and build_summary() turns them
into per-dimension scores + a recommendation. Run:

    python -m app.evals            # writes data/evals/*.json + *.md

Expected calibration: strong -> Strong yes, average -> Yes, weak -> No.
If the ordering ever inverts, the rubric mapping or the question ->
dimension map in data/questions.json is broken — fix that, not the
personas.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from .interview import build_state, load_json
from .summary import build_summary, save_summary, to_markdown

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
EVALS_DIR = DATA_DIR / "evals"


def run_persona(persona: dict, data_dir: Path = DATA_DIR,
                out_dir: Path | None = None) -> dict:
    """Screen one persona end to end; returns its summary dict."""
    out_dir = out_dir or (data_dir / "evals")
    state = build_state(f"eval-{persona['id']}", "+65 8000 0000", data_dir)
    state.consent_given = True
    # A realistic 7-minute screen, not a 0-second one.
    state.started_at = time.time() - 420
    for ans in persona["answers"]:
        state.record_answer(ans["transcript"], ans.get("score_draft"))
    summary = build_summary(state, data_dir)
    # Evals are per-persona, not per the shared mock candidate file.
    summary["candidate_name"] = persona["name"]
    summary["candidate_id"] = persona["id"]
    summary["call_sid"] = f"eval-{persona['id']}"
    summary["persona_label"] = persona["label"]
    summary["expected_recommendation"] = persona["expected_recommendation"]
    summary["calibration_ok"] = (
        summary["recommendation"] == persona["expected_recommendation"])
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{persona['id']}.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8")
    (out_dir / f"{persona['id']}.md").write_text(
        to_markdown(summary), encoding="utf-8")
    return summary


def run_all(data_dir: Path = DATA_DIR,
            out_dir: Path | None = None) -> list[dict]:
    personas = load_json(data_dir / "personas.json")["personas"]
    return [run_persona(p, data_dir, out_dir) for p in personas]


if __name__ == "__main__":
    results = run_all()
    for r in results:
        flag = "OK " if r["calibration_ok"] else "MISMATCH"
        print(f"{flag} {r['candidate_name']:<22} {r['overall_score']}/5 "
              f"{r['recommendation']} (expected {r['expected_recommendation']})")
