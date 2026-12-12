"""Interview flow tests: 4 core questions in order, one follow-up max,
summary contains recommendation + per-dimension scores."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.agent import InterviewerAgent, build_system_prompt, extract_tool_call
from app.interview import build_state, load_json
from app.main import build_twiml, handle_turn
from app.summary import build_summary

BASE = Path(__file__).resolve().parent.parent
DATA = BASE / "data"


def _state():
    return build_state("test-call-flow", "+65 8000 0000", DATA)


def _agent(state):
    prompt = build_system_prompt(
        load_json(DATA / "jd.json"), load_json(DATA / "candidate.json"),
        load_json(DATA / "rubric.json"), load_json(DATA / "questions.json"))
    return InterviewerAgent(prompt, api_key=None)  # mock mode


def test_questions_are_four_in_order():
    q = load_json(DATA / "questions.json")
    assert q["total_core_questions"] == 4
    ids = [item["id"] for item in q["questions"]]
    assert ids == ["q1_build_0_to_1", "q2_retrieval", "q3_evals", "q4_production"]
    assert "0 to 1" in q["questions"][0]["text"] or "zero to one" in q["questions"][0]["text"]
    assert "retrieval" in q["questions"][1]["text"].lower()
    assert "evals" in q["questions"][2]["text"].lower() or "eval" in q["questions"][2]["text"].lower()


def test_flow_asks_four_questions_in_order():
    state = _state()
    agent = _agent(state)
    assert state.next_prompt().startswith("Hi, this is FirstCall")
    reply, pending = handle_turn(state, "Yes, now is good, you can record.", agent, False)
    assert "zero to one" in reply or "Walk me through" in reply
    answers = [
        "I built a product search assistant from zero to one at ShopLane, owning retrieval and ranking and offline evals, and the hardest trade-off was latency versus recall.",
        "I would use a two stage approach with embeddings for recall and a cross encoder for ranking, and measure with labelled relevance sets.",
        "I use offline evals on a fixed set plus a small live holdout, and I only ship when both offline and live guardrails pass.",
        "Once latency spiked in production, I traced it to a new embedding model, rolled back, and added a latency monitor.",
        "I want this role because I like shipping LLM products end to end, and in three months I want to own retrieval quality.",
    ]
    for i, ans in enumerate(answers):
        reply, pending = handle_turn(state, ans, agent, pending)
        if i < 3:
            # Next core question (or a follow-up for a thin answer — ours are long).
            assert any(k in reply for k in ("retrieval", "model version", "production", "why this")), reply
    assert state.is_core_complete
    summary = build_summary(state, DATA)
    assert summary["recommendation"] in ("Strong yes", "Yes", "No")
    assert len(summary["dimension_scores"]) == 4
    assert len(summary["answers"]) >= 4


def test_follow_up_at_most_once_per_question():
    state = _state()
    agent = _agent(state)
    handle_turn(state, "Yes, go ahead.", agent, False)
    # Thin answer (< 25 words) triggers exactly one follow-up.
    reply, pending = handle_turn(state, "I built a search assistant.", agent, False)
    assert pending is True
    reply2, pending2 = handle_turn(
        state, "We measured recall and latency on a labelled set every week.", agent, pending)
    assert pending2 is False
    # The follow-up was used once; a second thin answer to the next question
    # gets its own single follow-up, not a repeat of the first.
    assert state.follow_up_used == {"q1_build_0_to_1"}


def test_short_answer_reprompts_once():
    state = _state()
    agent = _agent(state)
    handle_turn(state, "Yes, go ahead.", agent, False)
    reply, _ = handle_turn(state, "Yes.", agent, False)
    assert "did not quite catch" in reply
    assert state.index == 0  # still on Q1


def test_extract_tool_call():
    text = 'Thanks.\n```json {"tool": "record_answer", "transcript": "hi", "score_draft": 4}```'
    assert extract_tool_call(text) == {
        "tool": "record_answer", "transcript": "hi", "score_draft": 4}
    assert extract_tool_call("plain spoken reply") is None


def test_twiml_points_at_websocket():
    xml = build_twiml("wss://example.ngrok-free.app/ws")
    assert "wss://example.ngrok-free.app/ws" in xml
    assert "ConversationRelay" in xml
    assert "FirstCall" in xml
