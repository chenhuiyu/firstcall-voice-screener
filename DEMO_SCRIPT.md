# FirstCall demo — 90-second call excerpt + < 3 min video shot list

Candidate is the mock profile in `data/candidate.json` (Alex Tan, fictional).
Interviewer is FirstCall on a Twilio number. Record the real call for the
< 3 min YouTube demo; the script below is what to show, not a fake transcript.

## Video shot list (under 3:00 total — record the dashboard, not just audio)

| Time | Shot | What the viewer sees |
|---|---|---|
| 0:00–0:10 | Title card + phone dialling | "FirstCall — the AI phone screener", the Twilio number being dialled |
| 0:10–0:45 | Live call, split screen | Phone on one side, `/dashboard` on the other: transcript appearing line by line, Q1 step highlighted, timer running |
| 0:45–1:20 | Adaptive follow-up | Candidate gives a thin answer; FirstCall asks one sharp follow-up; score bar for Technical depth moves |
| 1:20–2:00 | Fast-forward montage | Captions "Q2 retrieval · Q3 evals · Q4 production incident" over dashboard progress steps lighting up |
| 2:00–2:30 | Hang-up → summary | Dashboard flips to the final card: overall score, recommendation, strengths/risks |
| 2:30–2:50 | Hiring-manager view | The SMS verdict + the markdown summary file, then the evals table (4.8 / 3.0 / 1.4) |
| 2:50–3:00 | Outro | Repo URL, "Track 1 — Twilio Voice AI Hackathon" |

Keep the phone audio clean: record in a quiet room, speakerphone off,
and screen-record the dashboard at 1080p so the score bars are legible.

## 0:00 — Greeting + consent

**FirstCall:** Hi, this is FirstCall, the AI interviewer for the Applied AI
Engineer role. This is an eight minute first screen, and I will take notes
so the hiring team can review it. Is now still a good time, and may I record
this call for scoring?

**Candidate:** Yes, now is good, go ahead.

## 0:15 — Q1: LLM product 0-to-1

**FirstCall:** Walk me through an LLM product you built from zero to one.
What was the hardest trade-off you made?

**Candidate:** I built a product search assistant at ShopLane from zero to
one, owning retrieval and ranking and offline evals. The hardest trade-off
was latency versus recall — a bigger re-ranker was more accurate but too
slow for the search box.

## 0:45 — One adaptive follow-up

**FirstCall:** What did you measure to know that trade-off was the right
call, and what would you change if you rebuilt it today?

**Candidate:** We measured recall at ten and p95 latency on a labelled set
every week. The re-ranker won on recall but missed our latency budget, so we
shipped a smaller model and cached frequent queries. Today I would add a
live holdout from day one.

## 1:10 — Closing (after Q2–Q4, cut in the video with a caption)

**FirstCall:** Thank you, that covers everything. The hiring team will
review your answers and be in touch about next steps within a few days.

## What the hiring manager sees (show on screen, ~15 s)

`data/summaries/<callSid>.md` — generated at hang-up:

- Overall: 4.0/5 — **Strong yes**
- Technical depth: 4.0/5 · Problem-solving: 4.0/5 · Communication: 4.0/5 · Motivation / role fit: 4.0/5
- Strengths: Technical depth, Problem-solving
- Risks: none flagged below 3
- Suggested next step: probe the lowest-scoring dimension live with a
  system-design exercise.

## Full call (for the written Devpost description)

The full 8-minute screen asks Q2 (retrieval for a 10M-item catalog), Q3
(evals before shipping a new model version), and Q4 (a production incident)
in the same pattern, then the closing motivation question. The demo video
shows Q1 + follow-up + closing + the summary — the rest is in the repo.
