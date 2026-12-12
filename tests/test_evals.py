"""Eval runner tests: 3 fictional personas calibrate in order and the
closing answer now maps to motivation_fit (regression test for the
"closing" id bug — see app/interview.py)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.evals import run_all, run_persona
from app.interview import build_state, load_json

BASE = Path(__file__).resolve().parent.parent
DATA = BASE / "data"


def _persona(pid):
    personas = load_json(DATA / "personas.json")["personas"]
    return next(p for p in personas if p["id"] == pid)


def test_personas_calibrate_in_order(tmp_path):
    results = {r["candidate_id"]: r for r in run_all(DATA, tmp_path)}
    assert results["persona-strong"]["recommendation"] == "Strong yes"
    assert results["persona-average"]["recommendation"] == "Yes"
    assert results["persona-weak"]["recommendation"] == "No"
    assert (results["persona-strong"]["overall_score"]
            > results["persona-average"]["overall_score"]
            > results["persona-weak"]["overall_score"])
    assert all(r["calibration_ok"] for r in results.values())
    for pid in results:
        assert (tmp_path / f"{pid}.json").exists()
        assert (tmp_path / f"{pid}.md").exists()


def test_closing_answer_maps_to_motivation(tmp_path):
    summary = run_persona(_persona("persona-strong"), DATA, tmp_path)
    # Strong persona's closing answer scored 5 -> motivation_fit must be 5,
    # not the old default of 3.0.
    assert summary["dimension_scores"]["motivation_fit"]["score"] == 5.0
    weak = run_persona(_persona("persona-weak"), DATA, tmp_path)
    assert weak["dimension_scores"]["motivation_fit"]["score"] == 1.0


def test_record_answer_uses_closing_question_id():
    state = build_state("test-closing-id", "+65 8000 0000", DATA)
    state.consent_given = True
    for i in range(4):
        state.record_answer(f"core answer {i}", 3)
    ans = state.record_answer("I want this role because...", 5)
    assert ans.question_id == "q5_motivation"
    assert state.closing_sent is True
    assert state.is_complete is True
