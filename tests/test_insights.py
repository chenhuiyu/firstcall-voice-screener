"""v2 insights tests: red-flag detector, adaptive difficulty, next-step
generator, and their wiring into summaries and the live API."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient

from app.evals import run_persona
from app.insights import (
    adaptive_follow_up,
    detect_red_flags,
    estimate_score,
    next_step_questions,
)
from app.interview import build_state, load_json
from app.main import app, handle_turn
from app.agent import InterviewerAgent, build_system_prompt
from app.summary import build_summary

BASE = Path(__file__).resolve().parent.parent
DATA = BASE / "data"

STRONG_Q1 = ("I built a product search assistant from zero to one at "
             "ShopLane, owning retrieval, ranking, and offline evals. The "
             "hardest trade-off was latency versus recall: a larger "
             "cross-encoder re-ranker lifted recall at ten by eight points "
             "but pushed p95 latency from 180 to 420 milliseconds, over our "
             "250 budget, so we shipped a distilled model and cached the "
             "top ten thousand queries.")
WEAK_Q1 = ("I worked on AI stuff at my last job. It was pretty good. The "
           "hardest part was, you know, just getting it to work.")
THIN = "I built a search assistant."


def _questions():
    return load_json(DATA / "questions.json")


def test_estimate_score_separates_strong_from_weak():
    assert estimate_score(STRONG_Q1) == 5
    assert estimate_score(WEAK_Q1) <= 2
    assert estimate_score(THIN) <= 2
    assert estimate_score("Yes.") == 1
    # A correct-but-generic ~30-word answer with no numbers stays mid.
    assert estimate_score(
        "I built a chatbot for our support team. The hardest part was "
        "making it accurate, so we used retrieval and tested it with users "
        "before launch.") == 3


def test_detect_red_flags_weak_answer():
    flags = detect_red_flags(WEAK_Q1, "q1_build_0_to_1")
    codes = {f["code"] for f in flags}
    assert "vague" in codes
    # Weak Q1 has no digit and is a numbers-expected question.
    assert "no_numbers" in codes
    assert all(f["severity"] in ("high", "medium") for f in flags)
    assert all(f["label"] and f["detail"] for f in flags)


def test_detect_red_flags_strong_answer_is_clean():
    assert detect_red_flags(STRONG_Q1, "q1_build_0_to_1") == []


def test_no_numbers_skipped_for_follow_up_answers():
    # A follow-up is an elaboration, not the primary evidence: no digit
    # is fine here, so no no_numbers flag.
    text = ("For misspellings I would add a character-level fallback and "
            "a multilingual embedding, and rank cold-start items on "
            "catalog text first.")
    assert not any(f["code"] == "no_numbers" for f in detect_red_flags(
        text, "q2_retrieval", is_follow_up=True))
    assert any(f["code"] == "no_numbers" for f in detect_red_flags(
        text, "q2_retrieval", is_follow_up=False))


def test_detect_red_flags_too_short_and_dodge_and_no_example():
    assert any(f["code"] == "too_short"
               for f in detect_red_flags("Yes.", "q1_build_0_to_1"))
    flags = detect_red_flags(
        "I have not really had that happen. If it did I would probably "
        "restart it or ask someone on the team.", "q4_production")
    codes = {f["code"] for f in flags}
    assert "no_example" in codes
    assert "dodge" in codes


def test_detect_red_flags_contradiction():
    candidate = load_json(DATA / "candidate.json")  # 4 years experience
    flags = detect_red_flags(
        "I have 10 years of experience building search systems.",
        "q1_build_0_to_1", candidate)
    assert any(f["code"] == "contradiction" for f in flags)
    assert not any(f["code"] == "contradiction" for f in detect_red_flags(
        "I have 4 years of experience building search systems.",
        "q1_build_0_to_1", candidate))


def test_adaptive_follow_up_picks_difficulty():
    q = _questions()["questions"][0]
    kind, text = adaptive_follow_up(q, STRONG_Q1, 5)
    assert kind == "harder"
    assert "traffic doubled" in text
    kind, text = adaptive_follow_up(q, WEAK_Q1, 1)
    assert kind == "simpler"
    assert "day to day" in text
    kind, _ = adaptive_follow_up(q, "a middling answer", 3)
    assert kind == "standard"


def test_next_step_questions_target_weakest_dimension():
    scores = {
        "technical_depth": {"name": "Technical depth", "score": 2.0, "n_answers": 2},
        "problem_solving": {"name": "Problem-solving / follow-up quality", "score": 4.0, "n_answers": 2},
        "communication": {"name": "Communication clarity", "score": 3.0, "n_answers": 2},
        "motivation_fit": {"name": "Motivation / role fit", "score": 3.5, "n_answers": 1},
    }
    qs = next_step_questions(scores)
    assert len(qs) == 3
    assert qs[0]["dimension"] == "technical_depth"
    assert qs[1]["dimension"] == "technical_depth"
    assert qs[2]["dimension"] == "communication"  # second-weakest
    assert all(q["question"] for q in qs)
    assert len({q["question"] for q in qs}) == 3


def _agent_and_state():
    state = build_state("test-insights", "+65 8000 0000", DATA)
    prompt = build_system_prompt(
        load_json(DATA / "jd.json"), load_json(DATA / "candidate.json"),
        load_json(DATA / "rubric.json"), _questions())
    return state, InterviewerAgent(prompt, api_key=None)


def test_strong_answer_gets_harder_follow_up_in_flow():
    state, agent = _agent_and_state()
    handle_turn(state, "Yes, go ahead, you can record.", agent, False)
    reply, pending = handle_turn(state, STRONG_Q1, agent, False)
    assert pending is True
    assert "traffic doubled" in reply
    assert state.follow_up_kinds.get("q1_build_0_to_1") == "harder"
    assert state.answers[-1].estimated_score == 5


def test_weak_answer_gets_simpler_follow_up_and_flag_in_flow():
    state, agent = _agent_and_state()
    handle_turn(state, "Yes, go ahead.", agent, False)
    reply, pending = handle_turn(state, WEAK_Q1, agent, False)
    assert pending is True
    assert "day to day" in reply
    assert state.follow_up_kinds.get("q1_build_0_to_1") == "simpler"
    codes = {f["code"] for f in state.answers[-1].red_flags}
    assert "vague" in codes


def test_mid_answer_gets_no_follow_up():
    state, agent = _agent_and_state()
    handle_turn(state, "Yes, go ahead.", agent, False)
    reply, pending = handle_turn(
        state,
        "I built a chatbot for our support team. The hardest part was "
        "making it accurate, so we used retrieval and tested it with users "
        "before launch.", agent, False)
    assert pending is False
    assert "retrieval" in reply.lower()


def test_summary_carries_flags_and_next_steps(tmp_path):
    personas = load_json(DATA / "personas.json")["personas"]
    weak = next(p for p in personas if p["id"] == "persona-weak")
    summary = run_persona(weak, DATA, tmp_path)
    assert summary["red_flags"], "weak persona should raise flags"
    assert any(f["code"] == "vague" for f in summary["red_flags"])
    assert len(summary["next_step_questions"]) == 3
    assert len(summary["suggested_next_steps"]) == 3
    # Weakest dimension for the weak persona is motivation (1.0).
    assert summary["next_step_questions"][0]["dimension"] == "motivation_fit"
    strong = next(p for p in personas if p["id"] == "persona-strong")
    s2 = run_persona(strong, DATA, tmp_path)
    assert s2["red_flags"] == []


def test_api_live_includes_flags_comparison_and_next_steps():
    client = TestClient(app)
    body = client.get("/api/live").json()
    assert "comparison" in body
    assert len(body["comparison"]) == 3
    names = [c["candidate_name"] for c in body["comparison"]]
    assert names[0].startswith("Maya")  # strongest first
    assert body["comparison"][0]["overall_score"] == 4.8


def test_dashboard_v2_renders_new_sections():
    client = TestClient(app)
    html = client.get("/dashboard").text
    for needle in ("Live transcript", "Red flags", "Candidate comparison",
                   "Next steps", "themeBtn", "/api/live", "statFlags"):
        assert needle in html, needle
