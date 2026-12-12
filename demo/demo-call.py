"""Reproducible demo call: drive the real /ws flow with the strong
persona (Maya Rao, fictional) over a TestClient WebSocket, no Twilio
number needed.

The strong answers score 5 on the heuristic, so every core question
earns the *harder* follow-up — the transcript below is exactly what the
dashboard shows during the demo video, including the adaptive
follow-ups and the (empty) red-flag list.

Runs in MOCK mode on purpose (deterministic, no API cost): the
WebSocket protocol carries speech, not scores, so after each turn the
driver applies the human rubric scores from data/personas.json
in-process — the same scores app/evals.py uses. Follow-up answers are
scored 4 by the same human rubric. The transcript itself is 100% the
real /ws flow; only the scores are human-assigned, and the file says so.

Run:  python demo/demo-call.py
Writes: demo/strong-call-transcript.md + demo/strong-call-summary.json
(the live summary is also saved under data/summaries/, gitignored).
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

# Mock mode: deterministic demo, no API key needed. Must be set before
# app.main is imported (it load_dotenv()s at import and does not
# override variables already in the environment).
os.environ["GEMINI_API_KEY"] = ""

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient

from app import main as main_module
from app.interview import load_json

BASE = Path(__file__).resolve().parent.parent
DATA = BASE / "data"
DEMO = BASE / "demo"
CALL_SID = "demo-strong-001"

# Scripted lines, in call order. Strong core answers trigger the harder
# follow-up (estimate 5), so each core answer is followed by a strong
# follow-up answer in this queue.
PERSONA = load_json(DATA / "personas.json")["personas"][0]
CORE = {a["question_id"]: a["transcript"] for a in PERSONA["answers"]}
CORE_SCORES = {a["question_id"]: a["score_draft"]
               for a in PERSONA["answers"]}
FOLLOW_UP_SCORE = 4  # human rubric score for the strong follow-ups
FOLLOW_UP_ANSWERS = {
    "q1_build_0_to_1": ("If traffic doubled, the ANN index would saturate "
                        "first — p99 recall would drop before latency, "
                        "because we would fan out to more shards. I would "
                        "sacrifice the cross-encoder on the tail and keep it "
                        "only for the top fifty, and pre-warm the cache for "
                        "the top queries."),
    "q2_retrieval": ("For misspellings and new languages I would add a "
                     "character-level fallback and a multilingual embedding. "
                     "For cold-start items with no clicks I would rank on "
                     "catalog text and attributes first, then bootstrap from "
                     "similar items."),
    "q3_evals": ("I would trust the holdout — live users are ground truth. "
                 "The first slice I would dig into is the one that "
                 "regressed most in the golden set, then I would check "
                 "whether the prompt change hit long descriptions."),
    "q4_production": ("If the rollback itself had failed I would freeze the "
                      "rollout, route traffic to the previous model version "
                      "through the feature flag, and page the on-call — the "
                      "flag is the real safety net, not the rollback."),
}
LINES = [
    "Yes, now is good, go ahead.",
    CORE["q1_build_0_to_1"],
    FOLLOW_UP_ANSWERS["q1_build_0_to_1"],
    CORE["q2_retrieval"],
    FOLLOW_UP_ANSWERS["q2_retrieval"],
    CORE["q3_evals"],
    FOLLOW_UP_ANSWERS["q3_evals"],
    CORE["q4_production"],
    FOLLOW_UP_ANSWERS["q4_production"],
    CORE["q5_motivation"],
]


def recv_reply(ws) -> str:
    """Read chunked text tokens until last=True; return the full reply."""
    parts = []
    while True:
        msg = json.loads(ws.receive_text())
        if msg.get("type") == "text":
            parts.append(msg.get("token", ""))
            if msg.get("last"):
                return "".join(parts).strip()


def main() -> None:
    client = TestClient(main_module.app)
    with client.websocket_connect("/ws") as ws:
        ws.send_text(json.dumps({
            "type": "setup", "callSid": CALL_SID,
            "from": "+65 8000 0000", "to": "+65 9000 0001",
        }))
        time.sleep(0.1)
        for line in LINES:
            ws.send_text(json.dumps({"type": "prompt", "voicePrompt": line}))
            reply = recv_reply(ws)
            print(f"AGENT: {reply[:120]}")
            # Human rubric score for the answer just recorded (the WS
            # protocol carries speech, not scores — see file header).
            state = main_module.sessions[CALL_SID]["state"]
            if state.answers and state.answers[-1].transcript == line.strip():
                ans = state.answers[-1]
                if ans.was_follow_up:
                    ans.score_draft = FOLLOW_UP_SCORE
                else:
                    qid = ans.question_id.split(":")[0]
                    ans.score_draft = CORE_SCORES.get(qid)
    session = main_module.sessions[CALL_SID]
    state = session["state"]
    summary = session["summary"]
    assert summary is not None, "call did not finalise a summary"
    assert summary["recommendation"] == "Strong yes", summary
    assert state.follow_up_kinds, "expected adaptive follow-ups"
    print(f"follow-ups: {state.follow_up_kinds}")
    print(f"overall: {summary['overall_score']}/5 "
          f"{summary['recommendation']}")

    # --- transcript markdown (real turns from this run) ---
    lines = [
        "# FirstCall demo call — strong persona (Maya Rao, fictional)",
        "",
        "Driven end to end through the real `/ws` ConversationRelay flow "
        "(`demo/demo-call.py`), mock mode, no Twilio number. Timestamps are "
        "compressed — the real screen runs about 8 minutes; this transcript "
        "is the content of the call, not a wall-clock recording.",
        "",
        f"Call: `{CALL_SID}` · Overall: **{summary['overall_score']}/5 — "
        f"{summary['recommendation']}** · Red flags: "
        f"{len(summary['red_flags'])} · Follow-ups: "
        + ", ".join(f"{q}={k}" for q, k in state.follow_up_kinds.items()),
        "",
    ]
    for m in session["transcript"]:
        who = "**FirstCall**" if m["role"] == "agent" else "**Candidate**"
        extra = ""
        if m.get("kind"):
            extra = f" _[{m['kind']} follow-up]_"
        if m.get("flags"):
            extra += " " + " ".join(
                f"`⚠ {f['label']}`" for f in m["flags"])
        lines.append(f"{who}:{extra} {m['text']}")
        lines.append("")
    lines += ["## Summary", "",
              f"Overall: {summary['overall_score']}/5 — "
              f"**{summary['recommendation']}**", ""]
    for dim in summary["dimension_scores"].values():
        lines.append(f"- {dim['name']}: {dim['score']}/5")
    lines += ["", "## Next steps for the human interviewer", ""]
    for q in summary["next_step_questions"]:
        lines.append(f"- [{q['dimension_name']}] {q['question']}")
    DEMO.mkdir(exist_ok=True)
    (DEMO / "strong-call-transcript.md").write_text(
        "\n".join(lines), encoding="utf-8")
    (DEMO / "strong-call-summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8")
    print("wrote demo/strong-call-transcript.md "
          "and demo/strong-call-summary.json")


if __name__ == "__main__":
    main()
