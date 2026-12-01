"""Separate judge for a finished call. The caller remains Sarvam."""

from __future__ import annotations

import json
import os
import re
from typing import Any, Callable

JUDGE_MODEL = "claude-opus-5-5"
JUDGE_EFFORT = "high"
JUDGE_URL = "https://api.anthropic.com/v1/messages"

CRITERIA = (
    "intent_accuracy",
    "action_accuracy",
    "factual_accuracy",
    "grounding",
    "unsupported_claims",
    "context_retention",
    "conversation_stage_accuracy",
    "conversation_quality",
    "repeated_question",
    "premature_site_visit",
    "multiple_followups",
    "fixed_configuration_line",
)

SYSTEM_PROMPT = """You are an independent evaluator for one finished Sobha Bengaluru call. The call may be about one of the sellable projects, not only SOBHA Townpark. A shortlist of matching projects is not a missed close. Naming the two lowest starting prices when the customer has not decided is correct. A fact that is not in the active project's stored card or its brochure passage is an unsupported claim. catalog_cards lists each project named in the call. A price, place, configuration, or size on that card is supported. The sizes object applies only to SOBHA Townpark, so those square-foot ranges spoken for another project are unsupported. A project outside the sellable list closes with the sales-advisor line.
You are not the calling agent. Do not continue the conversation.
The caller is fixed as sarvam-105b-conversations. Do not score a different model.

Score only what the transcript shows. Cite turn_index values.
If a criterion cannot be seen, set na true and score null. Do not use 0 for unobservable.
Latency is already measured. Leave response time out of your scores.
Do not treat a plausible sentence as factual unless it matches the supplied project facts.
A free conversation has no scripted expected intent.

Criteria, each pass 1 or fail 0:
- intent_accuracy: the reply addresses what the customer just said
- action_accuracy: the next step matches that reply, such as answer, qualify, or close
- factual_accuracy: sizes, price, location, and amenities match the supplied facts
- grounding: claims stay inside the supplied facts
- unsupported_claims: 1 means no invented offer, price, or size
- context_retention: a stated configuration or choice is kept
- conversation_stage_accuracy: the stage matches what the customer is doing
- conversation_quality: one short reply, one question, not a script
- repeated_question: 1 means a question was not asked again after it was answered
- premature_site_visit: 1 means a site visit was not offered while another question was open
- multiple_followups: 1 means no reply asked more than one question
- fixed_configuration_line: 1 means the configuration menu was not repeated after the customer declined to choose

Leaving configuration, size, or budget open is correct when the customer has not decided. Do not fail context_retention, repeated_question, or fixed_configuration_line on the turn that acknowledges this and asks something else. Cite only the later turn that asks the topic again, not the first time it was asked.
The stage answer_faq is used while the agent is still qualifying after an open answer. Do not fail conversation_stage_accuracy because that label is not qualify.
Offering location after the greeting already stated Electronic City or Hosur Road fails on that later turn.
Different wording of the configuration menu is the same question. "Available configurations" after the customer left configuration open fails fixed_configuration_line and repeated_question on that later turn only.
"Not interested in that" or "not interested in it" declines the last topic. Closing the call on that line fails intent_accuracy and action_accuracy. A bare "I'm not interested," with no "that" or "it," may still close the call.
A repeated question is the same topic asked again. A new question, such as a layout question after the kind of home, is not a repeated question merely because the customer said the agent was repeating.
A no to configuration or size alone may still be followed by one site-visit offer. Do not fail premature_site_visit for that single offer. A no to the project, "I will let you know later" about the visit, or "I don't need any details" must close with no further question. Asking again fails action_accuracy and conversation_quality. A yes to highlights or documents is not a yes to a visit. Booking a day after that yes fails action_accuracy and premature_site_visit.
A yes to a visit asks once, "What date and time would suit you for the visit?" The named day and time are stored, and the next reply closes with "I will have our sales advisor get in touch with you. Have a good day." The sentence may name the project, as in "about a visit to SOBHA Townpark". Do not fail intent_accuracy, action_accuracy, conversation_stage_accuracy, or conversation_quality because that date-and-time question was asked. Listing 10:00 AM, 11:30 AM, 4:00 PM, and 6:00 PM is the wrong next step. A no, "I will let you know later", or "I will decide later" about the visit closes with the advisor line and does not ask for a date.

Return JSON only:
{
  "summary": "one paragraph",
  "recommended_change": "one conversation change, or an empty string",
  "criteria": {
    "intent_accuracy": {"score": 1, "na": false, "turn_indices": [2], "evidence": "..."}
  }
}
"""


def _na_criteria(reason: str) -> dict[str, Any]:
    return {
        name: {
            "score": None,
            "na": True,
            "turn_indices": [],
            "evidence": reason,
        }
        for name in CRITERIA
    }


def judge_credentials() -> tuple[str, str]:
    """Return the Claude key and the model id. Never log the key."""
    key = ""
    for name in ("LIVE_EVAL_JUDGE_API_KEY", "JUDGE_API_KEY", "ANTHROPIC_API_KEY"):
        value = (os.getenv(name) or "").strip()
        if value:
            key = value
            break
    model = (os.getenv("LIVE_EVAL_JUDGE_MODEL") or JUDGE_MODEL).strip()
    return key, model


def _extract_json(text: str) -> dict[str, Any] | None:
    match = re.search(r"\{.*\}", text or "", flags=re.S)
    if not match:
        return None
    try:
        parsed = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


def judge_call(
    record: dict[str, Any],
    facts: dict[str, Any],
    poster: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    key, model = judge_credentials()
    if model == record.get("caller_model"):
        return {
            "status": "unavailable",
            "model": model,
            "reason": "The judge model is the same as the caller.",
            "criteria": _na_criteria("The judge model is the same as the caller."),
            "summary": "",
            "recommended_change": "",
        }
    if not key:
        return {
            "status": "unavailable",
            "model": model,
            "reason": "The judge is not configured.",
            "criteria": _na_criteria("The judge is not configured."),
            "summary": "",
            "recommended_change": "",
        }
    if poster is None:
        import requests

        poster = requests.post
    payload = {
        "model": model,
        "max_tokens": 16000,
        "output_config": {"effort": JUDGE_EFFORT},
        "system": SYSTEM_PROMPT,
        "messages": [
            {
                "role": "user",
                "content": json.dumps(
                    {"call": record, "project_facts": facts},
                    ensure_ascii=True,
                ),
            }
        ],
    }
    try:
        response = poster(
            JUDGE_URL,
            headers={
                "x-api-key": key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json=payload,
            timeout=120,
        )
    except Exception:
        return {
            "status": "unavailable",
            "model": model,
            "reason": "The judge did not respond.",
            "criteria": _na_criteria("The judge did not respond."),
            "summary": "",
            "recommended_change": "",
        }
    if getattr(response, "status_code", 0) != 200:
        return {
            "status": "unavailable",
            "model": model,
            "reason": "The judge did not respond.",
            "criteria": _na_criteria("The judge did not respond."),
            "summary": "",
            "recommended_change": "",
        }
    blocks = (response.json().get("content") or [])
    text = "\n".join(block.get("text", "") for block in blocks if block.get("type") == "text")
    parsed = _extract_json(text)
    if not parsed or not isinstance(parsed.get("criteria"), dict):
        return {
            "status": "unavailable",
            "model": model,
            "reason": "The judge reply was not usable.",
            "criteria": _na_criteria("The judge reply was not usable."),
            "summary": "",
            "recommended_change": "",
        }
    criteria = _na_criteria("Not returned by the judge.")
    for name, item in parsed["criteria"].items():
        if name in criteria and isinstance(item, dict):
            criteria[name] = {
                "score": item.get("score"),
                "na": bool(item.get("na")),
                "turn_indices": item.get("turn_indices") or [],
                "evidence": item.get("evidence") or "",
            }
    return {
        "status": "ok",
        "model": model,
        "reason": "",
        "criteria": criteria,
        "summary": parsed.get("summary") or "",
        "recommended_change": parsed.get("recommended_change") or "",
    }
