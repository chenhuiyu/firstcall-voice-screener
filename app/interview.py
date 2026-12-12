"""Interview state machine.

Pure Python, no LLM calls: this is what the tests exercise and what the
mock (no-API-key) mode uses to drive the call. The LLM's job is to phrase
the next turn naturally and draft a score; the flow itself is deterministic
so the screen always asks the 4 core questions in order, at most one
adaptive follow-up each, and closes inside the 8-minute budget.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path

TIME_BUDGET_SECONDS = 8 * 60
WRAP_UP_AT_SECONDS = 7 * 60


def load_json(path: Path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


@dataclass
class Answer:
    question_id: str
    transcript: str
    score_draft: int | None = None
    was_follow_up: bool = False
    # v2 insights, attached by main.handle_turn() after recording:
    # heuristic 1-5 estimate (used to pick follow-up difficulty) and the
    # red flags detect_red_flags() raised on this answer.
    estimated_score: int | None = None
    red_flags: list = field(default_factory=list)


@dataclass
class InterviewState:
    """One call's interview progress."""

    call_sid: str
    caller_phone: str = ""
    candidate_id: str = "mock-001"
    # Full profile + JD, used by the red-flag contradiction check.
    candidate: dict = field(default_factory=dict)
    jd: dict = field(default_factory=dict)
    questions: list = field(default_factory=list)
    closing_question: dict = field(default_factory=dict)
    started_at: float = field(default_factory=time.time)
    # Index into questions; len(questions) means core done, closing next.
    index: int = 0
    answers: list[Answer] = field(default_factory=list)
    follow_up_used: set = field(default_factory=set)
    # v2: question id -> "harder" | "simpler" | "standard", for the
    # dashboard's adaptive-difficulty badge.
    follow_up_kinds: dict = field(default_factory=dict)
    last_follow_up_kind: str | None = None
    reprompts: int = 0
    consent_given: bool = False
    recording_consented: bool = True
    closing_sent: bool = False

    # -- derived state -------------------------------------------------
    @property
    def elapsed_seconds(self) -> float:
        return time.time() - self.started_at

    @property
    def time_remaining_seconds(self) -> float:
        return max(0.0, TIME_BUDGET_SECONDS - self.elapsed_seconds)

    @property
    def should_wrap_up(self) -> bool:
        return self.elapsed_seconds >= WRAP_UP_AT_SECONDS

    @property
    def is_core_complete(self) -> bool:
        return self.index >= len(self.questions)

    @property
    def is_complete(self) -> bool:
        return self.is_core_complete and self.closing_sent

    def current_question(self) -> dict | None:
        if self.index < len(self.questions):
            return self.questions[self.index]
        return None

    def next_prompt(self) -> str:
        """The next thing the interviewer should say (question text)."""
        if not self.consent_given:
            return (
                "Hi, this is FirstCall, the AI interviewer for the Applied AI "
                "Engineer role. This is an eight minute first screen, and I will "
                "take notes so the hiring team can review it. Is now still a good "
                "time, and may I record this call for scoring?"
            )
        q = self.current_question()
        if q is not None:
            return q["text"]
        if self.closing_question and not self.closing_sent:
            return self.closing_question["text"]
        return (
            "Thank you, that covers everything. The hiring team will review your "
            "answers and be in touch about next steps within a few days."
        )

    def record_answer(self, transcript: str, score_draft: int | None = None) -> Answer:
        """Record an answer to the current question and advance."""
        q = self.current_question()
        # After the 4 core questions, the next answer is the closing
        # question — it must keep its own id ("q5_motivation") so the
        # summary maps it to the motivation_fit dimension. (Before this
        # fix it was recorded as "closing" and motivation always
        # defaulted to 3.0, whatever the candidate said.)
        qid = q["id"] if q else self.closing_question.get("id", "closing")
        answer = Answer(
            question_id=qid,
            transcript=transcript.strip(),
            score_draft=clamp_score(score_draft) if score_draft is not None else None,
        )
        self.answers.append(answer)
        if q is not None:
            self.index += 1
        else:
            self.closing_sent = True
        self.reprompts = 0
        return answer

    def record_follow_up_answer(self, transcript: str) -> Answer:
        """A follow-up answer extends the last core answer; it does not advance."""
        last = self.answers[-1] if self.answers else None
        qid = f"{last.question_id}:followup" if last else "followup"
        answer = Answer(question_id=qid, transcript=transcript.strip(), was_follow_up=True)
        self.answers.append(answer)
        return answer

    def use_follow_up(self) -> str | None:
        """Mark a follow-up as used for the last asked question, return its text."""
        if not self.answers:
            return None
        last_qid = self.answers[-1].question_id
        if last_qid in self.follow_up_used:
            return None
        self.follow_up_used.add(last_qid)
        # Follow-up belongs to the question just answered (index - 1).
        idx = self.index - 1
        if 0 <= idx < len(self.questions):
            return self.questions[idx].get("follow_up")
        return None

    def reprompt(self) -> str:
        """Re-ask the current question once after a very short / empty answer."""
        self.reprompts += 1
        q = self.current_question()
        if q is not None:
            return f"Sorry, I did not quite catch that. {q['text']}"
        return "Sorry, I did not quite catch that. Could you say a little more?"


def clamp_score(score) -> int:
    """Clamp any draft score into the 1-5 rubric range."""
    try:
        s = int(round(float(score)))
    except (TypeError, ValueError):
        return 3
    return max(1, min(5, s))


def is_too_short(transcript: str) -> bool:
    """A one-or-two-word answer is treated as not understood / too short."""
    return len(transcript.strip().split()) <= 2


def build_state(call_sid: str, caller_phone: str, data_dir: Path) -> InterviewState:
    questions_data = load_json(data_dir / "questions.json")
    candidate = load_json(data_dir / "candidate.json")
    jd = load_json(data_dir / "jd.json")
    return InterviewState(
        call_sid=call_sid,
        caller_phone=caller_phone,
        candidate_id=candidate.get("candidate_id", "mock-001"),
        candidate=candidate,
        jd=jd,
        questions=questions_data["questions"],
        closing_question=questions_data.get("closing_question", {}),
    )
