"""Full calls with answers other than yes, a name, Sarjapur, a 3 BHK, and own use.

Offline only. Each turn uses handle_speech, the same path as the other tests.
No server, no review link, and no microphone.
"""

import asyncio
import os
import re
import sys
from datetime import date
from pathlib import Path

import pytest
import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import app_v3  # noqa: E402

CALLS = []
_REAL_POST = requests.post


class _Response:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return {
            "choices": [
                {
                    "message": {"content": "The model was called."},
                    "finish_reason": "stop",
                }
            ]
        }


def _fake_post(url, headers=None, json=None, timeout=None):
    CALLS.append({"url": url, "json": json})
    return _Response(json)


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


@pytest.fixture(autouse=True)
def _isolate(monkeypatch, request):
    CALLS.clear()
    app_v3.reset_memory()
    if "live_amenity" not in request.node.name:
        monkeypatch.setattr(app_v3.requests, "post", _fake_post)
    monkeypatch.setattr(app_v3, "_call_date", lambda: date(2026, 11, 30))
    yield


def hear(speech):
    response = asyncio.run(app_v3.handle_speech(_Request(speech), SpeechResult=speech))
    xml = response.body.decode() if isinstance(response.body, bytes) else response.body
    return _spoken(xml)


def say(speech):
    spoken = hear(speech)
    assert CALLS == [], (speech, spoken)
    return spoken


def expect(speech, *needles, stage=None, absent=(), **memory):
    spoken = say(speech)
    low = spoken.lower()
    missing = [needle for needle in needles if needle.lower() not in low]
    assert not missing, (speech, spoken)
    present = [needle for needle in absent if needle.lower() in low]
    assert not present, (speech, spoken, present)
    if stage is not None:
        assert app_v3.conversation_memory["stage"] == stage, (speech, spoken)
    for key, value in memory.items():
        assert app_v3.conversation_memory[key] == value, (
            key,
            app_v3.conversation_memory[key],
            spoken,
        )
    return spoken


def test_a_busy_customer_is_called_tomorrow_evening():
    expect(
        "I'm busy now. Please call me tomorrow evening.",
        "tomorrow evening",
        "have a good day",
        stage="closed",
        absent=("may i have your name",),
        callback_when="tomorrow evening",
        customer_name=None,
    )


def test_a_declined_name_in_the_south_declines_the_visit():
    expect(
        "Yes, I can talk.",
        "may i have your name",
        stage="qualify",
        customer_name=None,
    )
    expect(
        "I'd rather not.",
        "part of bengaluru",
        stage="qualify",
        absent=("okay",),
        customer_name=None,
    )
    expect(
        "South Bengaluru.",
        "configuration",
        stage="qualify",
        customer_part="South",
    )
    expect(
        "A 2 bedroom.",
        "own use",
        "investment",
        stage="qualify",
        customer_bedrooms=2.0,
        customer_configuration="2 BHK",
    )
    expect(
        "I am looking at this as an investment.",
        "investment",
        "townpark",
        "valley view",
        stage="qualify",
        customer_purpose="investment",
    )
    expect(
        "Tell me about Townpark.",
        "townpark",
        "anything else about the project",
        stage="answer_faq",
        absent=("sarjapur",),
    )
    expect(
        "No.",
        "site visit",
        "townpark",
        stage="propose_slot",
    )
    expect(
        "No thanks.",
        "call you back",
        stage="closed",
        absent=("?",),
        visit_outcome="Clear no",
        customer_name=None,
        customer_part="South",
        customer_bedrooms=2.0,
        customer_purpose="investment",
    )


def test_a_four_bedroom_in_north_is_not_invented():
    expect("I can speak now.", "may i have your name", stage="qualify")
    expect(
        "My name is Rahul.",
        "okay rahul",
        "part of bengaluru",
        stage="qualify",
        customer_name="Rahul",
    )
    expect(
        "North.",
        "own use",
        "investment",
        stage="qualify",
        absent=("configuration",),
        customer_part="North",
    )
    expect(
        "A 4 bedroom.",
        "call you back",
        stage="closed",
        absent=("sarjapur", "whitefield"),
        customer_bedrooms=4.0,
        customer_configuration="4 BHK",
        customer_name="Rahul",
    )
    expect(
        "This is for myself.",
        "have a great day",
        stage="closed",
        customer_part="North",
    )


def test_north_for_myself_hears_the_price_and_defers_the_visit():
    expect("I can speak now.", "may i have your name", stage="qualify")
    expect(
        "My name is Rahul.",
        "okay rahul",
        customer_name="Rahul",
    )
    expect("North.", "own use", customer_part="North")
    spoken = expect(
        "This is for myself.",
        "chartered birdsong",
        "1.2 crore",
        stage="qualify",
        absent=("own use, or as an investment",),
    )
    assert "rajanukunte" in spoken.lower()
    expect("Yes.", "chartered birdsong", "anything else about the project", stage="answer_faq")
    expect(
        "What is the starting price?",
        "1.2 crore",
        "chartered birdsong",
        stage="answer_faq",
    )
    expect("No.", "site visit", stage="propose_slot")
    expect(
        "I will let you know later.",
        "call you back",
        stage="closed",
        visit_outcome="Will check and confirm later",
        customer_name="Rahul",
        customer_part="North",
    )


def test_naming_neopolis_first_stays_on_that_project():
    expect(
        "Yes, tell me about Neopolis.",
        "may i have your name",
        stage="qualify",
        absent=("neopolis",),
    )
    expect(
        "My name is Kavya.",
        "okay kavya",
        "stay with sobha neopolis",
        "own use",
        stage="answer_faq",
        customer_name="Kavya",
    )
    assert app_v3.conversation_memory["active_project_ids"] == ["sobha-neopolis"]
    expect(
        "This is for my own use.",
        "own use",
        "neopolis",
        "2.3 crore",
        stage="answer_faq",
        customer_purpose="live",
    )
    expect(
        "What is the starting price?",
        "neopolis",
        "2.3 crore",
        stage="answer_faq",
    )
    assert app_v3.conversation_memory["active_project_ids"] == ["sobha-neopolis"]


def test_west_then_whitefield_keeps_the_two_bedroom():
    expect("Yes, go ahead.", "may i have your name", stage="qualify")
    expect("My name is Arun.", "okay arun", "part of bengaluru", customer_name="Arun")
    expect(
        "West Bengaluru.",
        "there is no west bengaluru project",
        "north, east, or south",
        stage="qualify",
        customer_part=None,
        customer_place=None,
    )
    expect(
        "East, closer to Whitefield, a 2 bedroom.",
        "own use",
        "investment",
        stage="qualify",
        customer_part="East",
        customer_place="Whitefield",
        customer_bedrooms=2.0,
        customer_configuration="2 BHK",
    )
    expect(
        "It is an investment.",
        "investment",
        "one world",
        "whitefield",
        "2 bhk",
        stage="qualify",
        customer_purpose="investment",
        customer_place="Whitefield",
    )


def test_a_plot_is_offered_instead_of_an_apartment():
    expect("Yes.", "may i have your name", stage="qualify")
    expect("My name is Latha.", "okay latha", "part of bengaluru", customer_name="Latha")
    expect(
        "I want a plot, not an apartment.",
        "part of bengaluru",
        stage="qualify",
        absent=("configuration",),
        wants_plot=True,
    )
    expect("North.", "own use", customer_part="North", wants_plot=True)
    expect(
        "This is for myself.",
        "chartered birdsong",
        "rajanukunte",
        stage="qualify",
        absent=("configuration", "bhk"),
        wants_plot=True,
        customer_part="North",
    )


def test_a_budget_under_one_crore_offers_the_plot_that_fits():
    expect("Yes.", "may i have your name")
    expect("My name is Dev.", "okay dev", "part of bengaluru", customer_name="Dev")
    expect("I haven't decided.", "configuration", stage="qualify")
    expect(
        "I want something below 1 crore.",
        "sacred grove",
        "plotted",
        "86 lakh",
        stage="qualify",
        absent=("configuration",),
        price_ceiling=1.0,
        price_strict=True,
    )


def test_an_unclear_purpose_reply_is_asked_again_in_english():
    expect("Yes.", "may i have your name")
    expect("My name is Meera.", "okay meera", customer_name="Meera")
    expect("South.", "configuration", customer_part="South")
    expect("A 2 bedroom.", "own use", customer_bedrooms=2.0)
    expect(
        "The pebble.",
        "didn't catch that",
        "own use",
        "investment",
        stage="qualify",
        customer_purpose=None,
        customer_language="en-IN",
    )


def test_whitefield_then_panathur_stores_panathur():
    expect("Yes.", "may i have your name")
    expect("My name is Kiran.", "okay kiran", customer_name="Kiran")
    expect("East.", "configuration", customer_part="East")
    expect(
        "A 3 bedroom.",
        "own use",
        customer_bedrooms=3.0,
        customer_configuration="3 BHK",
    )
    expect(
        "For my own use.",
        "own use",
        "whitefield",
        "panathur",
        stage="qualify",
        customer_purpose="live",
    )
    expect(
        "Closer to Whitefield.",
        "one world",
        "whitefield",
        stage="qualify",
        customer_place="Whitefield",
    )
    expect(
        "Actually, closer to Panathur.",
        "neopolis",
        "ayana",
        "panathur",
        stage="qualify",
        absent=("one world",),
        customer_place="Panathur",
        customer_purpose="live",
        customer_bedrooms=3.0,
    )


YES_WORDS = (
    "ya", "yea", "yah", "yeah", "yep", "yup", "yes",
    "ok", "okay", "sure", "alright", "right", "correct",
)


@pytest.mark.parametrize("speech", YES_WORDS)
def test_the_same_yes_asks_for_the_name(speech):
    expect(
        speech,
        "may i have your name",
        stage="qualify",
        absent=("part of bengaluru",),
    )


def test_right_now_does_not_agree_to_the_call():
    spoken = hear("Right now.")
    assert "may i have your name" not in spoken.lower()
    assert app_v3.conversation_memory["stage"] == "greeting"
    assert app_v3.agrees("Right now.") is False
    assert app_v3.agrees("Right.") is True
    assert app_v3.agrees("Correct.") is True


def test_ya_through_nope_matches_the_south_investment_call():
    expect("ya", "may i have your name", stage="qualify")
    expect(
        "My name is Meera.",
        "okay meera",
        "part of bengaluru",
        customer_name="Meera",
    )
    expect(
        "South, closer to Electronic City.",
        "configuration",
        customer_part="South",
        customer_place="Electronic City",
    )
    expect(
        "A 2 bedroom.",
        "own use",
        customer_bedrooms=2.0,
        customer_configuration="2 BHK",
    )
    expect(
        "I am looking at this as an investment.",
        "investment",
        "townpark",
        "interested",
        stage="qualify",
        absent=("valley view",),
        customer_purpose="investment",
        customer_place="Electronic City",
    )
    expect(
        "alright",
        "townpark",
        "anything else about the project",
        stage="answer_faq",
        customer_purpose="investment",
        customer_part="South",
        customer_bedrooms=2.0,
        customer_place="Electronic City",
    )
    expect("No.", "site visit", "townpark", stage="propose_slot")
    expect(
        "nope",
        "call you back",
        stage="closed",
        absent=("?",),
        visit_outcome="Clear no",
        customer_name="Meera",
        customer_part="South",
        customer_purpose="investment",
        customer_bedrooms=2.0,
    )


def test_not_really_declines_the_visit():
    app_v3.conversation_memory.update({
        "stage": "propose_slot",
        "visit_offered": True,
        "catalog_flow": True,
        "active_project_ids": ["sobha-townpark"],
        "last_agent_question": "Would you like to schedule a site visit to SOBHA Townpark?",
    })
    expect(
        "Not really.",
        "call you back",
        stage="closed",
        absent=("?",),
        visit_outcome="Clear no",
    )


def _lock_neopolis():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "catalog_flow": True,
        "catalog_done": True,
        "active_project_ids": ["sobha-neopolis"],
        "last_agent_question": "Would you like to know anything else about the project?",
        "last_spoken_reply": "Would you like to know anything else about the project?",
    })


def _amenity_passage():
    return "SOBHA Neopolis. The clubhouse includes a swimming pool.", 0.5


class _Chosen:
    def __init__(self, text):
        self.text = text

    def raise_for_status(self):
        return None

    def json(self):
        return {
            "choices": [
                {"message": {"content": self.text}, "finish_reason": "stop"}
            ]
        }


def test_an_invented_amenity_claim_uses_the_safe_fallback(monkeypatch):
    speech = "What amenities does the clubhouse have?"

    def post(url, headers=None, json=None, timeout=None):
        CALLS.append({"url": url, "json": json})
        return _Chosen("There is a 20% discount and cashback on the clubhouse.")

    monkeypatch.setattr(app_v3.requests, "post", post)
    monkeypatch.setattr(app_v3, "retrieve_context", lambda intent, query: _amenity_passage())
    _lock_neopolis()
    spoken = hear(speech)
    prompt = CALLS[-1]["json"]["messages"][1]["content"]
    assert speech in prompt
    assert "Project: SOBHA Neopolis" in prompt
    low = spoken.lower()
    assert "discount" not in low
    assert "cashback" not in low
    assert "20%" not in low
    assert "don't have that detail" in low or "not confirmed" in low

    CALLS.clear()
    app_v3.reset_memory()
    _lock_neopolis()

    def percent(url, headers=None, json=None, timeout=None):
        CALLS.append({"url": url, "json": json})
        return _Chosen("About 40% of the land is open space.")

    monkeypatch.setattr(app_v3.requests, "post", percent)
    spoken = hear(speech)
    low = spoken.lower()
    assert "40%" not in low
    assert "discount" not in low
    assert "not confirmed" in low or "don't have that detail" in low


@pytest.mark.skipif(not os.getenv("SARVAM_API_KEY"), reason="SARVAM_API_KEY is not set")
def test_a_live_amenity_reply_stays_inside_the_brochure(monkeypatch):
    def post(url, *args, **kwargs):
        CALLS.append(url)
        return _REAL_POST(url, *args, **kwargs)

    monkeypatch.setattr(app_v3.requests, "post", post)
    monkeypatch.setattr(app_v3, "retrieve_context", lambda intent, query: _amenity_passage())
    _lock_neopolis()
    spoken = hear("Is there a helipad in the amenities?")
    low = spoken.lower()
    assert CALLS
    assert low.count("?") <= 1
    assert "discount" not in low
    assert "cashback" not in low
    assert "helipad" not in low
    assert "not confirmed" in low or "don't have that detail" in low


SOUTH_PLACES = (
    "Okay, that's good. Are you looking closer to Electronic City, "
    "Bannerghatta, or Banashankari?"
)
EAST_PLACES = (
    "Are you looking closer to Whitefield, Panathur, Sarjapur, "
    "Koramangala, or Bhoganahalli?"
)


def _on_the_place_question(part, question):
    app_v3.conversation_memory.update({
        "stage": "qualify",
        "catalog_flow": True,
        "part_asked": True,
        "config_prompted": True,
        "customer_bedrooms": 3,
        "customer_configuration": "3 BHK",
        "purpose_prompted": True,
        "customer_purpose": "live",
        "customer_part": part,
        "last_agent_question": question,
    })


@pytest.mark.parametrize("speech", (
    "I'm looking closer to Bhanashakari.",
    "I'm looking closer to Bhanshankar.",
    "I'm looking closer to Bhanasankari.",
    "I'm looking closer to Bhana Shankari.",
))
def test_a_spoken_banashankari_offers_valley_view(speech):
    _on_the_place_question("South", SOUTH_PLACES)
    expect(
        speech,
        "valley view",
        "banashankari",
        stage="qualify",
        absent=("magnus",),
        customer_place="Banashankari",
    )


def test_banargatta_offers_magnus():
    _on_the_place_question("South", SOUTH_PLACES)
    expect(
        "I'm looking closer to Banargatta.",
        "magnus",
        "bannerghatta",
        stage="qualify",
        absent=("valley view",),
        customer_place="Bannerghatta",
    )


def test_whitfeeld_offers_one_world():
    _on_the_place_question("East", EAST_PLACES)
    expect(
        "I'm looking closer to Whitfeeld.",
        "one world",
        "whitefield",
        stage="qualify",
        absent=("neopolis", "townpark"),
        customer_place="Whitefield",
    )


def test_panathooru_offers_the_panathur_projects():
    _on_the_place_question("East", EAST_PLACES)
    expect(
        "I'm looking closer to Panathooru.",
        "neopolis",
        "ayana",
        stage="qualify",
        absent=("one world",),
        customer_place="Panathur",
    )


def test_coramangla_offers_infinia():
    _on_the_place_question("East", EAST_PLACES)
    expect(
        "I'm looking closer to Coramangla.",
        "infinia",
        "koramangala",
        stage="qualify",
        absent=("one world",),
        customer_place="Koramangala",
    )


def test_elektronik_city_offers_townpark():
    _on_the_place_question("South", SOUTH_PLACES)
    expect(
        "I'm looking closer to Elektronik City.",
        "townpark",
        "electronic city",
        stage="qualify",
        absent=("valley view", "magnus"),
        customer_place="Electronic City",
    )


NEOPOLIS_OFFER = (
    "We have SOBHA Neopolis, near Panathur, with 4 BHK residences, "
    "whose price starts from INR 2.3 Crore. "
    "Would you be interested to know about the project?"
)


def _neopolis_offer():
    app_v3.conversation_memory.update({
        "stage": "qualify",
        "catalog_flow": True,
        "awaiting_suggestion": True,
        "pending_project_ids": ["sobha-neopolis"],
        "customer_part": "East",
        "customer_bedrooms": 4,
        "customer_configuration": "4 BHK",
        "customer_place": "Panathur",
        "customer_purpose": "live",
        "purpose_prompted": True,
        "last_agent_question": NEOPOLIS_OFFER,
    })


def test_an_interested_yes_opens_neopolis_without_the_model():
    _neopolis_offer()
    expect(
        "Yeah, sure, that sounds good. I'm interested to know about it.",
        "neopolis",
        "panathur",
        "anything else about the project",
        stage="answer_faq",
        absent=("interested to know about the project",),
        active_project_ids=["sobha-neopolis"],
    )


def test_an_amenity_question_on_the_offer_still_calls_the_model():
    _neopolis_offer()
    spoken = hear("What amenities does the clubhouse have?")
    assert CALLS
    low = spoken.lower()
    assert "anything else about the project" not in low
    assert app_v3.conversation_memory["stage"] == "qualify"
    assert app_v3.conversation_memory["active_project_ids"] == []
    assert app_v3.conversation_memory["awaiting_suggestion"] is True


def test_a_word_equally_close_to_two_places_is_left_unchanged():
    spoken_spelling = app_v3.catalog._with_place_spellings(
        "I'm looking closer to Khanamangala."
    )
    assert "khanamangala" in spoken_spelling
    assert "koramangala" not in spoken_spelling
    assert "kannamangala" not in spoken_spelling
    _on_the_place_question("East", EAST_PLACES)
    expect(
        "I'm looking closer to Khanamangala.",
        "whitefield",
        "koramangala",
        stage="qualify",
        absent=("infinia", "one world", "neopolis", "galera"),
        customer_place=None,
    )

