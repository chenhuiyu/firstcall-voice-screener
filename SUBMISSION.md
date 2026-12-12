# FirstCall — Devpost submission draft

Copy-paste starting point for the Devpost project page. Keep it under
Devpost's limits and swap in the real YouTube link + repo URL at submit
time. The < 3 min demo video shot list is in DEMO_SCRIPT.md.

## Title

FirstCall — the AI phone screener that does the first interview

## Tagline

An AI interviewer that calls your candidate, runs a structured
8-minute first screen, and hands the hiring manager a scored summary.

## Description

**The problem.** A human phone screen takes ~30 minutes of recruiter
time, and most candidates are a quick no. A startup screening 100
engineers a month burns ~50 hours just on first screens — scheduling,
small talk, and inconsistent questions included.

**What FirstCall does.** You give it a job description and a candidate
profile. It calls the candidate on a real phone number and runs a
structured 8-minute screen: 4 core questions (an LLM product built
0-to-1, retrieval for a 10M-item catalog, evals before shipping, a
production incident) plus a closing motivation question, with at most
one adaptive follow-up per question — a strong answer earns a harder
follow-up, a weak answer a simpler rephrase. It handles interruptions,
re-prompts once on one-word answers, wraps up at 7 minutes, and never
reveals scores on the call. Thin, vague, or dodging answers are
flagged live on the dashboard with the exact transcript that
triggered them. At hang-up it writes a scored summary —
per-dimension scores (technical depth, problem-solving, communication,
motivation), overall recommendation (Strong yes / Yes / No),
strengths, risks, red flags, and three next-step questions for the
human interviewer aimed at the weakest dimension — and texts it to
the hiring manager.

**How it's built.** Twilio ConversationRelay owns the voice layer
(STT, TTS, barge-in); our Python + FastAPI server only handles text
over a WebSocket. Gemini (gemini-3.5-flash-lite) drives the
conversation with function calling (`record_answer`, `write_summary`).
A live dashboard at `/dashboard` shows the transcript (with
timestamps and red-flag chips), interview progress, score bars
updating as answers land, a candidate-comparison table, and the final
summary. The interview flow is a deterministic state machine, so the
screen always asks the same questions in the same order — the LLM
phrases them, it never decides the structure. ConversationRelay is
driven entirely by code/TwiML in this repo — no Console onboarding
wizard is needed, including on a Twilio trial account.

**Why trust the scores?** Evals in the repo (`EVALS.md`,
`python -m app.evals`) screen three fictional personas through the
same flow: strong 4.8/5 Strong yes, average 3.0/5 Yes, weak 1.4/5 No.
What separates them is numbers and trade-offs in every answer, not
vocabulary — and the evals caught two real bugs (a mis-mapped closing
question, a Gemini client lifecycle bug) before demo day.

**Who pays.** Startups and recruiting teams hiring engineers. What
they buy: consistent first screens at pennies per call, no scheduling
overhead, and a written record for every candidate.

## How we used Twilio

ConversationRelay (Voice): the Twilio number answers, Twilio handles
speech-to-text (Google), text-to-speech (Google Chirp3-HD voice
`en-US-Chirp3-HD-Aoede`), interruptions, and turn-taking; our
WebSocket server at `/ws` exchanges text with Gemini. Programmable
Messaging: the finished summary is SMS'd to the hiring manager
(`app/notify.py` — stubbed and clearly labelled when credentials are
absent, so a demo never pretends a message went out).

## Tracks

Track 1: The Voice AI Agent.

## Built with

Python, FastAPI, Twilio ConversationRelay, Gemini
(gemini-3.5-flash-lite), SQLite, Docker, Fly.io.

## Live call status (as of 2026-12-05)

Trial account created and verified; Account SID and Auth Token are in
the gitignored `.env`. **Blocker: the trial cannot claim a phone
number** — the Buy A Number wizard errors "This feature is not
available on a Trial account. Please upgrade your account to gain
access." (tried twice, US Local Voice only). No card entered, no
upgrade, no number bought, so no real inbound call can be tested yet.

Two paths forward (owner's decision): (a) upgrade the Twilio account
(add a card; a US local number is ~$1/month + usage) — per the
Devpost Resources page, "Free trials do not include Conversation
Relay or Agent Connect. Upgrading unlocks it"; (b) the $25 Devpost
promo code — request via the credit request form on
twilio.devpost.com/resources by **2027-01-22 12:00 pm PT** (one per
entrant, allow 3 business days; codes expire 2027-01-25 5pm PT),
then redeem in Console → Billing → Add more funds → Redeem promo
code. Once either path lands a number, fill `TWILIO_PHONE_NUMBER`
in `.env` and point the number's voice webhook at `/voice`.

## Try it out

Until a number exists, the demo is the **simulated call**: run
`python demo/demo-call.py` (real ConversationRelay `/ws` flow, strong
persona) and watch `/dashboard` — it is badged SIMULATED with a
banner until a Twilio number is attached. Or run it locally:
`pip install -r requirements.txt` + `uvicorn app.main:app` +
`ngrok http 8080`, point the Twilio number's voice webhook at
`https://<host>/voice`.

## Submission checklist

- [ ] Public GitHub repo, MIT license, no secrets, no real candidate PII
- [ ] Demo video < 3 min, public on YouTube (shot list: DEMO_SCRIPT.md)
- [ ] Submit before Mon 2027-01-25 17:00 PT / Tue 2027-01-26 09:00 SGT
- [ ] Twilio $25 promo code requested by 2027-01-22
- [ ] Phone number for judges to dial in, or a hosted trigger/link
      for an outbound call (BLOCKED on trial — see "Live call status")
