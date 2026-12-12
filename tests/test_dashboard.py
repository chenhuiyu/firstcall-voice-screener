"""Dashboard + live API tests: /dashboard serves the page, /api/live
returns live call state, TwiML now carries the Google Chirp voice."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient

from app.main import app, build_twiml

client = TestClient(app)


def test_dashboard_loads():
    r = client.get("/dashboard")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    assert "FirstCall" in r.text
    assert "Live transcript" in r.text
    assert "/api/live" in r.text


def test_api_live_shape():
    r = client.get("/api/live")
    assert r.status_code == 200
    body = r.json()
    assert "calls" in body and "recent_summaries" in body
    assert body["mode"] in ("live", "mock")
    assert isinstance(body["calls"], list)


def test_health_and_index_list_dashboard():
    assert client.get("/health").status_code == 200
    body = client.get("/").json()
    assert body["dashboard"] == "/dashboard"
    assert body["live"] == "/api/live"


def test_twiml_uses_google_chirp_voice():
    xml = build_twiml("wss://example.ngrok-free.app/ws")
    assert 'ttsProvider="Google"' in xml
    assert 'voice="en-US-Chirp3-HD-Aoede"' in xml
    assert 'transcriptionProvider="Google"' in xml
    assert 'language="en-US"' in xml
    assert "ConversationRelay" in xml


def test_api_live_reports_twilio_number_status():
    # No Twilio number is attached yet (trial cannot claim one — see
    # README "Live call"), so the dashboard must say so honestly.
    body = client.get("/api/live").json()
    assert "twilio_number_attached" in body
    assert isinstance(body["twilio_number_attached"], bool)


def test_simulated_call_detection_and_banner():
    from app.dashboard import is_simulated_call, live_snapshot
    from app.interview import build_state

    assert is_simulated_call("demo-strong-001") is True
    assert is_simulated_call("test-call-flow") is True
    assert is_simulated_call("CA1234567890abcdef") is False
    base = Path(__file__).resolve().parent.parent
    state = build_state("demo-x", "+65 8000 0000", base / "data")
    snap = live_snapshot(
        {"demo-x": {"state": state, "caller_phone": "+65 8000 0000",
                    "transcript": [], "summary": None}},
        base / "data", base / "data" / "summaries")
    assert snap["calls"][0]["simulated"] is True
    html = client.get("/dashboard").text
    assert "Simulated demo" in html
    assert "simBadge" in html


def test_recording_decline_continues_without_recording():
    from app.agent import InterviewerAgent, build_system_prompt
    from app.interview import build_state, load_json
    from app.main import handle_turn

    base = Path(__file__).resolve().parent.parent
    data = base / "data"
    state = build_state("test-no-record", "+65 8000 0000", data)
    prompt = build_system_prompt(
        load_json(data / "jd.json"), load_json(data / "candidate.json"),
        load_json(data / "rubric.json"), load_json(data / "questions.json"))
    agent = InterviewerAgent(prompt, api_key=None)
    reply, _ = handle_turn(state, "Yes, but please do not record this call.", agent, False)
    assert state.consent_given is True
    assert state.recording_consented is False
    assert "no recording" in reply.lower()
    assert "zero to one" in reply or "Walk me through" in reply
