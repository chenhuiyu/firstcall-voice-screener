"""FirstCall — FastAPI + Twilio ConversationRelay + Gemini.

Call flow (Twilio owns STT/TTS/interruptions; we only handle text):
  1. Twilio POSTs to /voice -> TwiML points the call at wss://<host>/ws.
  2. ConversationRelay opens /ws and sends `setup` (callSid, from, to).
  3. For each `prompt` (transcribed caller speech) we run one interview
     turn and send the reply back as chunked `text` tokens (last=True on
     the final chunk) for Twilio to speak.
  4. On disconnect we finalise the screen: scored summary JSON + markdown,
     SQLite row keyed by caller phone, and a (stubbed unless configured)
     SMS to the hiring manager.

Based on Twilio's official Gemini + ConversationRelay starter (Python):
FastAPI + `google-genai` client, `client.chats.create(model=
"gemini-3.5-flash-lite")` (gemini-2.5-flash returns 404 for new accounts), TwiML `<ConversationRelay url="wss://.../ws"
welcomeGreeting="..."/>`, WebSocket message types `setup` / `prompt` /
`interrupt`. See README for the source link.

No credentials are required to import or run the health endpoint; the
server starts in mock mode (deterministic interview flow, no LLM call)
when GEMINI_API_KEY is unset.
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
from pathlib import Path
from xml.sax.saxutils import escape

from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, JSONResponse, Response

from .agent import InterviewerAgent, build_system_prompt
from .dashboard import DASHBOARD_HTML, live_snapshot
from .insights import adaptive_follow_up, detect_red_flags, estimate_score
from .interview import build_state, is_too_short
from .memory import get_summary as db_get_summary
from .memory import init_db, save_call
from .notify import notify_hiring_manager
from .summary import build_summary, save_summary
from .tools import record_answer

load_dotenv()
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
SUMMARIES_DIR = DATA_DIR / "summaries"
DB_PATH = DATA_DIR / "memory.db"

PORT = int(os.getenv("PORT", "8080"))
PUBLIC_HOST = os.getenv("PUBLIC_WS_URL") or os.getenv("NGROK_URL") or ""
WS_URL = f"wss://{PUBLIC_HOST}/ws" if PUBLIC_HOST else "wss://localhost:8080/ws"
if not PUBLIC_HOST:
    logger.warning("PUBLIC_WS_URL/NGROK_URL not set — TwiML uses placeholder %s", WS_URL)

WELCOME_GREETING = (
    "Hi, this is FirstCall, the AI interviewer for the Applied AI Engineer role. "
    "Thanks for taking this eight minute first screen."
)

app = FastAPI(title="FirstCall — AI phone screener")
sessions: dict[str, dict] = {}


# Voice: Google TTS, en-US-Chirp3-HD-Aoede — Twilio's default Google
# ConversationRelay voice (natural, warm, clearly spoken at phone
# quality). transcriptionProvider Google matches, language en-US.
# Override with TWILIO_TTS_VOICE / TWILIO_TTS_PROVIDER if a different
# voice fits the brand better. See:
# https://www.twilio.com/docs/voice/twiml/connect/conversationrelay
TTS_PROVIDER = os.getenv("TWILIO_TTS_PROVIDER", "Google")
TTS_VOICE = os.getenv("TWILIO_TTS_VOICE", "en-US-Chirp3-HD-Aoede")


def build_twiml(ws_url: str = WS_URL, greeting: str = WELCOME_GREETING) -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        "<Response>\n"
        "  <Connect>\n"
        f'    <ConversationRelay url="{escape(ws_url)}" '
        f'welcomeGreeting="{escape(greeting)}" '
        'welcomeGreetingInterruptible="speech" interruptible="speech" '
        f'language="en-US" transcriptionProvider="Google" '
        f'ttsProvider="{escape(TTS_PROVIDER)}" voice="{escape(TTS_VOICE)}" />\n'
        "  </Connect>\n"
        "</Response>"
    )


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "service": "firstcall",
        "mode": "live" if os.getenv("GEMINI_API_KEY") else "mock",
        "ws_url": WS_URL,
    }


@app.get("/")
async def index():
    return {
        "service": "FirstCall — AI phone screener (Twilio Voice AI Hackathon, Track 1)",
        "health": "/health",
        "dashboard": "/dashboard",
        "live": "/api/live",
        "twiml": "/voice (also /twiml)",
        "websocket": "/ws",
    }


@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard():
    """Live demo dashboard: transcript, progress, scores, summary."""
    return DASHBOARD_HTML


@app.get("/api/live")
async def api_live():
    """JSON polled by /dashboard once a second."""
    snap = live_snapshot(sessions, DATA_DIR, SUMMARIES_DIR)
    snap["mode"] = "live" if os.getenv("GEMINI_API_KEY") else "mock"
    # False until a Twilio number is attached: the dashboard shows a
    # "simulated demo" banner, and calls are badged SIMULATED (see
    # dashboard.is_simulated_call). No number can be claimed on the
    # trial account — see README "Live call".
    snap["twilio_number_attached"] = bool(os.getenv("TWILIO_PHONE_NUMBER"))
    return snap


@app.post("/voice")
async def voice():
    return Response(content=build_twiml(), media_type="text/xml")


@app.post("/twiml")
async def twiml():
    """Alias kept for compatibility with the Twilio Gemini starter."""
    return Response(content=build_twiml(), media_type="text/xml")


@app.get("/summary/{call_sid}")
async def get_summary(call_sid: str):
    path = SUMMARIES_DIR / f"{call_sid}.json"
    if path.exists():
        return JSONResponse(content=json.loads(path.read_text(encoding="utf-8")))
    conn = init_db(DB_PATH)
    row = db_get_summary(conn, call_sid)
    conn.close()
    if row is None:
        return JSONResponse(status_code=404, content={"error": "summary not found"})
    return JSONResponse(content=row)


def handle_turn(state, user_text: str, agent: InterviewerAgent,
                pending_follow_up: bool) -> tuple[str, bool]:
    """One interview turn. Returns (spoken reply, pending_follow_up)."""
    text = (user_text or "").strip()

    if not state.consent_given:
        return agent.generate(text, state), False

    if state.is_complete:
        return (
            "Thank you, that covers everything. The hiring team will review "
            "your answers and be in touch about next steps within a few days.",
            False,
        )

    if pending_follow_up:
        state.record_follow_up_answer(text)
        return agent.generate(text, state), False

    if is_too_short(text) and state.reprompts == 0:
        return agent.generate(text, state), False

    if state.should_wrap_up and not state.is_core_complete:
        state.closing_sent = True
        return (
            "We are nearly out of time, so let me wrap up here. Thank you for "
            "your time — the hiring team will review your answers and be in "
            "touch about next steps.",
            False,
        )

    current = state.current_question()
    just_asked_core_id = current["id"] if current is not None else None
    answer = record_answer(state, text)
    # v2 insights: heuristic score + red flags attach to this answer so
    # the dashboard can show them live; the LLM's own draft score (when
    # it lands in agent.generate) still overwrites score_draft, but the
    # heuristic estimate is what picks the follow-up difficulty — it is
    # available before any model call returns.
    est = estimate_score(text)
    answer.estimated_score = est
    answer.red_flags = detect_red_flags(
        text, just_asked_core_id or "", state.candidate, state.jd)
    # One adaptive follow-up per core question. Warranted when the answer
    # is strong (score 5 → harder), weak (score <= 2 → simpler rephrase),
    # or thin (< 15 words). Mid-range answers (3-4) move straight on.
    # The closing question gets no follow-up.
    if (just_asked_core_id is not None
            and just_asked_core_id not in state.follow_up_used):
        words = len(text.split())
        if est >= 5 or est <= 2 or words < 15:
            kind, fu_text = adaptive_follow_up(current, text, est)
            state.follow_up_used.add(just_asked_core_id)
            state.follow_up_kinds[just_asked_core_id] = kind
            state.last_follow_up_kind = kind
            return fu_text, True
    return agent.generate(text, state), False


async def send_response(websocket: WebSocket, text: str) -> None:
    """Send a reply as chunked text tokens so Twilio can speak incrementally."""
    chunks = [c.strip() for c in re.split(r"(?<=[.!?])\s+", text.strip()) if c.strip()]
    if not chunks:
        chunks = [text.strip() or "Thank you."]
    for i, chunk in enumerate(chunks):
        await websocket.send_text(json.dumps({
            "type": "text",
            "token": chunk + (" " if i < len(chunks) - 1 else ""),
            "last": i == len(chunks) - 1,
        }))


def finalize_call(call_sid: str) -> dict | None:
    """Build + persist the summary for a finished call. Returns it or None."""
    session = sessions.get(call_sid)
    if not session:
        return None
    state = session["state"]
    if not state.answers:
        return None
    summary = build_summary(state, DATA_DIR)
    session["summary"] = summary
    json_path, _ = save_summary(summary, SUMMARIES_DIR)
    conn = init_db(DB_PATH)
    try:
        save_call(conn, summary, session.get("caller_phone", ""),
                  state.started_at, time.time(), str(json_path))
    finally:
        conn.close()
    notify_hiring_manager(summary)
    logger.info("finalised %s: %s %s/5",
                call_sid, summary["recommendation"], summary["overall_score"])
    return summary


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    call_sid: str | None = None
    try:
        while True:
            data = await websocket.receive_text()
            message = json.loads(data)
            mtype = message.get("type")

            if mtype == "setup":
                call_sid = message.get("callSid", f"call-{int(time.time())}")
                caller = message.get("from", "")
                logger.info("setup for call %s from %s", call_sid, caller)
                from .interview import load_json

                state = build_state(call_sid, caller, DATA_DIR)
                prompt = build_system_prompt(
                    load_json(DATA_DIR / "jd.json"),
                    load_json(DATA_DIR / "candidate.json"),
                    load_json(DATA_DIR / "rubric.json"),
                    load_json(DATA_DIR / "questions.json"),
                )
                agent = InterviewerAgent(
                    prompt, api_key=os.getenv("GEMINI_API_KEY") or None)
                sessions[call_sid] = {
                    "state": state,
                    "agent": agent,
                    "pending_follow_up": False,
                    "caller_phone": caller,
                    "transcript": [
                        {"role": "agent", "text": WELCOME_GREETING,
                         "t": time.time()},
                    ],
                    "summary": None,
                }

            elif mtype == "prompt":
                if not call_sid or call_sid not in sessions:
                    logger.warning("prompt for unknown call %s", call_sid)
                    continue
                session = sessions[call_sid]
                user_text = message.get("voicePrompt", "")
                reply, pending = handle_turn(
                    session["state"], user_text,
                    session["agent"], session["pending_follow_up"])
                session["pending_follow_up"] = pending
                # Attach v2 insights to the transcript so the dashboard
                # can show red-flag chips under candidate turns and an
                # adaptive-difficulty badge on follow-up turns.
                last = (session["state"].answers[-1]
                        if session["state"].answers else None)
                flags = (last.red_flags
                         if last and last.transcript == user_text.strip()
                         else [])
                session["transcript"].append(
                    {"role": "candidate", "text": user_text,
                     "t": time.time(), "flags": flags})
                session["transcript"].append(
                    {"role": "agent", "text": reply, "t": time.time(),
                     "kind": (session["state"].last_follow_up_kind
                              if pending else None)})
                await send_response(websocket, reply)
                if session["state"].is_complete:
                    finalize_call(call_sid)

            elif mtype == "interrupt":
                # Twilio stops TTS on barge-in; our next prompt turn will
                # pick up the caller's speech. Nothing to cancel: responses
                # are sent as short chunks, not one long stream.
                logger.info("interrupt on call %s", call_sid)

            elif mtype == "dtmf":
                logger.info("dtmf on call %s: %s", call_sid, message.get("dtmf"))

            else:
                logger.info("unknown message type %s on call %s", mtype, call_sid)

    except WebSocketDisconnect:
        logger.info("websocket closed for call %s", call_sid)
        if call_sid:
            finalize_call(call_sid)
            # Keep finished calls on the dashboard (status COMPLETE +
            # summary) instead of vanishing at hang-up; a new call with
            # the same SID replaces the entry.
            if not (call_sid in sessions and sessions[call_sid].get("summary")):
                sessions.pop(call_sid, None)
    except Exception as exc:  # noqa: BLE001 — log, finalise, don't hang the call
        logger.exception("websocket error on call %s: %s", call_sid, exc)
        if call_sid:
            finalize_call(call_sid)
            # Keep finished calls on the dashboard (status COMPLETE +
            # summary) instead of vanishing at hang-up; a new call with
            # the same SID replaces the entry.
            if not (call_sid in sessions and sessions[call_sid].get("summary")):
                sessions.pop(call_sid, None)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=PORT)
