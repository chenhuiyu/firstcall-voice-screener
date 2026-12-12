"""Live-agent internals, tested without network (fake Gemini responses).

Regression tests for two bugs found by the live smoke test (2026-12-05):
1. The genai Client was a local in __init__, got garbage collected, and
   every live turn failed with "client has been closed".
2. The model returns native function_call parts, not fenced JSON, so
   response.text was empty and scores were never applied.
"""
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.agent import InterviewerAgent
from app.interview import build_state, load_json

BASE = Path(__file__).resolve().parent.parent
DATA = BASE / "data"


def _agent():
    agent = InterviewerAgent.__new__(InterviewerAgent)
    agent.mock = False
    agent.chat = None
    agent._client = SimpleNamespace()  # the fix: a kept-alive client ref
    return agent


def _fake_response(text="", calls=None):
    parts = []
    if text:
        parts.append(SimpleNamespace(text=text, function_call=None))
    for name, args in (calls or []):
        parts.append(SimpleNamespace(
            text=None, function_call=SimpleNamespace(name=name, args=args)))
    return SimpleNamespace(
        candidates=[SimpleNamespace(content=SimpleNamespace(parts=parts))])


def test_response_text_ignores_function_call_parts():
    agent = _agent()
    resp = _fake_response(
        "Walk me through your project.",
        calls=[("record_answer", {"transcript": "x", "score_draft": 4})])
    assert agent._response_text(resp) == "Walk me through your project."
    assert agent._response_text(_fake_response(calls=[
        ("record_answer", {"transcript": "x", "score_draft": 4})])) == ""


def test_apply_function_call_scores_last_answer_without_double_record():
    agent = _agent()
    state = build_state("test-fc", "+65 8000 0000", DATA)
    state.consent_given = True
    state.record_answer("I built a search assistant from zero to one.", None)
    assert len(state.answers) == 1
    assert state.answers[0].score_draft is None
    agent._apply_function_calls(_fake_response(calls=[
        ("record_answer", {"transcript": "dup?", "score_draft": 5})]), state)
    assert len(state.answers) == 1  # no duplicate answer recorded
    assert state.answers[0].score_draft == 5
    # write_summary calls are ignored here — main.py finalises the call.
    agent._apply_function_calls(_fake_response(
        calls=[("write_summary", {})]), state)
    assert len(state.answers) == 1


def test_agent_keeps_client_reference():
    agent = _agent()
    assert agent._client is not None


# Regression test for the live-mode consent bug (found by
# demo/demo-call.py, 2026-12-05): consent handling only existed in the
# mock path, so in live mode the first substantive answer was swallowed
# by the consent branch and the screen shifted by one turn. Consent is
# now handled in generate() before any model call, in both modes.
def test_consent_first_answer_is_not_swallowed():
    from app.main import handle_turn

    state = build_state("test-consent", "+65 8000 0000", DATA)
    prompt = (
        "You are FirstCall, a warm but professional AI phone interviewer."
    )
    agent = InterviewerAgent(prompt, api_key=None)  # mock mode
    reply, pending = handle_turn(state, "Yes, now is good, go ahead.",
                                 agent, False)
    assert state.consent_given is True
    assert "zero to one" in reply or "Walk me through" in reply
    # The first real answer must be recorded as the Q1 answer, not lost.
    reply, pending = handle_turn(
        state,
        "I built a product search assistant from zero to one, owning "
        "retrieval and ranking, and the hardest trade-off was latency "
        "versus recall.",
        agent, False)
    assert len(state.answers) == 1
    assert state.answers[0].question_id == "q1_build_0_to_1"
    assert "retrieval" in state.answers[0].transcript.lower()


def test_consent_does_not_call_the_live_model():
    """In live mode, the consent turn must not reach the LLM at all."""
    agent = _agent()  # mock=False, chat=None, kept-alive client ref

    class ExplodingChat:
        def send_message(self, _text):
            raise AssertionError("consent turn must not call the model")

    agent.chat = ExplodingChat()
    state = build_state("test-consent-live", "+65 8000 0000", DATA)
    reply = agent.generate("Yes, now is good, go ahead.", state)
    assert state.consent_given is True
    assert "zero to one" in reply or "Walk me through" in reply


def test_bad_time_offers_reschedule_without_consent():
    agent = InterviewerAgent("prompt", api_key=None)
    state = build_state("test-bad-time", "+65 8000 0000", DATA)
    reply = agent.generate("Sorry, this is a bad time, can you call back?",
                           state)
    assert state.consent_given is False
    assert "reschedule" in reply.lower()
