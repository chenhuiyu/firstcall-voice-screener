"""Notify the hiring manager when a screen finishes.

Stub-first by design: without Twilio credentials it logs the summary
locally and returns sent=False so a demo never silently pretends an SMS
went out. With credentials set it sends a short SMS via the Twilio REST
API (imported lazily so the module works without the `twilio` package).
"""
from __future__ import annotations

import logging
import os

logger = logging.getLogger(__name__)


def notify_hiring_manager(summary: dict, to_phone: str | None = None) -> dict:
    to_phone = to_phone or os.getenv("HIRING_MANAGER_PHONE", "")
    sid = os.getenv("TWILIO_ACCOUNT_SID", "")
    token = os.getenv("TWILIO_AUTH_TOKEN", "")
    from_number = os.getenv("TWILIO_PHONE_NUMBER", "")

    body = (
        f"FirstCall screen done: {summary['candidate_name']} — "
        f"{summary['overall_score']}/5, {summary['recommendation']} "
        f"for {summary['role']}. Call {summary['call_sid']}."
    )

    if not (to_phone and sid and token and from_number):
        logger.info("notify stub (no credentials): %s", body)
        return {
            "sent": False,
            "reason": "credentials not configured — summary logged locally only",
            "body": body,
        }

    try:
        from twilio.rest import Client  # lazy import

        client = Client(sid, token)
        msg = client.messages.create(body=body, from_=from_number, to=to_phone)
        return {"sent": True, "sid": msg.sid, "body": body}
    except Exception as exc:  # noqa: BLE001 — report, don't crash the call
        logger.warning("notify failed: %s", exc)
        return {"sent": False, "reason": str(exc), "body": body}
