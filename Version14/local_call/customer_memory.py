"""One card per phone number. A call where the customer never spoke does not replace it."""

from __future__ import annotations

import json
import re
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


def continue_brief(card: dict, project_names=None) -> dict:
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
    finished = outcome == "Clear yes" and bool(day) and bool(slot)
    if finished:
        project = next((spoken for spoken in (project_names or []) if spoken), "")
        target = f" to {project}" if project else ""
        detail = f"A visit{target} is already arranged for {day}, {slot}."
        return {
            "name": name,
            "label": "",
            "detail": detail,
            "next_call": number,
            "finished": True,
        }
    if outcome == "Clear yes":
        visit = "A clear yes to the visit was saved."
    elif outcome == "Clear no":
        visit = "A clear no to the visit was saved."
    elif outcome == "Will check and confirm later":
        visit = "Will check and confirm later was saved."
    else:
        visit = "The visit was not discussed."
    detail = f"{', '.join(place)}. {visit}" if place else visit
    return {
        "name": name,
        "label": label,
        "detail": detail,
        "next_call": number,
        "finished": False,
    }
