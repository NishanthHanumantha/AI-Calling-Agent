"""A later call to the same number continues. A new number still starts at the greeting.

Offline only. No server and no phone call.
"""

import asyncio
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import app_v3  # noqa: E402
from local_call import customer_memory  # noqa: E402

MEERA = "+91 98765 43210"
MEERA_DIGITS = "9876543210"


class _Request:
    def __init__(self, speech):
        self._form = {"SpeechResult": speech, "UnstableSpeechResult": ""}

    async def form(self):
        return self._form


def _spoken(xml):
    parts = re.findall(r"<Say[^>]*>(.*?)</Say>", xml, flags=re.S)
    text = " ".join(parts)
    return (
        text.replace("&apos;", "'")
        .replace("&quot;", '"')
        .replace("&amp;", "&")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
    )


def _say_call(number):
    response = asyncio.run(app_v3.voice(number))
    xml = response.body.decode() if isinstance(response.body, bytes) else response.body
    return _spoken(xml)


def _say(speech):
    response = asyncio.run(app_v3.handle_speech(_Request(speech), SpeechResult=speech))
    xml = response.body.decode() if isinstance(response.body, bytes) else response.body
    return _spoken(xml)


@pytest.fixture(autouse=True)
def _cards(tmp_path, monkeypatch):
    monkeypatch.setattr(customer_memory, "CUSTOMERS", tmp_path)
    app_v3.reset_memory()
    yield


def _meera_card():
    customer_memory.save_card(
        MEERA,
        {
            "customer_name": "Meera",
            "customer_part": "South",
            "customer_place": "Banashankari",
            "customer_purpose": "live",
            "customer_bedrooms": 3,
            "customer_configuration": "3 BHK",
            "active_project_ids": ["sobha-valley-view"],
        },
        [
            {"customer": "Banashankari.", "reply": "We have SOBHA Valley View."},
        ],
        "call-1",
    )


def test_a_new_number_asks_for_the_name():
    spoken = _say_call("9000000001")
    low = spoken.lower()
    assert "residential projects" in low
    assert "good time" in low
    assert "calling again" not in low
    spoken = _say("Yes.")
    assert "may i have your name" in spoken.lower()


def test_the_same_digits_load_one_card():
    _meera_card()
    assert customer_memory.phone_key(MEERA) == customer_memory.phone_key(MEERA_DIGITS)
    assert customer_memory.phone_key("09876543210") == MEERA_DIGITS
    spoken = _say_call(MEERA_DIGITS).lower()
    assert "meera" in spoken
    assert "calling again" in spoken
    again = _say_call("+91-98765-43210").lower()
    assert "meera" in again


def test_a_saved_banashankari_call_continues_from_valley_view():
    _meera_card()
    spoken = _say_call(MEERA).lower()
    assert "hi meera" in spoken
    assert "valley view" in spoken
    assert "banashankari" in spoken
    assert "good time" in spoken
    assert "may i have your name" not in spoken
    assert "part of bengaluru" not in spoken
    assert "meera" in app_v3._previous_call_block().lower()
    spoken = _say("Yes.").lower()
    assert "valley view" in spoken
    assert "anything else about the project" in spoken
    assert "may i have your name" not in spoken
    assert "part of bengaluru" not in spoken
    assert app_v3.conversation_memory["stage"] == "answer_faq"
    assert app_v3.conversation_memory["customer_place"] == "Banashankari"


def test_a_different_number_is_a_first_call():
    _meera_card()
    spoken = _say_call("9000000002").lower()
    assert "residential projects" in spoken
    assert "calling again" not in spoken
    assert "meera" not in spoken


def test_purnachandra_second_call_continues_from_valley_view():
    """1 Dec 2026 dashboard call, with a stand-in number because that call had no phone."""
    customer_memory.save_card(
        "9000000003",
        {
            "customer_name": "Purnachandra",
            "customer_language": "en-IN",
            "customer_part": "South",
            "customer_place": "Banashankari",
            "customer_purpose": "live",
            "customer_bedrooms": 3,
            "customer_configuration": "3 BHK",
            "active_project_ids": ["sobha-valley-view"],
            "visit_outcome": None,
        },
        [
            {"customer": "Closer to Banashankari.", "reply": "We have SOBHA Valley View."},
        ],
        "20261201T052743Z",
    )
    spoken = _say_call("+91 90000 00003")
    assert spoken == (
        "Hi Purnachandra, this is Sobha Limited calling again. "
        "Last time we were looking at SOBHA Valley View near Banashankari. "
        "Is now a good time to continue?"
    )
    spoken = _say("Yes.")
    assert spoken == (
        "We can continue with SOBHA Valley View. "
        "Would you like to know anything else about the project?"
    )
    assert app_v3.conversation_memory["stage"] == "answer_faq"
    assert app_v3.conversation_memory["visit_outcome"] is None
    assert "may i have your name" not in spoken.lower()
    assert "part of bengaluru" not in spoken.lower()
    other = _say_call("9000000004").lower()
    assert "residential projects" in other
    assert "calling again" not in other


def _second_call(number, memory, customer_line):
    customer_memory.save_card(
        number,
        memory,
        [{"customer": customer_line, "reply": "Thank you."}],
        "earlier-call",
    )
    greeting = _say_call(number)
    continued = _say("Yes.")
    return greeting, continued


def test_a_deferred_visit_is_offered_again():
    cases = (
        (
            "9100000001",
            {
                "customer_name": "Rahul",
                "customer_part": "South",
                "customer_place": "Electronic City",
                "customer_purpose": "investment",
                "customer_bedrooms": 2,
                "customer_configuration": "2 BHK",
                "active_project_ids": ["sobha-townpark"],
                "visit_outcome": "Will check and confirm later",
            },
            "I will let you know later.",
            "rahul",
            "townpark",
        ),
        (
            "9100000002",
            {
                "customer_name": "Kavya",
                "customer_part": "East",
                "customer_place": "Panathur",
                "customer_purpose": "live",
                "customer_bedrooms": 3,
                "customer_configuration": "3 BHK",
                "active_project_ids": ["sobha-neopolis"],
                "visit_outcome": "Will check and confirm later",
            },
            "I will check and tell you.",
            "kavya",
            "neopolis",
        ),
    )
    for number, memory, earlier, name, project in cases:
        app_v3.reset_memory()
        greeting, continued = _second_call(number, memory, earlier)
        glow = greeting.lower()
        clow = continued.lower()
        assert f"hi {name}" in glow
        assert "check and confirm a visit" in glow
        assert project in glow
        assert "good time" in glow
        assert f"schedule a site visit to sobha {project}" in clow
        assert "may i have your name" not in clow
        assert "part of bengaluru" not in clow
        assert "anything else about the project" not in clow
        assert app_v3.conversation_memory["stage"] == "propose_slot"
        assert app_v3.conversation_memory["visit_outcome"] == "Will check and confirm later"


def test_an_open_project_without_a_visit_continues():
    cases = (
        (
            "9100000003",
            {
                "customer_name": "Milan",
                "customer_part": "East",
                "customer_place": "Bhoganahalli",
                "customer_purpose": "live",
                "customer_bedrooms": 3,
                "customer_configuration": "3 BHK",
                "active_project_ids": ["sobha-insignia"],
            },
            "Okay, thank you.",
            "milan",
            "insignia",
        ),
        (
            "9100000004",
            {
                "customer_name": "Purnachandra",
                "customer_part": "South",
                "customer_place": "Banashankari",
                "customer_purpose": "live",
                "customer_bedrooms": 3,
                "customer_configuration": "3 BHK",
                "pending_project_ids": ["sobha-valley-view"],
            },
            "Closer to Banashankari.",
            "purnachandra",
            "valley view",
        ),
    )
    for number, memory, earlier, name, project in cases:
        app_v3.reset_memory()
        greeting, continued = _second_call(number, memory, earlier)
        glow = greeting.lower()
        clow = continued.lower()
        assert f"hi {name}" in glow
        assert project in glow
        assert "check and confirm" not in glow
        assert "may i have your name" not in clow
        assert "part of bengaluru" not in clow
        assert app_v3.conversation_memory["visit_outcome"] is None
        if memory.get("active_project_ids"):
            assert "anything else about the project" in clow
            assert app_v3.conversation_memory["stage"] == "answer_faq"
        else:
            assert "interested to know about the project" in clow
            assert "anything else about the project" not in clow
            assert app_v3.conversation_memory["stage"] == "qualify"


def test_a_silent_call_leaves_the_earlier_card():
    _meera_card()
    saved = customer_memory.save_card(
        MEERA_DIGITS,
        {"customer_name": "Other"},
        [{"customer": "", "reply": "Hi, this is Sobha Limited calling."}],
        "call-2",
    )
    assert saved is None
    card = customer_memory.load_card("09876543210")
    assert card["preferences"]["customer_name"] == "Meera"
    assert card["calls"] == 1
    assert card["last_call_id"] == "call-1"


def test_a_browser_keeps_the_first_greeting_and_continues_by_name(tmp_path, monkeypatch):
    monkeypatch.setattr(customer_memory, "BROWSERS", tmp_path)
    token = "a" * 32
    saved = customer_memory.save_browser(
        token,
        {
            "customer_name": "Anudeep",
            "customer_part": "South",
            "customer_place": "Banashankari",
            "active_project_ids": ["sobha-valley-view"],
        },
        [{"customer": "I am Anudeep.", "reply": "Which part of Bengaluru are you looking at?"}],
        "20261208T000000Z",
        "2026-12-08T05:00:00+00:00",
    )
    assert saved is not None
    assert customer_memory.save_browser(
        token,
        {"customer_name": "Other"},
        [{"customer": "", "reply": "Hi, this is Sobha Limited calling."}],
    ) is None
    card = customer_memory.load_browser(token)
    assert card["calls"] == 1
    assert card["started_at"] == "2026-12-08T05:00:00+00:00"
    brief = customer_memory.continue_brief(card, ["SOBHA Valley View"])
    assert brief["label"] == "Continue Second call as Anudeep"
    assert brief["detail"] == (
        "South Bengaluru, Banashankari, SOBHA Valley View. The visit was not discussed."
    )
    assert app_v3.begin_browser_call(token, fresh=True) == app_v3.FIRST_GREETING
    again = app_v3.begin_browser_call(token, fresh=False)
    assert again.startswith("Hi Anudeep, this is Sobha Limited calling again.")
    assert "Banashankari" in again


def test_a_metro_map_is_one_spoken_distance():
    spoken = app_v3._spoken_distance(
        "Can you let me know about the distance from the Townpark metro line?",
        "5 M I N WA L K TO Bannerghatta Road 1 0 M I N WA L K TO Kalena Agrahara "
        "Metro Station 2 5 M I N D R I V E TO Electronic City via NICE Road",
    )
    assert spoken == "The project is a 10 minute walk from Kalena Agrahara Metro Station."
    assert "P I N K" not in spoken


def test_a_booked_visit_is_not_offered_again(tmp_path, monkeypatch):
    monkeypatch.setattr(customer_memory, "BROWSERS", tmp_path)
    token = "c" * 32
    customer_memory.save_browser(
        token,
        {
            "customer_name": "Vishnu",
            "active_project_ids": ["sobha-magnus"],
            "visit_outcome": "Clear yes",
            "visit_day": "12 December",
            "selected_slot": "Afternoon",
        },
        [{"customer": "Saturday in the afternoon.", "reply": "Have a good day."}],
    )
    brief = customer_memory.continue_brief(
        customer_memory.load_browser(token),
        ["SOBHA Magnus"],
    )
    assert brief["finished"] is True
    assert brief["label"] == ""
    assert brief["detail"] == "A visit to SOBHA Magnus is already arranged for 12 December, Afternoon."
    line = app_v3.begin_browser_call(token, fresh=False)
    assert "already noted for 12 December at Afternoon" in line
    assert "good time" not in line.lower()
    assert app_v3.conversation_memory["stage"] == "closed"
    assert "<Hangup" in app_v3._start_twiml(line)
    assert app_v3.begin_browser_call(token, fresh=True) == app_v3.FIRST_GREETING


def test_a_fresh_start_begins_the_count_again(tmp_path, monkeypatch):
    monkeypatch.setattr(customer_memory, "BROWSERS", tmp_path)
    token = "d" * 32
    memory = {
        "customer_name": "Jitesh",
        "customer_part": "East",
        "fresh_start": True,
    }
    turns = [{"customer": "I am Jitesh.", "reply": "Which part of Bengaluru are you considering?"}]
    customer_memory.save_browser(token, {**memory, "fresh_start": False}, turns, "old")
    customer_memory.save_browser(token, memory, turns, "new")
    card = customer_memory.load_browser(token)
    assert card["calls"] == 1
    brief = customer_memory.continue_brief(card)
    assert brief["label"] == "Continue Second call as Jitesh"
    customer_memory.save_browser(token, {**memory, "fresh_start": False}, turns, "next")
    assert customer_memory.load_browser(token)["calls"] == 2


def test_a_yes_without_a_date_is_kept():
    app_v3.conversation_memory.update({
        "stage": "visit_when",
        "visit_offered": True,
        "visit_outcome": "Clear yes",
        "active_project_ids": ["sobha-one-world"],
        "last_agent_question": "What date and time would suit you for the visit?",
    })
    spoken = _say("That, I will look into it and I will let you know later.")
    assert app_v3.conversation_memory["visit_outcome"] == "Clear yes"
    assert app_v3.conversation_memory["stage"] == "closed"
    assert "call you back to fix a date and time" in spoken.lower()
    assert "sales advisor" not in spoken.lower()
