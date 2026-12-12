"""Rubric + summary tests: scores stay in 1-5, recommendation mapping holds."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.interview import clamp_score, load_json
from app.summary import build_summary

DATA = Path(__file__).resolve().parent.parent / "data"


class FakeState:
    def __init__(self, answers):
        self.call_sid = "test-call-1"
        self.candidate_id = "mock-001"
        self.answers = answers
        self.elapsed_seconds = 120.0


class FakeAnswer:
    def __init__(self, qid, transcript, score):
        self.question_id = qid
        self.transcript = transcript
        self.score_draft = score
        self.was_follow_up = False


def test_rubric_has_four_dimensions_with_1_3_5():
    rubric = load_json(DATA / "rubric.json")
    assert len(rubric["dimensions"]) == 4
    for dim in rubric["dimensions"]:
        assert set(dim["levels"].keys()) == {"1", "3", "5"}
        assert dim["id"] and dim["name"]


def test_clamp_score():
    assert clamp_score(0) == 1
    assert clamp_score(6) == 5
    assert clamp_score(3.6) == 4
    assert clamp_score(None) == 3
    assert clamp_score("bad") == 3


def test_summary_recommendation_mapping():
    # All 5s -> Strong yes; all 3s -> Yes; all 1s -> No.
    for scores, expected in [([5, 5, 5, 5], "Strong yes"),
                             ([3, 3, 3, 3], "Yes"),
                             ([1, 1, 1, 1], "No")]:
        answers = [
            FakeAnswer(qid, f"answer {i}", s)
            for i, (qid, s) in enumerate(zip(
                ["q1_build_0_to_1", "q2_retrieval", "q3_evals", "q4_production"],
                scores))
        ]
        summary = build_summary(FakeState(answers), DATA)
        assert summary["recommendation"] == expected, summary
        assert set(summary["dimension_scores"].keys()) == {
            "technical_depth", "problem_solving", "communication", "motivation_fit"}
        for v in summary["dimension_scores"].values():
            assert 1 <= v["score"] <= 5


def test_summary_defaults_unscored_to_3():
    answers = [FakeAnswer("q1_build_0_to_1", "some answer", None)]
    summary = build_summary(FakeState(answers), DATA)
    assert summary["overall_score"] == 3.0
    assert summary["recommendation"] == "Yes"
    assert summary["strengths"] and summary["risks"]
    assert summary["suggested_next_steps"]
