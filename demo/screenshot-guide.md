# Dashboard screenshots — reproducible, no Twilio number needed

These shots are the visual backbone of the demo video and the Devpost
page. Every one can be captured from the mock flow; the final video
should re-capture shots 2–4 during a real Twilio call.

## Setup

```bash
cd ~/workspace/twilio-voice-hackathon/firstcall
source .venv/bin/activate
python demo/demo-call.py        # drives a full strong-persona screen
uvicorn app.main:app --port 8080
# open http://localhost:8080/dashboard in a 1280x800 browser window
```

`demo-call.py` leaves the finished call on the dashboard (status
COMPLETE, summary card visible) and the summary in
`data/summaries/demo-strong-001.json`. For a *live* mid-call shot,
start the server first, then run the demo call against it with a
WebSocket client while the dashboard is open — or screen-record while
replaying `demo-call.py` slowly.

## Shots

1. **Title / empty state** — dashboard before any call: "NO ACTIVE
   CALL", empty transcript, comparison table visible. Shows the product
   before the action starts.
2. **Mid-call, Q1 + harder follow-up** — transcript with the Q1 answer,
   the "▲ Harder follow-up" badge, score bars partially filled, timer
   running, Q1/Q2 steps lit. The money shot for the video's 0:30 mark.
3. **Red flags** — run the weak persona instead (`python -m app.evals`
   only writes summaries; for a live weak call, drive `/ws` with the
   weak persona's answers from `data/personas.json`): flag chips under
   the candidate's turns and the Red flags card populated.
4. **Summary card** — after hang-up: "4.5/5 — Strong yes", dimension
   scores, strengths/risks, and the three next-step questions.
5. **Comparison** — the evals table (4.8 / 3.0 / 1.4) at the bottom of
   the dashboard; also in `EVALS.md` for the Devpost write-up.

## Capture tips
- Browser window 1280×800, dark theme (default) — the video uses it.
- Hide bookmarks/devtools; the dashboard has no chrome of its own.
- For the video, screen-record at 1080p; stills are fine for Devpost.
