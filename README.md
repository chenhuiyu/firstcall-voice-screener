# FirstCall — the AI phone screener that does the first interview

**Track 1: The Voice AI Agent — Twilio Voice AI Hackathon**

Call a number. An AI interviewer runs a structured 8-minute first-round
phone screen for an Applied AI Engineer role, asks adaptive follow-ups,
scores the candidate against a rubric, and hands the hiring manager a
scored summary — so humans only spend time on promising candidates.

> **Model note (2026-12-05):** the default model is
> **gemini-3.5-flash-lite**. `gemini-2.5-flash` returns 404 NOT_FOUND
> for new Gemini accounts ("no longer available to new users"), and the
> API itself suggests the 3.5-flash family. The switch is verified live
> — see "Verify" below. Do not switch the default back to 2.5-flash.

## The problem — and who pays

A human phone screen takes ~30 minutes of recruiter time, and most
candidates are a quick no. A startup screening 100 engineers a month
burns **~50 hours** just on first screens: scheduling, small talk, and
a different set of questions every time.

FirstCall does the first screen for pennies per call, asks the same
questions the same way every time, and returns a **Strong yes / Yes /
No** with per-dimension scores, strengths, risks, and suggested
questions for the human interviewer.

**Who pays:** startups and recruiting teams hiring engineers. What
they buy: consistent first screens, zero scheduling overhead, and a
written record for every candidate. A bad first screen costs a
recruiter half an hour; a bad hire costs months. FirstCall attacks
the cheap end of that funnel first.

## What happens on a call

1. Greets, confirms identity and consent to record/score. If the
   candidate declines recording, it continues with written notes only
   and says so — it never records without consent.
2. Asks 4 core questions in order (max 1 adaptive follow-up each):
   - an LLM product built 0-to-1 and its hardest trade-off
   - retrieval design for a 10M-item catalog
   - evals: how you know a new model version is actually better
   - a production incident and how you found the cause
   plus a closing motivation question.
3. Warm but professional, short spoken turns, no rubric or scores
   leaked aloud. Re-prompts once on one-word answers, steers back
   from off-topic questions in one sentence, handles barge-in by
   listening instead of repeating itself. Wraps up at 7 minutes,
   closes at 8.
4. At hang-up: writes `data/summaries/<callSid>.json` + `.md` and
   texts the hiring manager a one-line verdict (SMS is stubbed and
   clearly labelled when Twilio credentials are absent — a demo never
   pretends a message went out).

While the call runs, **open `/dashboard`**: live transcript with
timestamps and speaker labels, interview progress (Q1–Q4 + closing),
a call timer with an 8-minute budget bar, per-dimension score bars
updating as answers land, and the final summary card. That is what
the demo video shows on screen.

## What's new in v2

- **Live red-flag detector** (`app/insights.py`): thin (< 15 words),
  number-free, vague/filler, dodging, or self-contradicting answers
  are flagged live on the dashboard (⚠ chips under the exact turn)
  and in the summary. Follow-up answers skip the numbers check —
  they are elaborations, not primary evidence.
- **Adaptive difficulty**: a strong answer (score 5) earns a *harder*
  follow-up ("If traffic doubled tomorrow, what breaks first?");
  a weak answer (score ≤ 2) gets a *simpler rephrase*. Mid-range
  answers move straight on. The dashboard badges each follow-up
  (▲ harder / ▼ simpler).
- **Tailored next steps**: the summary ends with three questions for
  the human interviewer, aimed at the weakest dimension(s) — not
  generic advice.
- **Candidate comparison**: the dashboard shows the three eval
  personas side by side (4.8 / 3.0 / 1.4) so a viewer can see the
  rubric actually separates candidates.
- **Dashboard v2**: dark/light themes with a toggle, smooth animated
  score bars, call stats, and a comparison table. No build step.
- **Bug fixed**: in live mode, consent was only handled in the mock
  path, so the first substantive answer was swallowed and the screen
  shifted by one turn. Consent is now handled in `generate()` before
  any model call, in both modes (regression tests in
  `tests/test_agent_live.py`).

## Architecture

```
Caller ──phone──> Twilio number ──ConversationRelay──> wss://<host>/ws
                        (Twilio: Google STT + Google Chirp3-HD TTS,
                         barge-in, turn-taking)
                                                              │
                                              FastAPI (app/main.py)
                                                ├─ interview.py  flow / 8-min cap
                                                ├─ agent.py      Gemini chat + system prompt
                                                │               (gemini-3.5-flash-lite)
                                                ├─ tools.py      get JD/profile, record_answer,
                                                │               write_summary (function calls)
                                                ├─ summary.py    rubric scoring + markdown
                                                ├─ memory.py     SQLite by caller phone
                                                ├─ notify.py     SMS stub / Twilio REST
                                                ├─ dashboard.py  /dashboard + /api/live
                                                ├─ insights.py   red flags, adaptive
                                                │               follow-ups, next steps
                                                └─ evals.py      offline persona evals
                                                              │
                                              Gemini gemini-3.5-flash-lite
                                              (mock mode when no API key)
```

Voice: Google TTS voice `en-US-Chirp3-HD-Aoede` (Twilio's default
Google ConversationRelay voice), `transcriptionProvider=Google`,
`language=en-US`. Override with `TWILIO_TTS_VOICE` /
`TWILIO_TTS_PROVIDER` in `.env`. Reference:
https://www.twilio.com/docs/voice/twiml/connect/conversationrelay

Based on Twilio's official Gemini + ConversationRelay starter
(Python): FastAPI + `google-genai`,
`client.chats.create(model="gemini-3.5-flash-lite")`, TwiML
`<ConversationRelay url="wss://.../ws" welcomeGreeting="..."/>`,
WebSocket messages `setup` / `prompt` / `interrupt`. No Media
Streams, no raw audio.

## Run locally

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # fill in GEMINI_API_KEY + your ngrok host
uvicorn app.main:app --host 0.0.0.0 --port 8080
ngrok http 8080
```

Point the Twilio number at the tunnel (Voice Configuration → webhook):

```
https://<your-ngrok-host>/voice
```

## Live call — status and blocker

**Trial account: created and verified (2026-12-05).** Trial, $15.50
balance, 30 days, 100 SMS + 75 voice minutes. `TWILIO_ACCOUNT_SID`
and `TWILIO_AUTH_TOKEN` are in `.env` (gitignored, never committed).

**⛔ Blocker: the trial cannot claim a phone number.** The Buy A
Number wizard in Twilio One Console fails with: "This feature is not
available on a Trial account. Please upgrade your account to gain
access." (tried twice, US Local Voice only; the inventory page only
shows Upgrade, and Released numbers jumps to the upgrade page.) No
card was entered, no upgrade was done, no number was bought — so **no
real inbound phone call can be tested end to end yet**.

What works today is the **simulated call**: `demo/demo-call.py`
drives the real ConversationRelay WebSocket flow (`/ws`) end to end,
and `/dashboard` shows it badged **SIMULATED** with a "Simulated
demo" banner until a number is attached. It is the same code path a
real Twilio call will drive — Twilio owns STT/TTS, we own the text
loop — so the transcript, scores, flags, and summary are the
product's real behaviour, not a mock-up.

**Two paths forward (the user's decision — nothing here upgrades or
buys anything on its own):**

- **(a) Upgrade the Twilio account.** Add a card in Console →
  Billing; a US local number is ~$1/month plus usage. Per the
  Devpost Resources page, "Free trials do not include Conversation
  Relay or Agent Connect. Upgrading unlocks it and adds bonus free
  units, including voice minutes."
- **(b) Use the $25 Devpost promo code.** On
  [twilio.devpost.com/resources](https://twilio.devpost.com/resources):
  fill out the credit request form by **January 22, 2027 at 12:00 pm
  PT** (one request per entrant, allow 3 business days); codes expire
  **January 25, 2027 at 5pm PT**. Redeem in Console → Billing → Add
  more funds → Redeem promo code tab. That is the intended route to
  unlocking Conversation Relay without paying out of pocket.

**Why this matters for submission:** Devpost asks for "the phone
number used in your project so judges can dial in, or a hosted
trigger/link to initiate an outbound call". Until a number exists,
testing access is the hosted simulated demo — the dashboard plus
`demo/demo-call.py` — not a dial-in number. Say so plainly in the
submission rather than inventing a number.

**ConversationRelay needs no Console wizard.** This app is
**code/TwiML-driven**: the number's webhook points at `/voice` and
the TwiML connects the call to `wss://<host>/ws`. There is no
onboarding wizard for it on the trial (One Console Limited) account,
and none is needed — do not change the TwiML approach. Fill
`TWILIO_PHONE_NUMBER` in `.env` once a number is claimed.

Then dial the Twilio number from your phone and open
`http://localhost:8080/dashboard` to watch the screen live.
Health check: `GET /health`. Latest summary: `GET /summary/<callSid>`.

Swap in a real hiring loop by replacing the JSON files in `data/`:
`jd.json`, `candidate.json` (mock only — **never commit real candidate
PII**), `rubric.json`, `questions.json`. Language is English by
default; to run a screen in another language, translate the system
prompt in `app/agent.py` and the questions in `data/questions.json`.

Without `GEMINI_API_KEY` the server runs in mock mode: the
deterministic interview flow in `app/interview.py` drives the call, so
the full screen works offline for testing.

## Deploy (one command, Fly.io)

```bash
fly launch --no-deploy          # first time only; app name: firstcall
fly secrets set GEMINI_API_KEY=... TWILIO_ACCOUNT_SID=... \
  TWILIO_AUTH_TOKEN=... TWILIO_PHONE_NUMBER=... \
  PUBLIC_WS_URL=<your-fly-host>   # e.g. firstcall.fly.dev
fly deploy
```

Then point the Twilio number's voice webhook at
`https://<your-fly-host>/voice`. The Dockerfile is a plain
`python:3.12-slim` image; `fly.toml` wires `/health` as the health
check and keeps one machine running (ConversationRelay holds a
persistent WebSocket for the whole call, so this is not a serverless
workload — do not deploy it to a scale-to-zero platform). `wss://`
works out of the box behind Fly's TLS.

## Evals — do the scores mean anything?

Yes, and they're checked in: see [EVALS.md](EVALS.md).
`python -m app.evals` screens three fictional personas through the
same flow — strong **4.8/5 Strong yes**, average **3.0/5 Yes**, weak
**1.4/5 No**. What separates them is numbers and trade-offs in every
answer, not vocabulary. The evals also caught two real bugs before
demo day (a mis-mapped closing question; a Gemini client lifecycle bug
that silently degraded live mode to mock flow).

## Tests

```bash
python3 -m pytest tests/ -q        # 38 tests: flow, rubric, dashboard, evals, live-agent internals, insights
python3 -m py_compile app/*.py
python -m app.evals                 # 3/3 calibration OK
```

## Demo

See [DEMO_SCRIPT.md](DEMO_SCRIPT.md) — the exact 90-second call
excerpt plus the full < 3 min video shot list (phone call + dashboard
on screen). Devpost draft text: [SUBMISSION.md](SUBMISSION.md).

`demo/` holds the assets that work without a live number yet:
`demo-call.py` (drives a full strong-persona screen through the real
`/ws` flow and writes `strong-call-transcript.md` — 4.5/5 Strong yes,
all four harder follow-ups), the narrated 90-second shot list, a
screenshot guide, and `generate_video.py`, which builds the slideshow
draft video `demo/firstcall-demo-draft.mp4` (~1:24, 1280×720, gTTS
narration). The draft is a pacing check, **not** the submission video:
re-shoot it with a real Twilio call before uploading to YouTube.

## Devpost submission checklist

- [ ] Working voice agent on Twilio (ConversationRelay) — this repo
- [ ] Text description — SUBMISSION.md / this README
- [ ] Public code repo with open-source license — MIT, see LICENSE
- [ ] Demo video < 3 min, public on YouTube, showing a live call end to end
- [ ] Submit on Devpost before **Mon 2027-01-25 17:00 PT / Tue 2027-01-26 09:00 SGT**
- [ ] Twilio $25 promo code: request by 2027-01-22 (one per registered entrant)
