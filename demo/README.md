# Demo assets

## Simulated demo — first-class, honestly labelled

Everything here works **without a live Twilio number**, because the
trial account cannot claim one (see `../README.md` → "Live call" for
the blocker and the two paths forward). The simulated demo is not a
fallback afterthought: `demo-call.py` drives the **real**
ConversationRelay WebSocket flow (`/ws`) end to end, and the dashboard
badges such calls **SIMULATED** and shows a "Simulated demo" banner
until a Twilio number is attached. It is the same code path a real
Twilio call will drive — Twilio owns STT/TTS, we own the text loop —
so the transcript, scores, flags, and summary in the demo are the
product's real behaviour, not a mock-up.

The final submission video must still be re-shot with a real call
once a number exists — see `shot-list-90s.md` for the checklist.

## Files

| File | What it is | Real or staged? |
|---|---|---|
| `demo-call.py` | Drives the real `/ws` flow with the strong persona (mock mode) | Real flow, scripted lines, human rubric scores from `data/personas.json` |
| `strong-call-transcript.md` | Full transcript produced by `demo-call.py` | Real output of that run |
| `strong-call-summary.json` | The summary that run produced (4.5/5 Strong yes) | Real output of that run |
| `shot-list-90s.md` | Narrated shot list for the <3 min video | Script for the real shoot |
| `screenshot-guide.md` | How to capture the dashboard shots reproducibly | Instructions |
| `generate_video.py` | Builds the slideshow draft video with gTTS narration | Tooling (needs `gtts` + `pillow`, demo-only deps, not in `requirements.txt`) |
| `firstcall-demo-draft.mp4` | Slideshow draft video (~1:40) | **Draft**: real slides + real narration, NOT a live-call recording |

## Honest labelling

The draft video is a pacing/wording check. It does not pretend to be
a phone call: every slide says what it is, and the narration never
claims "this is a live call". The Devpost submission must link a video
of a real Twilio call (see `../DEMO_SCRIPT.md`).
