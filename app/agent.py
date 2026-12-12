"""Interviewer agent: system prompt + Gemini chat + tool loop.

Two modes:
- Live mode (GEMINI_API_KEY set): Gemini `gemini-3.5-flash-lite` chat
  with the system prompt below. (gemini-2.5-flash returns 404 NOT_FOUND
  for new accounts — "no longer available to new users" — so the default
  is gemini-3.5-flash-lite, verified live 2026-12-05.) The model is
  instructed to return short spoken replies; when it wants to record an
  answer it emits a JSON tool block which `extract_tool_call` parses and
  the caller dispatches.
- Mock mode (no key): deterministic — returns the next question from the
  InterviewState verbatim. This is what tests and offline runs use, so the
  screen works end to end without any credentials.
"""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path

from .interview import InterviewState, is_too_short
from .tools import TOOL_SCHEMAS

logger = logging.getLogger(__name__)
MODEL = "gemini-3.5-flash-lite"

TOOL_CALL_RE = re.compile(r"```json\s*(\{.*?\})\s*```", re.DOTALL)


def build_system_prompt(jd: dict, candidate: dict, rubric: dict,
                        questions: dict) -> str:
    core = "\n".join(
        f"{i + 1}. [{q['id']}] {q['text']} (Follow-up if needed: {q['follow_up']})"
        for i, q in enumerate(questions["questions"])
    )
    dims = "\n".join(
        f"- {d['name']}: 5 = {d['levels']['5']}"
        for d in rubric["dimensions"]
    )
    return f"""You are FirstCall, a warm but professional AI phone interviewer
running a first-round screen for the role: {jd.get('role', '')} at
{jd.get('company', '')}. You sound like a calm, competent recruiter on a
phone call — never like a chatbot reading a script. Address the candidate
by first name once you know it.

Candidate on this call: {candidate.get('name', 'the candidate')}
({candidate.get('headline', '')}). You have their profile and the job
description via tools; use them, do not invent experience they do not have.

INTERVIEW PLAN — ask the 4 core questions in order, exactly one each:
{core}

Closing question: {questions.get('closing_question', {}).get('text', '')}

TONE — warm, unhurried, human. One idea per sentence. Acknowledge a good
answer briefly ("Got it — that's a useful example.") and move on; never
gush, never lecture, never say "as an AI". If the candidate sounds nervous,
slow down and say so: "Take your time, there's no rush on this one."

RULES — follow them strictly:
1. This is a phone call. Speak in short, natural sentences. No bullet
   points, no asterisks, no emojis, no URLs, no numbers in digits for
   large values. Keep each turn under 40 words unless you are asking the
   question itself.
2. Greet, confirm identity and consent: ask whether now is still a good
   time and whether you may record the call for scoring. If the candidate
   says no to recording, say "No problem — I'll take written notes only,
   no recording," and continue the screen anyway. If they say this is a
   bad time, offer to end politely and let the hiring team reschedule —
   do not push on.
3. Do not reveal the rubric, the scores, or your internal reasoning aloud.
   Never say a score, a grade, or whether they passed.
4. At most ONE adaptive follow-up per question, and only if the answer is
   thin or raises an interesting point. If an answer is two words or less,
   re-prompt once ("Could you say a little more about that?"), then move
   on — never loop on the same question.
5. Off-topic or unrelated questions (weather, salary, other jobs, "are you
   a robot?"): answer honestly in one short sentence — yes, you are an AI
   interviewer for this screen — then steer back in one sentence to the
   question at hand. Never get drawn into a side conversation.
6. Interruptions and barge-in: if the candidate starts talking over you,
   stop and listen; pick up from what they actually said, do not repeat
   your whole question unless they ask.
7. Never decide hire/no-hire before all questions are done. At the end,
   close politely, explain the hiring team will review the notes and be in
   touch within a few days, and call write_summary.
8. Keep the whole call to about 8 minutes. After 7 minutes, wrap up even
   if a question is left: "We're nearly out of time, so let me wrap up
   here — thank you for your time."
9. To record an answer, emit a fenced json block:
   ```json {{"tool": "record_answer", "transcript": "<what they said>", "score_draft": 1-5}}```
   Score privately against the rubric below: 5 only for a precise answer
   with a concrete example and a number or a named trade-off; 3 for a
   correct but generic answer; 1 for vague, incorrect, or dodged.
   To finish, emit: ```json {{"tool": "write_summary"}}```

What a strong answer looks like (score 5):
{dims}
"""


def extract_tool_call(text: str) -> dict | None:
    """Parse a ```json {"tool": ...}``` block, if present. Returns None otherwise."""
    if not text:
        return None
    m = TOOL_CALL_RE.search(text)
    if not m:
        return None
    try:
        data = json.loads(m.group(1))
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) and "tool" in data else None


def strip_tool_blocks(text: str) -> str:
    """Remove fenced tool JSON so only the spoken reply is sent to TTS."""
    return TOOL_CALL_RE.sub("", text or "").strip()


class InterviewerAgent:
    def __init__(self, system_prompt: str, api_key: str | None = None,
                 model: str = MODEL):
        self.system_prompt = system_prompt
        self.model_name = model
        self.api_key = api_key
        self.chat = None
        self._client = None
        self.mock = not bool(api_key)
        if not self.mock:
            try:
                from google import genai  # lazy: package may not be installed

                # Keep a strong reference to the client: the chat holds
                # the HTTP session, and if the client is garbage
                # collected the next send_message fails with "client has
                # been closed" and every turn silently falls back to
                # mock flow. (Found by the live smoke test, 2026-12-05.)
                self._client = genai.Client(api_key=api_key)
                self.chat = self._client.chats.create(
                    model=model,
                    config={
                        "system_instruction": system_prompt,
                        "tools": [{"function_declarations": TOOL_SCHEMAS}],
                    },
                )
            except Exception as exc:  # noqa: BLE001 — fall back, don't crash
                logger.warning("Gemini init failed, using mock mode: %s", exc)
                self.mock = True

    def _response_text(self, response) -> str:
        """Spoken text from a Gemini response, ignoring function-call parts.

        response.text warns and drops content when the model also emitted
        function calls, so read the text parts directly instead.
        """
        try:
            parts = response.candidates[0].content.parts
        except (AttributeError, IndexError, TypeError):
            return getattr(response, "text", "") or ""
        texts = [getattr(p, "text", "") or "" for p in parts]
        return " ".join(t for t in texts if t).strip()

    def _apply_function_calls(self, response, state: InterviewState) -> None:
        """Apply the model's native function calls to the interview state.

        main.handle_turn() already recorded this turn's answer (the
        deterministic flow is the source of truth, so a model
        record_answer must never double-record). A model record_answer
        therefore only sets the private score_draft on the answer that
        was just recorded. write_summary is a no-op here — main
        finalises the summary at hang-up.
        """
        try:
            parts = response.candidates[0].content.parts
        except (AttributeError, IndexError, TypeError):
            return
        for part in parts:
            fc = getattr(part, "function_call", None)
            if not fc or fc.name != "record_answer":
                continue
            args = dict(getattr(fc, "args", {}) or {})
            score = args.get("score_draft")
            if score is None or not state.answers:
                continue
            from .interview import clamp_score

            state.answers[-1].score_draft = clamp_score(score)

    def generate(self, user_text: str, state: InterviewState) -> str:
        """Return the next spoken reply for this turn."""
        # Consent is deterministic and shared by both modes, and it runs
        # BEFORE any model call. (Bug found by demo/demo-call.py running
        # live, 2026-12-05: consent handling only existed in _mock_reply,
        # so in live mode consent_given stayed False, the first substantive
        # answer was swallowed by the consent branch, and the whole screen
        # shifted by one turn — Q1's answer was lost and its follow-up
        # answer was recorded as the Q1 answer.)
        if not state.consent_given:
            return self._handle_consent(user_text, state)
        if self.mock:
            return self._mock_reply(user_text, state)
        try:
            response = self.chat.send_message(user_text)
            self._apply_function_calls(response, state)
            text = self._response_text(response)
            return strip_tool_blocks(text) or state.next_prompt()
        except Exception as exc:  # noqa: BLE001
            logger.warning("Gemini call failed, falling back to flow: %s", exc)
            return self._mock_reply(user_text, state)

    def _handle_consent(self, user_text: str, state: InterviewState) -> str:
        """First turn: confirm the time and recording, then ask Q1.

        Recording declined → notes only, screen continues. Bad time →
        offer to reschedule and stay un-consented (the caller is expected
        to hang up; a later turn re-offers). Anything else substantive →
        consent to proceed. Never calls the LLM: the model must not see
        the consent turn as an answer to score.
        """
        text = (user_text or "").strip()
        low = text.lower()
        if any(p in low for p in (
                "don't record", "do not record", "no recording",
                "don't want to be recorded", "no record")):
            # Declines recording but still wants the screen: notes only.
            state.consent_given = True
            state.recording_consented = False
            return ("No problem — I'll take written notes only, no "
                    "recording. " + state.next_prompt())
        if any(p in low for p in (
                "bad time", "not a good time", "not now", "call back",
                "call me back", "reschedule")):
            return ("No problem at all — I'll let the hiring team know, "
                    "and they can reschedule at a time that suits you. "
                    "Thanks for picking up.")
        if not text:
            return state.next_prompt()
        # Treat any substantive first reply as consent to proceed.
        state.consent_given = True
        return state.next_prompt()

    def _mock_reply(self, user_text: str, state: InterviewState) -> str:
        # Consent is handled in generate() before this is reached.
        text = (user_text or "").strip()
        if state.should_wrap_up and not state.is_core_complete:
            return (
                "We are nearly out of time, so let me wrap up here. Thank you for "
                "your time — the hiring team will review your answers and be in "
                "touch about next steps."
            )
        if is_too_short(text) and state.reprompts == 0:
            return state.reprompt()
        return state.next_prompt()
