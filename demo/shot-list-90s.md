# FirstCall — 90-second demo video, narrated shot list

Target: under 3:00 for the Devpost submission (this cut runs ~1:40).
Status: `demo/firstcall-demo-draft.mp4` is a **slideshow draft** — real
dashboard-style slides with real gTTS narration of the script below.
It is NOT a recording of a live phone call. The final video must be
re-shot with a real Twilio call (steps in `screenshot-guide.md` and
`DEMO_SCRIPT.md`); use this draft to check pacing, wording, and the
story arc, not as the submission itself.

Until a Twilio number exists (trial accounts cannot claim one — see
`../README.md` → "Live call"), the demoable artefact is the simulated
call: `demo-call.py` through the real `/ws` flow, watched on
`/dashboard`, which badges it SIMULATED. The narration in the draft
never claims "this is a live call".

Narration is the voiceover; on-screen text is in bold. Timings are from
the draft render — narration speed may shift them by a few seconds.

## 0:00–0:10 — Title card
**On screen:** "FirstCall — the AI phone screener" / "Twilio Voice AI
Hackathon · Track 1" / "ConversationRelay + Gemini"

> "Hiring engineers means thirty-minute phone screens, and most of them
> end in a quick no. FirstCall does the first screen in eight minutes,
> by phone."

## 0:10–0:30 — The call starts
**On screen:** transcript lines appearing — greeting, consent, Q1:
"Walk me through an LLM product you built from zero to one."

> "A candidate dials in. FirstCall confirms the time, confirms
> recording, and asks the first question: walk me through an LLM product
> you built from zero to one."

## 0:30–0:48 — Adaptive follow-up
**On screen:** the strong Q1 answer, then the badge "▲ Harder
follow-up" and the harder question: "If traffic doubled tomorrow, what
breaks first?"

> "A strong answer earns a harder follow-up. A thin answer gets a
> simpler rephrase instead. The screen adapts while the call is still
> happening — it never just reads a script."

## 0:48–1:05 — Red flags, live
**On screen:** a weak answer with flag chips — "Vague / filler
language", "No numbers", "Dodged the question".

> "Thin, vague, or dodging answers are flagged live on the dashboard,
> with the exact transcript that triggered them. Nothing is a black box
> — the hiring manager sees why."

## 1:05–1:22 — Scores and summary
**On screen:** score bars filling to 4.5 out of 5, then the summary
card: "4.5/5 — Strong yes", strengths, risks, and three next-step
questions for the human interviewer.

> "At hang-up, the hiring manager gets a scored summary — four rubric
> dimensions, strengths, risks, and three questions to ask next,
> aimed at the weakest dimension."

## 1:22–1:38 — It actually separates candidates
**On screen:** comparison table — Maya Rao 4.8 Strong yes, Jordan Lee
3.0 Yes, Sam Patel 1.4 No.

> "And it separates candidates. On the same five questions, the strong
> persona scores 4.8, the average 3.0, the weak 1.4. The rubric is
> calibrated, not vibes."

## 1:38–1:50 — Outro
**On screen:** repo URL, "Track 1 — Twilio Voice AI Hackathon",
"ConversationRelay + Gemini".

> "FirstCall. The first screen, done by phone — so humans only spend
> time on the candidates worth meeting."

## Final-video checklist (replaces the draft)
- [ ] Real Twilio call, recorded in a quiet room, speakerphone off
- [ ] Screen-record `/dashboard` at 1080p while the call runs
- [ ] Show one real harder follow-up and one real flag on screen
- [ ] End on the real summary card + evals table
- [ ] Export < 3:00, upload to YouTube (public/unlisted per Devpost),
      link it in the submission
