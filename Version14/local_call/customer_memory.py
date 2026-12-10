"""One card per phone number. A call where the customer never spoke does not replace it."""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

CUSTOMERS = Path(__file__).resolve().parent / "runs" / "customers"
BROWSERS = Path(__file__).resolve().parent / "runs" / "browsers"
_CALL_WORDS = {
    2: "Second",
    3: "Third",
    4: "Fourth",
    5: "Fifth",
    6: "Sixth",
    7: "Seventh",
    8: "Eighth",
    9: "Ninth",
    10: "Tenth",
}

PREFERENCE_FIELDS = (
    "customer_name",
    "customer_language",
    "language_explicit",
    "customer_part",
    "customer_place",
    "customer_purpose",
    "customer_bedrooms",
    "customer_configuration",
    "wants_plot",
    "price_ceiling",
    "price_strict",
    "active_project_ids",
    "pending_project_ids",
    "visit_outcome",
    "visit_day",
    "selected_slot",
    "callback_when",
)


def browser_key(token: str) -> str:
    """The private id stored in the browser. It is not a phone number."""
    cleaned = re.sub(r"[^a-zA-Z0-9]", "", token or "")
    if len(cleaned) < 16:
        return ""
    return cleaned[:32]


def phone_key(number: str) -> str:
    """The last 10 digits, so 098, +91, and 91 are the same customer."""
    digits = re.sub(r"\D", "", number or "")
    if len(digits) < 10:
        return ""
    return digits[-10:]


def _path(number: str, folder: Path | None):
    key = phone_key(number)
    if not key:
        return None
    return Path(folder if folder is not None else CUSTOMERS) / f"{key}.json"


def customer_spoke(turns) -> bool:
    return any((turn.get("customer") or "").strip() for turn in turns or [])


def load_card(number: str, folder: Path | None = None):
    """The saved card, or nothing when this number has not spoken before."""
    path = _path(number, folder)
    if path is None or not path.is_file():
        return None
    try:
        card = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(card, dict) or not card.get("spoke"):
        return None
    return card


def save_card(number: str, memory: dict, turns, call_id: str = "", folder: Path | None = None):
    """Write the card after a call where the customer spoke. A silent call leaves the file alone."""
    path = _path(number, folder)
    if path is None or not customer_spoke(turns):
        return None
    previous = {}
    if path.is_file():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                previous = loaded
        except (OSError, json.JSONDecodeError):
            previous = {}
    spoken = []
    for turn in turns or []:
        customer = (turn.get("customer") or "").strip()
        reply = (turn.get("reply") or "").strip()
        if customer or reply:
            spoken.append({"customer": customer, "reply": reply})
    card = {
        "phone": phone_key(number),
        "calls": int(previous.get("calls") or 0) + 1,
        "last_call_id": call_id or "",
        "spoke": True,
        "preferences": {field: memory.get(field) for field in PREFERENCE_FIELDS},
        "turns": spoken[-8:],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(card, indent=2), encoding="utf-8")
    return path


def _browser_path(token: str, folder: Path | None):
    key = browser_key(token)
    if not key:
        return None
    return Path(folder if folder is not None else BROWSERS) / f"{key}.json"


def load_browser(token: str, folder: Path | None = None):
    """The card for this browser, or nothing when this browser has not spoken."""
    path = _browser_path(token, folder)
    if path is None or not path.is_file():
        return None
    try:
        card = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(card, dict) or not card.get("spoke"):
        return None
    return card


def save_browser(
    token: str,
    memory: dict,
    turns,
    call_id: str = "",
    started_at: str = "",
    folder: Path | None = None,
):
    """Write the browser card after a call where the customer spoke."""
    path = _browser_path(token, folder)
    if path is None or not customer_spoke(turns):
        return None
    previous = {}
    if path.is_file():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                previous = loaded
        except (OSError, json.JSONDecodeError):
            previous = {}
    spoken = []
    for turn in turns or []:
        customer = (turn.get("customer") or "").strip()
        reply = (turn.get("reply") or "").strip()
        if customer or reply:
            spoken.append({"customer": customer, "reply": reply})
    fresh = bool(memory.get("fresh_start"))
    calls = 1 if fresh else int(previous.get("calls") or 0) + 1
    card = {
        "browser": browser_key(token),
        "calls": calls,
        "last_call_id": call_id or "",
        "started_at": started_at or "",
        "spoke": True,
        "preferences": {field: memory.get(field) for field in PREFERENCE_FIELDS},
        "turns": spoken[-8:],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(card, indent=2), encoding="utf-8")
    return path


def _blank(value, missing="Not discussed"):
    text = str(value or "").strip()
    return text or missing


def _configuration(preferences: dict) -> str:
    named = str(preferences.get("customer_configuration") or "").strip()
    if named:
        return named
    bedrooms = preferences.get("customer_bedrooms")
    if isinstance(bedrooms, bool) or not isinstance(bedrooms, (int, float)):
        return "Not discussed"
    count = int(bedrooms) if float(bedrooms).is_integer() else bedrooms
    if preferences.get("wants_plot"):
        return f"{count} BHK plot"
    return f"{count} BHK"


def _purpose(preferences: dict) -> str:
    purpose = str(preferences.get("customer_purpose") or "").strip().lower()
    if purpose == "live":
        return "Own use"
    if purpose == "investment":
        return "Investment"
    if purpose:
        return purpose[:1].upper() + purpose[1:]
    return "Not discussed"


def _budget(preferences: dict) -> str:
    ceiling = preferences.get("price_ceiling")
    if isinstance(ceiling, bool) or not isinstance(ceiling, (int, float)) or ceiling <= 0:
        return ""
    amount = int(ceiling) if float(ceiling).is_integer() else ceiling
    strict = " or under" if preferences.get("price_strict") else ""
    return f"{amount} crore{strict}"


def _language(preferences: dict) -> str:
    code = str(preferences.get("customer_language") or "").strip()
    names = {
        "en-IN": "English",
        "hi-IN": "Hindi",
        "kn-IN": "Kannada",
        "ta-IN": "Tamil",
        "te-IN": "Telugu",
        "ml-IN": "Malayalam",
    }
    if code in names and code != "en-IN":
        return names[code]
    if preferences.get("language_explicit") and code == "en-IN":
        return "English"
    return ""


def _when(card: dict) -> str:
    """The saved call time in IST, from the clock or the call id."""
    raw = str((card or {}).get("started_at") or "").strip()
    moment = None
    if raw:
        try:
            moment = datetime.fromisoformat(raw)
        except ValueError:
            moment = None
    if moment is None:
        call_id = str((card or {}).get("last_call_id") or "")
        matched = re.match(r"(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})Z", call_id)
        if matched:
            moment = datetime(
                *(int(part) for part in matched.groups()),
                tzinfo=timezone.utc,
            )
    if moment is None:
        return ""
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    local = moment.astimezone(timezone(timedelta(hours=5, minutes=30)))
    hour = int(local.strftime("%I"))
    return f"{local.day} {local.strftime('%b %Y')}, {hour}:{local.strftime('%M %p')}"


def saved_facts(card: dict, project_names=None, pending_names=None) -> list:
    """The details the next call will use. Empty qualification stays visible."""
    preferences = (card or {}).get("preferences") or {}
    calls = int((card or {}).get("calls") or 0)
    nxt = calls + 1
    word = _CALL_WORDS.get(nxt, f"Call {nxt}")
    facts = []
    name = (preferences.get("customer_name") or "").strip()
    if name:
        facts.append({"label": "Customer", "value": name})
    facts.append({
        "label": "Calls saved",
        "value": f"{calls} saved. This follow-up is the {word.lower()} call.",
    })
    when = _when(card)
    if when:
        facts.append({"label": "Last call", "value": when})
    language = _language(preferences)
    if language:
        facts.append({"label": "Language", "value": language})
    facts.append({"label": "Part of Bengaluru", "value": _blank(preferences.get("customer_part"))})
    facts.append({"label": "Location", "value": _blank(preferences.get("customer_place"))})
    facts.append({"label": "Configuration", "value": _configuration(preferences)})
    if preferences.get("wants_plot") and "plot" not in facts[-1]["value"].lower():
        facts.append({"label": "Plot", "value": "Looking for a plot"})
    facts.append({"label": "Purpose", "value": _purpose(preferences)})
    budget = _budget(preferences)
    if budget:
        facts.append({"label": "Budget", "value": budget})
    projects = [spoken for spoken in (project_names or []) if spoken]
    facts.append({"label": "Project", "value": ", ".join(projects) if projects else "Not discussed"})
    pending = [spoken for spoken in (pending_names or []) if spoken and spoken not in projects]
    if pending:
        facts.append({"label": "Still to discuss", "value": ", ".join(pending)})
    return facts


def continue_brief(card: dict, project_names=None, pending_names=None) -> dict:
    """The continue button for the next call on this browser."""
    preferences = (card or {}).get("preferences") or {}
    name = (preferences.get("customer_name") or "").strip()
    number = int((card or {}).get("calls") or 0) + 1
    word = _CALL_WORDS.get(number, f"Call {number}")
    label = f"Continue {word} call as {name}" if name else f"Continue {word} call"
    place = []
    part = (preferences.get("customer_part") or "").strip()
    if part:
        place.append(f"{part} Bengaluru")
    spot = (preferences.get("customer_place") or "").strip()
    if spot:
        place.append(spot)
    for spoken in project_names or []:
        if spoken and spoken not in place:
            place.append(spoken)
    outcome = preferences.get("visit_outcome")
    day = (preferences.get("visit_day") or "").strip()
    slot = (preferences.get("selected_slot") or "").strip()
    booked = outcome == "Clear yes" and bool(day) and bool(slot)
    declined = outcome == "Clear no"
    if booked or declined:
        if declined:
            detail = "The visit was declined. Our sales advisor will follow up."
            visit_value = "A clear no to the visit was saved."
        else:
            project = next((spoken for spoken in (project_names or []) if spoken), "")
            target = f" to {project}" if project else ""
            detail = f"A visit{target} is already arranged for {day}, {slot}."
            visit_value = detail
        facts = saved_facts(card, project_names, pending_names)
        facts.append({"label": "Site visit", "value": visit_value})
        callback = (preferences.get("callback_when") or "").strip()
        if callback:
            facts.append({"label": "Callback", "value": callback})
        return {
            "name": name,
            "label": "",
            "detail": detail,
            "facts": facts,
            "next_call": number,
            "finished": True,
        }
    if outcome == "Clear yes":
        visit = "A clear yes to the visit was saved."
    elif outcome == "Will check and confirm later":
        visit = "Will check and confirm later was saved."
    elif outcome == "Not ready":
        visit = "Not ready for the visit yet."
    else:
        visit = "The visit was not discussed."
    detail = f"{', '.join(place)}. {visit}" if place else visit
    facts = saved_facts(card, project_names, pending_names)
    facts.append({"label": "Site visit", "value": visit})
    callback = (preferences.get("callback_when") or "").strip()
    if callback:
        facts.append({"label": "Callback", "value": callback})
    return {
        "name": name,
        "label": label,
        "detail": detail,
        "facts": facts,
        "next_call": number,
        "finished": False,
    }
