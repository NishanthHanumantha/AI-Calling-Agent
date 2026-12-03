"""One card per phone number. A call where the customer never spoke does not replace it."""

from __future__ import annotations

import json
import re
from pathlib import Path

CUSTOMERS = Path(__file__).resolve().parent / "runs" / "customers"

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
