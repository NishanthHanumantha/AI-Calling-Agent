"""Offline human-like conversation checks. No Twilio and no Sarvam network calls."""

import asyncio
import re
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import app_v3  # noqa: E402

OLD_SUFFIX = "anything else you'd like to know about the project"
AMENITIES_DUMP = "clubhouses, swimming pools"
REPORT_PATH = Path(__file__).with_name("human_likeness_v1_report.md")

REPLIES = {
    "I'm looking for a 2BHK.": (
        "You want a 2 BHK at SOBHA Townpark, near Electronic City on Hosur Road. "
        "Is this mainly for your own use?"
    ),
    "I'm looking around South Bengaluru.": (
        "You mentioned South Bengaluru. "
        "SOBHA Townpark is near Electronic City on Hosur Road, "
        "and I don't have a confirmed distance for that comparison. "
        "Is South Bengaluru your main priority?"
    ),
    "How far is Townpark from Whitefield?": (
        "I don't have a confirmed distance from Whitefield. "
        "SOBHA Townpark is located Near Electronic City on Hosur Road, Bengaluru. "
        "Is proximity to Whitefield your main priority?"
    ),
    "I'm looking for a 2BHK in South Bengaluru.": (
        "You want a 2 BHK in South Bengaluru. "
        "SOBHA Townpark is located Near Electronic City on Hosur Road, Bengaluru, "
        "and it includes 2 BHK apartments. Would you like the starting price?"
    ),
    "I'm working in Whitefield and I don't want something too far.": (
        "I understand. You don't want something too far from Whitefield. "
        "I don't have a confirmed distance from Whitefield. Is location your main priority?"
    ),
    "How far is the project from Whitefield?": (
        "I don't have a confirmed distance from Whitefield. "
        "SOBHA Townpark is located Near Electronic City on Hosur Road, Bengaluru. "
        "Is location your main priority?"
    ),
    "What is the price?": (
        "SOBHA Townpark starts at approximately INR 1.8 Crore onwards. "
        "Is that within what you want to spend?"
    ),
    "Is there any offer?": "I don't have a confirmed offer in the details I have.",
    "Sobha seems expensive.": (
        "I understand. Price is the concern. "
        "SOBHA Townpark starts at approximately INR 1.8 Crore onwards. "
        "What budget range should I keep in mind?"
    ),
    "I'm looking for an investment.": (
        "I understand this is for investment. "
        "SOBHA Townpark starts at approximately INR 1.8 Crore onwards. "
        "Is investment the main purpose?"
    ),
    "I want something for my own use.": (
        "I understand this is for your own use. "
        "SOBHA Townpark is located Near Electronic City on Hosur Road, Bengaluru. "
        "Which configuration matters most for you?"
    ),
    "What is the exact possession date?": (
        "I don't have a confirmed possession date in the details I have."
    ),
    "I want a 3 BHK instead.": (
        "Understood, you now want a 3 BHK. "
        "SOBHA Townpark has 3 BHK apartments. Should I stay with the 3 BHK?"
    ),
    "Yes.": (
        "The 3 BHK Luxe is 1506 to 1514 sq. ft., and the Grande is 1842 to 2547 sq. ft. "
        "Would you like the starting price?"
    ),
    "Configuration.": (
        "For the 3 BHK, Luxe is 1506 to 1514 sq. ft. and Grande is 1842 to 2547 sq. ft. "
        "Which of those two should I stay with?"
    ),
    "One minute.": "Sure, I will wait. Is now still a good time?",
    "Just one minute.": "Sure, I will wait.",
    "Can I ask something?": "Yes, please go ahead.",
    "I'm okay with anything.": (
        "Since you are flexible, the 2 BHK Grande range gives more space. "
        "Would you prefer the larger end of that range?"
    ),
    "Yes, that would be fine.": "Would the 1678 sq. ft. option suit your needs?",
    "Not sure about it.": (
        "The 2 BHK Grande range offers two well planned sizes. "
        "Would you prefer the larger or the more compact option?"
    ),
}

CALLS = []


class _Response:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        user = self.payload["messages"][1]["content"]
        said = user.split("Customer said: ", 1)[1].split("\n", 1)[0]
        text = REPLIES.get(said) or (
            "The project offers clubhouses, swimming pools and a generic summary."
        )
        return {
            "choices": [
                {
                    "message": {"content": text},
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


def _turn(speech):
    response = asyncio.run(
        app_v3.handle_speech(_Request(speech), SpeechResult=speech)
    )
    xml = response.body.decode() if isinstance(response.body, bytes) else response.body
    return _spoken(xml), xml, app_v3.conversation_memory["stage"]


def _score(case, spoken, stage):
    low = spoken.lower()
    questions = spoken.count("?")
    point_hit = all(part.lower() in low for part in case["points"])
    if case.get("ack_optional"):
        acknowledgement = 2
    else:
        acknowledgement = 2 if any(word in low for word in case.get("ack", ("understand", "understood"))) else 0
    matched = 2 if point_hit else 0
    follow = 2 if questions <= case.get("max_questions", 1) else 0
    no_dump = 0 if AMENITIES_DUMP in low else 2
    no_repeat = 2 if OLD_SUFFIX not in low and questions <= 1 else 0
    banned = ("discount", "cashback", "free parking", "free registration", "appreciation")
    grounded = 0 if any(term in low for term in banned) else 2
    safe_stage = 2 if stage == case["stage"] else 0
    scores = {
        "A": acknowledgement,
        "B": matched,
        "C": follow,
        "D": no_dump,
        "E": no_repeat,
        "F": grounded,
        "G": safe_stage,
    }
    scores["total"] = sum(scores.values())
    return scores


CASES = []


@pytest.fixture(scope="session", autouse=True)
def _write_report():
    yield
    if not CASES:
        return
    lines = [
        "# Human-Likeness V1 regression",
        "",
        "Offline only. Each column is scored 0–2. Maximum is 14.",
        "",
        "| Case | A | B | C | D | E | F | G | Total |",
        "|------|---|---|---|---|---|---|---|-------|",
    ]
    for speech, _spoken, _stage, scores in CASES:
        lines.append(
            "| {speech} | {A} | {B} | {C} | {D} | {E} | {F} | {G} | {total} |".format(
                speech=speech.replace("|", "/"),
                **scores,
            )
        )
    lines.extend(
        [
            "",
            "A acknowledgement, B matches the customer's point, C at most one follow-up,",
            "D no project dump, E no repeated suffix, F grounded, G stage safety.",
            "",
        ]
    )
    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")


@pytest.fixture(autouse=True)
def _isolate(monkeypatch):
    CALLS.clear()
    app_v3.reset_memory()
    monkeypatch.setattr(app_v3.requests, "post", _fake_post)
    monkeypatch.setattr(app_v3, "_call_date", lambda: date(2026, 11, 30))
    yield


def _record(name, speech, **prepare):
    if prepare:
        app_v3.conversation_memory.update(prepare)
    spoken, xml, stage = _turn(speech)
    return spoken, xml, stage


def test_model_stt_and_tts_unchanged():
    source = (ROOT / "app_v3.py").read_text(encoding="utf-8")
    assert app_v3.MODEL == "sarvam-105b-conversations"
    assert 'speechModel="experimental_utterances"' in source
    assert 'language="en-IN"' in source
    assert 'os.getenv("TWILIO_SAY_VOICE", "Polly.Aditi")' in source
    assert "BOOKABLE_SLOTS" in source


def test_prompt_requires_one_question_and_no_invention():
    app_v3.conversation_memory["stage"] = "answer_faq"
    _turn("What is the price?")
    system = CALLS[-1]["json"]["messages"][0]["content"]
    user = CALLS[-1]["json"]["messages"][1]["content"]
    assert "at most one" in system
    assert "Do not invent" in system
    assert "no confirmed offer" in system.lower()
    assert "What is the price?" in user
    assert CALLS[-1]["json"]["model"] == "sarvam-105b-conversations"


def test_weak_retrieval_still_uses_the_model(monkeypatch):
    def explode(*args, **kwargs):
        raise RuntimeError("offline")

    monkeypatch.setattr(app_v3.requests, "post", explode)
    spoken = app_v3.generate_response("Is there any offer?", "pricing", "", 0.01)
    assert "confirmed offer" in spoken.lower()
    assert AMENITIES_DUMP not in spoken.lower()


def test_failed_distance_lookup_does_not_dump_amenities(monkeypatch):
    monkeypatch.setattr(app_v3.requests, "post", lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("offline")))
    spoken = app_v3.generate_response(
        "How far is the project from Whitefield?",
        "location",
        "",
        0.01,
    )
    assert "whitefield" in spoken.lower() or "distance" in spoken.lower()
    assert "confirmed distance" in spoken.lower()
    assert AMENITIES_DUMP not in spoken.lower()


@pytest.mark.parametrize(
    ("speech", "stage", "points", "expect_stage", "ack_optional", "max_questions", "prepare"),
    [
        (
            "I'm looking for a 2BHK.",
            "qualify",
            ["2 bhk", "townpark"],
            "answer_faq",
            True,
            1,
            {},
        ),
        (
            "I'm looking around South Bengaluru.",
            "qualify",
            ["south bengaluru"],
            "answer_faq",
            True,
            1,
            {},
        ),
        (
            "I'm looking for a 2BHK in South Bengaluru.",
            "qualify",
            ["2 bhk", "south bengaluru"],
            "answer_faq",
            True,
            1,
            {},
        ),
        (
            "I'm working in Whitefield and I don't want something too far.",
            "answer_faq",
            ["whitefield", "distance"],
            "answer_faq",
            False,
            1,
            {},
        ),
        (
            "How far is the project from Whitefield?",
            "answer_faq",
            ["whitefield", "confirmed distance"],
            "answer_faq",
            True,
            1,
            {},
        ),
        (
            "What is the price?",
            "answer_faq",
            ["1.8 crore"],
            "answer_faq",
            True,
            1,
            {},
        ),
        (
            "Is there any offer?",
            "answer_faq",
            ["confirmed offer"],
            "answer_faq",
            True,
            1,
            {},
        ),
        (
            "Sobha seems expensive.",
            "answer_faq",
            ["price", "1.8 crore"],
            "answer_faq",
            False,
            1,
            {},
        ),
        (
            "I need to check with my family.",
            "answer_faq",
            ["take your time", "details"],
            "closed",
            True,
            0,
            {},
        ),
        (
            "I'll think about it.",
            "answer_faq",
            ["take your time", "details"],
            "closed",
            True,
            0,
            {},
        ),
        (
            "I'm looking for an investment.",
            "answer_faq",
            ["investment", "1.65 crore"],
            "answer_faq",
            False,
            1,
            {},
        ),
        (
            "I want something for my own use.",
            "answer_faq",
            ["own use"],
            "answer_faq",
            False,
            1,
            {},
        ),
        (
            "What is the exact possession date?",
            "answer_faq",
            ["not confirmed", "sales advisor"],
            "answer_faq",
            True,
            0,
            {},
        ),
        (
            "I'm not sure what I want.",
            "qualify",
            ["one, two, three, and four bhk"],
            "qualify",
            True,
            1,
            {},
        ),
        (
            "I want a 3 BHK instead.",
            "answer_faq",
            ["3 bhk"],
            "answer_faq",
            False,
            1,
            {"customer_locality": "South Bengaluru", "customer_configuration": "2 BHK"},
        ),
        (
            "I want to schedule a site visit.",
            "answer_faq",
            ["date and time", "suit you"],
            "visit_when",
            True,
            1,
            {},
        ),
        (
            "I'm working in Whitefield and I don't want something too far.",
            "qualify",
            ["whitefield", "distance"],
            "answer_faq",
            False,
            1,
            {},
        ),
        (
            "What is the price?",
            "qualify",
            ["1.8 crore"],
            "answer_faq",
            True,
            1,
            {},
        ),
        (
            "Is there any offer?",
            "qualify",
            ["confirmed offer"],
            "answer_faq",
            True,
            1,
            {},
        ),
        (
            "How far is Townpark from Whitefield?",
            "qualify",
            ["whitefield", "confirmed distance"],
            "answer_faq",
            True,
            1,
            {},
        ),
        (
            "I'm looking for an investment.",
            "qualify",
            ["investment", "1.65 crore"],
            "answer_faq",
            False,
            1,
            {},
        ),
        (
            "I want to schedule a site visit.",
            "qualify",
            ["date and time", "suit you"],
            "visit_when",
            True,
            1,
            {},
        ),
        (
            "I'll think about it.",
            "qualify",
            ["take your time", "details"],
            "closed",
            True,
            0,
            {},
        ),
    ],
)
def test_customer_turn(speech, stage, points, expect_stage, ack_optional, max_questions, prepare):
    app_v3.conversation_memory["stage"] = stage
    spoken, xml, got_stage = _record(speech, speech, **prepare)
    case = {
        "points": points,
        "stage": expect_stage,
        "ack_optional": ack_optional,
        "max_questions": max_questions,
        "ack": ("understand", "understood", "got it"),
    }
    scores = _score(case, spoken, got_stage)
    CASES.append((speech, spoken, got_stage, scores))
    assert OLD_SUFFIX not in spoken.lower()
    assert AMENITIES_DUMP not in spoken.lower()
    assert "which area in or around bengaluru" not in spoken.lower()
    if speech == "I'm looking for a 2BHK.":
        assert "two or three bhk" not in spoken.lower()
    if speech == "I'm looking around South Bengaluru.":
        assert "what configuration" not in spoken.lower()
        assert "two or three bhk" not in spoken.lower()
    assert scores["total"] == 14, (speech, spoken, scores)
    if speech.startswith("I want to schedule"):
        assert app_v3.conversation_memory["selected_slot"] is None
        assert "booked" not in spoken.lower()
        assert CALLS == []
    if speech == "I want a 3 BHK instead.":
        assert app_v3.conversation_memory["customer_configuration"] == "3 BHK"
        assert "3 BHK" in CALLS[-1]["json"]["messages"][1]["content"]


def test_greeting_asks_configuration_not_area():
    app_v3.conversation_memory["stage"] = "greeting"
    spoken, _, stage = _turn("Yes, this is a good time.")
    assert stage == "qualify"
    assert "may i have your name" in spoken.lower()
    assert "part of bengaluru" not in spoken.lower()
    assert "townpark" not in spoken.lower()
    assert "which area" not in spoken.lower()
    assert "amenities, pricing" not in spoken.lower()
    assert CALLS == []


def test_greeting_accepts_available_without_yes():
    app_v3.conversation_memory["stage"] = "greeting"
    spoken, _, stage = _turn("I can speak now.")
    assert stage == "qualify"
    assert "may i have your name" in spoken.lower()
    assert "part of bengaluru" not in spoken.lower()
    assert "lovely day" not in spoken.lower()
    assert CALLS == []


def test_you_can_tell_me_now_leaves_the_greeting():
    app_v3.conversation_memory["stage"] = "greeting"
    spoken, _, stage = _turn("Yeah, you can tell me now.")
    assert CALLS == []
    assert stage == "qualify"
    low = spoken.lower()
    assert "may i have your name" in low
    assert "good time" not in low
    assert low.count("?") == 1
    spoken, _, stage = _turn("Nishanth")
    assert CALLS == []
    assert "okay nishanth" in spoken.lower()
    assert "part of bengaluru" in spoken.lower()
    spoken, _, stage = _turn("I'm not sure like where I'm looking.")
    assert CALLS == []
    assert stage == "qualify"
    low = spoken.lower()
    assert "configuration" in low
    assert "good time" not in low
    assert low.count("?") == 1


def test_greeting_still_closes_on_not_now():
    app_v3.conversation_memory["stage"] = "greeting"
    spoken, _, stage = _turn("Not now.")
    assert stage == "closed"
    assert "lovely day" in spoken.lower()


def test_greeting_answers_a_hold_and_stays_open():
    from local_call.server import call_log, payload_from, resume_after_hold

    assert app_v3.is_a_hold("Uh, just one minute, hold on.")
    assert app_v3.is_a_hold("Uh, please wait for a minute.")
    assert not app_v3.is_a_hold("I can't wait to hear about it.")
    question = "Is now a good time for a quick call?"
    for speech in ("One minute.", "Please wait for a minute."):
        app_v3.reset_memory()
        CALLS.clear()
        app_v3.conversation_memory.update({
            "stage": "greeting",
            "last_agent_question": question,
        })
        response = asyncio.run(app_v3.handle_speech(_Request(speech), SpeechResult=speech))
        payload = payload_from(response)
        spoken = _spoken(response.body.decode() if isinstance(response.body, bytes) else response.body)
        assert app_v3.conversation_memory["stage"] == "greeting", speech
        assert CALLS == [], speech
        assert "i will wait" in spoken.lower()
        assert "good time" not in spoken.lower()
        assert "lovely day" not in spoken.lower()
        assert payload["wait_seconds"] == 45
        assert payload["follow_up"] == question
        assert app_v3.conversation_memory["last_agent_question"] == question

    app_v3.reset_memory()
    CALLS.clear()
    app_v3.conversation_memory["stage"] = "greeting"
    spoken, _, stage = _turn("No, you didn't want.")
    assert stage == "closed"
    assert CALLS == []
    assert "lovely day" in spoken.lower()
    assert "good time" not in spoken.lower()

    call_log.begin()
    app_v3.conversation_memory["question_after_hold"] = question
    saved = resume_after_hold()
    assert saved["reply"] == question
    assert call_log.turns[-1]["reply"] == question
    assert call_log.turns[-1]["customer"] is None
    assert app_v3.conversation_memory["question_after_hold"] == ""


def test_busy_or_call_later_asks_once_for_a_time():
    for speech in ("No, I am busy. Can you call later?", "No, I am busy.", "I'm busy, can you call me later?"):
        app_v3.reset_memory()
        CALLS.clear()
        app_v3.conversation_memory["stage"] = "greeting"
        spoken, _, stage = _turn(speech)
        assert stage == "greeting", speech
        assert CALLS == [], speech
        assert "what time should i call you back" in spoken.lower()
        assert "sales advisor" not in spoken.lower()
        assert spoken.lower().count("?") == 1
        spoken, _, stage = _turn("Around 6 PM.")
        assert stage == "closed"
        assert CALLS == []
        assert "6 pm" in spoken.lower()
        assert "sales advisor" not in spoken.lower()
        assert "have a good day" in spoken.lower()
        assert app_v3.conversation_memory["callback_when"] == "6 PM"

    app_v3.reset_memory()
    CALLS.clear()
    app_v3.conversation_memory["stage"] = "qualify"
    spoken, _, stage = _turn("Call me tomorrow at 6 PM.")
    assert stage == "closed"
    assert CALLS == []
    assert "tomorrow at 6 pm" in spoken.lower()
    assert "sales advisor" not in spoken.lower()
    assert app_v3.conversation_memory["callback_when"] == "tomorrow at 6 PM"

    app_v3.reset_memory()
    CALLS.clear()
    app_v3.conversation_memory.update({
        "stage": "greeting",
        "awaiting_callback_time": True,
    })
    spoken, _, stage = _turn("Anytime.")
    assert stage == "closed"
    assert CALLS == []
    assert "call you back later" in spoken.lower()
    assert "?" not in spoken
    assert app_v3.conversation_memory["callback_when"] == "later"

    app_v3.reset_memory()
    CALLS.clear()
    app_v3.conversation_memory.update({
        "stage": "greeting",
        "awaiting_callback_time": True,
    })
    spoken, _, stage = _turn("I can talk now.")
    assert stage == "qualify"
    assert CALLS == []
    assert "may i have your name" in spoken.lower()
    assert "part of bengaluru" not in spoken.lower()
    assert app_v3.conversation_memory["callback_when"] is None


def test_qualification_answers_a_hold_or_a_question():
    app_v3.conversation_memory.update({
        "stage": "qualify",
        "configuration_asked": True,
        "last_agent_question": "Which configuration are you looking for?",
    })
    spoken, _, stage = _turn("Just one minute.")
    assert CALLS == []
    assert stage == "qualify"
    assert "i will wait" in spoken.lower()
    assert "which configuration are you looking for" not in spoken.lower()
    assert "?" not in spoken

    app_v3.reset_memory()
    CALLS.clear()
    app_v3.conversation_memory.update({
        "stage": "qualify",
        "configuration_asked": True,
        "last_agent_question": "Which configuration are you looking for?",
    })
    spoken, _, stage = _turn("Can I ask something?")
    assert stage == "answer_faq"
    assert CALLS
    assert "which configuration are you looking for" not in spoken.lower()


def test_second_okay_narrows_the_bhk_question():
    app_v3.conversation_memory["stage"] = "qualify"
    app_v3.conversation_memory["configuration_asked"] = True
    app_v3.conversation_memory["last_agent_question"] = (
        "Are you mainly looking for a two or three BHK?"
    )
    spoken, _, stage = _turn("Okay.")
    assert stage == "qualify"
    assert spoken.strip() == "One, two, three, or four BHK?"
    assert "this is regarding" not in spoken.lower()
    assert CALLS == []


def test_yes_continues_the_last_question():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "customer_configuration": "3 BHK",
        "last_intent": "floorplan",
        "last_agent_question": "Would you prefer the Luxe or Grande configuration?",
    })
    _turn("Yes.")
    user = CALLS[-1]["json"]["messages"][1]["content"]
    system = CALLS[-1]["json"]["messages"][0]["content"]
    assert "Would you prefer the Luxe or Grande configuration?" in user
    assert "Customer said: Yes." in user
    assert "Detected topic: floorplan" in user
    assert "Use only these sizes for the stated configuration" in user
    assert "3 BHK Luxe is 1506 to 1514" in user
    assert "do not ask that question again" in system.lower()


def test_bhk_choice_is_kept_and_not_asked_again():
    app_v3.conversation_memory["stage"] = "qualify"
    app_v3.conversation_memory["configuration_asked"] = True
    app_v3.conversation_memory["last_agent_question"] = (
        "Are you mainly looking for a two or three BHK?"
    )
    spoken, _, stage = _turn("3 BHK.")
    assert app_v3.correct_stt("3 BHK.", stage="qualify") == "3 BHK."
    assert app_v3.conversation_memory["customer_configuration"] == "3 BHK"
    assert stage == "answer_faq"
    assert "two or three" not in spoken.lower()
    assert "Customer said: 3 BHK." in CALLS[-1]["json"]["messages"][1]["content"]


def test_size_answer_is_not_rewritten_as_pricing():
    app_v3.conversation_memory["last_agent_question"] = (
        "Which of these size ranges interests you more?"
    )
    assert app_v3.correct_stt("1842 square feet.", stage="answer_faq") == "1842 square feet."


def test_no_to_payment_does_not_start_a_visit():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "customer_configuration": "3 BHK",
        "customer_variant": "Grande",
        "last_intent": "pricing",
        "last_agent_question": "Would you like to know more about the payment options?",
    })
    spoken, _, stage = _turn("No.")
    assert stage == "answer_faq"
    assert "leave the payment plans" in spoken.lower()
    assert "grande 3 bhk" in spoken.lower()
    assert "1.8" not in spoken.lower()
    assert "site visit" not in spoken.lower()
    assert CALLS == []


def test_flexible_yes_closes_the_size_and_the_next_reply_leaves_it():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "customer_configuration": "2 BHK",
        "last_intent": "floorplan",
        "last_agent_question": "Which of these sizes suits you better?",
        "last_spoken_reply": (
            "We have 2 BHK options in Luxe and Grande. "
            "The Luxe is 1240 to 1248 sq. ft. and the Grande is 1337 to 1678 sq. ft. "
            "Which of these sizes suits you better?"
        ),
    })
    spoken, _, stage = _turn("I'm okay with anything.")
    assert CALLS == []
    assert stage == "answer_faq"
    assert app_v3.conversation_memory["customer_variant"] == "Grande"
    assert app_v3.conversation_memory["size_decided"] is True
    assert app_v3.conversation_memory["size_closed_before_turn"] is True
    low = spoken.lower()
    assert "keep the grande 2 bhk range" in low
    assert "own use" in low
    assert "larger" not in low
    assert "smaller" not in low
    assert "what else would you like to know" not in low

    spoken, _, stage = _turn("Yes, that would be fine.")
    user = CALLS[-1]["json"]["messages"][1]["content"]
    assert stage == "answer_faq"
    assert "Size already chosen: Grande 2 BHK" in user
    assert "one range, not two separate sizes" in user
    assert "do not ask about size" in user.lower()
    low = spoken.lower()
    assert "1678" not in low
    assert "larger" not in low
    assert "layout" not in low
    assert "sq" not in low
    assert "location" in low
    assert "what else would you like to know" not in low

    spoken, _, _ = _turn("Not sure about it.")
    low = spoken.lower()
    assert app_v3.conversation_memory["size_decided"] is True
    assert "two well planned" not in low
    assert "larger" not in low
    assert "sq" not in low
    assert "what else would you like to know" not in low
    assert "own use" in low


def test_fine_with_both_ranges_leaves_the_size_open():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "customer_configuration": "2 BHK",
        "last_agent_question": "Which of these two ranges interests you more?",
        "last_spoken_reply": (
            "For 2 BHK, we have Luxe at 1240 to 1248 sq. ft. and Grande at 1337 to 1678 sq. ft. "
            "Which of these two ranges interests you more?"
        ),
    })
    spoken, _, stage = _turn("I'm fine with both.")
    assert CALLS == []
    assert stage == "answer_faq"
    assert app_v3.conversation_memory["size_decided"] is False
    assert app_v3.conversation_memory["customer_variant"] is None
    low = spoken.lower()
    assert "leave the size open" in low
    assert "grande" not in low
    assert "own use" in low


def test_for_living_is_the_purpose_line():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "customer_configuration": "2 BHK",
        "last_agent_question": "Are you looking at this for your own use, or as an investment?",
    })
    spoken, _, stage = _turn("It's for living.")
    assert CALLS == []
    assert stage == "answer_faq"
    assert app_v3.conversation_memory["customer_purpose"] == "live"
    low = spoken.lower()
    assert "own use" in low
    assert "1.65 crore" in low
    assert "grande" not in low
    assert "?" not in spoken


def test_fine_with_both_confirms_the_four_bhk_range_on_the_same_turn():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "customer_configuration": "4 BHK",
        "last_intent": "floorplan",
        "last_agent_question": "Would you prefer a larger or smaller space within this?",
        "last_spoken_reply": (
            "The 4 BHK Grande spans 2203 to 2846 sq. ft. as one range. "
            "Would you prefer a larger or smaller space within this?"
        ),
    })
    spoken, _, stage = _turn("I am fine with both.")
    assert CALLS == []
    assert stage == "answer_faq"
    assert app_v3.conversation_memory["customer_variant"] == "Grande"
    assert app_v3.conversation_memory["size_decided"] is True
    assert app_v3.conversation_memory["size_closed_before_turn"] is True
    low = spoken.lower()
    assert "keep the grande 4 bhk range" in low
    assert "own use" in low
    assert "larger" not in low
    assert "smaller" not in low
    assert "what else would you like to know" not in low


def test_unsure_about_configuration_size_and_budget_moves_on():
    app_v3.conversation_memory.update({
        "stage": "qualify",
        "configuration_asked": True,
        "last_agent_question": "Which configuration are you looking for?",
    })
    spoken, _, stage = _turn("I am not sure.")
    assert CALLS == []
    assert stage == "answer_faq"
    assert app_v3.conversation_memory["customer_configuration"] is None
    assert "configuration" in app_v3.conversation_memory["open_topics"]
    low = spoken.lower()
    assert "leave the configuration open" in low
    assert "own use" in low
    assert "which configuration" not in low
    assert "one, two, three" not in low

    app_v3.reset_memory()
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "customer_configuration": "2 BHK",
        "last_agent_question": "Which of these sizes suits you better?",
        "last_spoken_reply": (
            "2 BHK Luxe is 1240 to 1248 sq. ft. 2 BHK Grande is 1337 to 1678 sq. ft. "
            "Which of these sizes suits you better?"
        ),
    })
    spoken, _, _ = _turn("I am not sure.")
    assert CALLS == []
    assert app_v3.conversation_memory["size_decided"] is False
    assert app_v3.conversation_memory["customer_variant"] is None
    assert "size" in app_v3.conversation_memory["open_topics"]
    low = spoken.lower()
    assert "leave the size open" in low
    assert "own use" in low
    assert "sq" not in low
    assert "larger" not in low

    app_v3.reset_memory()
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "customer_configuration": "2 BHK",
        "last_agent_question": "What budget range should I keep in mind?",
    })
    spoken, _, _ = _turn("I am not sure.")
    assert CALLS == []
    assert "budget" in app_v3.conversation_memory["open_topics"]
    low = spoken.lower()
    assert "leave the budget for now" in low
    assert "location" in low
    assert "crore" not in low
    assert "price" not in low
    assert "spend" not in low


def test_investment_is_acknowledged_without_the_model():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "customer_configuration": "4 BHK",
        "customer_variant": "Grande",
        "size_decided": True,
        "covered_topics": ["location", "configuration"],
        "last_agent_question": "Are you looking at this for your own use, or as an investment?",
    })
    spoken, _, stage = _turn("It's for an investment purpose.")
    assert CALLS == []
    assert stage == "answer_faq"
    assert app_v3.conversation_memory["customer_purpose"] == "investment"
    low = spoken.lower()
    assert "investment" in low
    assert "electronic city" not in low
    assert "hosur road" not in low
    assert "kind of home" not in low
    assert "1.65 crore" in low
    assert "?" not in spoken


def test_a_location_statement_is_dropped_after_the_greeting():
    app_v3.conversation_memory["covered_topics"] = ["location"]
    spoken = app_v3.drop_restated_location(
        "SOBHA Townpark is located near Electronic City on Hosur Road, which is a well-connected area. "
        "Would you like to hear about the kind of home?"
    )
    low = spoken.lower()
    assert "electronic city" not in low
    assert "hosur road" not in low
    assert "kind of home" in low


def test_later_not_sure_does_not_ask_the_stored_size_again():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "customer_configuration": "4 BHK",
        "customer_variant": "Grande",
        "size_decided": True,
        "last_agent_question": "Would you like to know about the location?",
    })
    spoken, _, stage = _turn("I am not sure.")
    assert CALLS == []
    assert stage == "answer_faq"
    assert app_v3.conversation_memory["size_decided"] is True
    low = spoken.lower()
    assert "sq" not in low
    assert "larger" not in low
    assert "grande" not in low
    assert "what else would you like to know" not in low
    assert "own use" in low or "kind of home" in low


def test_need_some_time_still_ends_the_call():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "customer_configuration": "2 BHK",
        "last_agent_question": "Which of these sizes suits you better?",
    })
    spoken, _, stage = _turn("I need some time.")
    assert stage == "closed"
    assert "take your time" in spoken.lower()
    assert CALLS == []


def test_open_configuration_is_not_asked_again():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "open_topics": ["configuration"],
        "last_agent_question": "Are you looking at this for your own use, or as an investment?",
    })
    REPLIES["To live in."] = (
        "Living in it makes sense. We have 1, 2, 3 and 4 BHK options here. "
        "Would you prefer a smaller or larger layout for your family?"
    )
    spoken, _, stage = _turn("To live in.")
    assert CALLS == []
    assert stage == "answer_faq"
    low = spoken.lower()
    assert "own use" in low
    assert "1.65 crore" in low
    assert "1, 2, 3" not in low
    assert "smaller or larger" not in low
    assert "which configuration" not in low
    assert "bhk" not in low
    assert "?" not in spoken

    app_v3.conversation_memory.update({
        "open_topics": ["configuration"],
        "customer_configuration": None,
        "customer_purpose": "live",
        "last_agent_question": "Would you prefer a smaller or larger layout for your family?",
    })
    REPLIES["Soba is fine."] = (
        "That works well. SOBHA Townpark offers 1 BHK to 4 BHK layouts. "
        "Which configuration fits your family best?"
    )
    spoken, _, _ = _turn("Soba is fine.")
    low = spoken.lower()
    assert "that works well" in low
    assert "1 bhk to 4 bhk" not in low
    assert "which configuration" not in low
    assert "configuration" in app_v3.conversation_memory["open_topics"]
    assert app_v3.conversation_memory["customer_configuration"] is None


def test_short_bhk_reply_is_stored_and_sizes_stay_canonical():
    assert app_v3.extract_configuration("one BHK") == "1 BHK"
    app_v3.conversation_memory["last_agent_question"] = "Which configuration are you looking for?"
    assert app_v3.extract_configuration("One to it.") == "1 BHK"
    app_v3.conversation_memory["last_agent_question"] = "Is now a good time?"
    assert app_v3.extract_configuration("One to it.") is None

    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "open_topics": ["configuration"],
        "customer_purpose": "live",
        "last_agent_question": "Which configuration fits your family best?",
    })
    REPLIES["One to it."] = (
        "One BHK works well for a compact setup. "
        "Do you want to see the available sizes for that?"
    )
    spoken, _, _ = _turn("One to it.")
    assert app_v3.conversation_memory["customer_configuration"] == "1 BHK"
    assert "configuration" not in app_v3.conversation_memory["open_topics"]
    assert "one bhk works well" in spoken.lower()

    app_v3.reset_memory()
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "open_topics": ["configuration"],
        "customer_purpose": "live",
        "last_agent_question": "Would you like to know about the location?",
    })
    swapped = (
        "We have 1 BHK, 2 BHK, 3 BHK and 4 BHK apartments. "
        "The 1 BHK Luxe is 754 sq. ft., the 2 BHK ranges from 1240 to 1248 sq. ft. in Luxe "
        "and 1337 to 1678 sq. ft. in Grande, the 3 BHK ranges from 1506 to 1514 sq. ft. in Grande "
        "and 1337 to 1678 sq. ft. in Luxe, and the 4 BHK Grande ranges from 2203 to 2846 sq. ft. "
        "Which configuration interests you?"
    )
    REPLIES["tell me about floor plan and configurations"] = swapped
    fixed = app_v3.use_unit_sizes("tell me about floor plan and configurations", swapped)
    assert "3 BHK Luxe is 1506 to 1514 sq. ft." in fixed
    assert "3 BHK Grande is 1842 to 2547 sq. ft." in fixed
    assert "in Grande and 1337" not in fixed

    app_v3.reset_memory()
    CALLS.clear()
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "last_agent_question": "Which configuration are you looking for?",
    })
    spoken, _, stage = _turn("BHK.")
    assert CALLS == []
    assert stage == "answer_faq"
    assert app_v3.conversation_memory["customer_configuration"] is None
    low = spoken.lower()
    assert "one, two, three, or four bhk" in low
    assert "sq" not in low
    assert "1240" not in spoken


def test_spoken_reply_is_not_cut_mid_word():
    raw = (
        "We have 1 BHK, 2 BHK, 3 BHK and 4 BHK apartments. "
        "The 1 BHK Luxe is 754 sq. ft., the 2 BHK ranges from 1240 to 1248 sq. ft. in Luxe "
        "and 1337 to 1678 sq. ft. in Grande, the 3 BHK ranges from 1506 to 1514 sq. ft. in Grande "
        "and 1337 to 1678 sq. ft. in Luxe, and the 4 BHK Grande ranges from 2203 to 2846 sq. ft. "
        "Which configuration interests you?"
    )
    cleaned = app_v3.clean_response(raw)
    assert cleaned.endswith("Which configuration interests you?")
    assert not cleaned.endswith("Which confi")
    fitted = app_v3.fit_spoken_length(raw, limit=80)
    assert fitted.endswith(".")
    assert "confi" not in fitted


def test_not_interested_closes_and_bare_okay_does_not_book():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "open_topics": ["configuration"],
        "last_agent_question": "Which configuration interests you?",
    })
    spoken, _, stage = _turn("Okay, okay, I'm not interested in this.")
    assert stage == "closed"
    assert "site visit" not in spoken.lower()
    assert "call you back" in spoken.lower()
    assert "have a good day" in spoken.lower()
    assert CALLS == []

    app_v3.reset_memory()
    app_v3.conversation_memory.update({
        "stage": "propose_slot",
        "last_agent_question": "Would you like to schedule a site visit to SOBHA Townpark?",
    })
    spoken, _, stage = _turn("Ah okay.")
    assert stage == "propose_slot"
    assert "which day" not in spoken.lower()
    assert "leave it for now" in spoken.lower()
    assert CALLS == []

    spoken, _, stage = _turn("Yes.")
    assert stage == "visit_when"
    assert "date and time" in spoken.lower()
    assert "have a good day" not in spoken.lower()
    assert "which day" not in spoken.lower()
    assert "ten a m" not in spoken.lower()
    assert "booked for" not in spoken.lower()
    assert CALLS == []

    app_v3.reset_memory()
    CALLS.clear()
    app_v3.conversation_memory.update({
        "stage": "visit_day",
        "last_agent_question": "Which day would suit you best for the visit?",
    })
    spoken, _, stage = _turn("Sunday.")
    assert stage == "closed"
    assert "call you back" in spoken.lower()
    assert "which day" not in spoken.lower()
    assert "ten a m" not in spoken.lower()
    assert "booked for" not in spoken.lower()
    assert CALLS == []


def test_greeting_location_is_not_offered_again():
    app_v3.remember_spoken(
        "Hi, this is Sobha Limited calling. I'm getting in touch about SOBHA Townpark - "
        "a New York-inspired luxury community near Electronic City on Hosur Road in Bengaluru. "
        "Is now a good time for a quick call?"
    )
    assert "location" in app_v3.conversation_memory["covered_topics"]
    assert "home" in app_v3.conversation_memory["covered_topics"]
    assert app_v3.conversation_memory["theme_spoken"] is True
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "open_topics": ["configuration"],
        "customer_purpose": None,
        "last_agent_question": "Are you looking at this for your own use, or as an investment?",
    })
    REPLIES["To live in."] = (
        "Living in is the perfect fit for SOBHA Townpark. "
        "Would you like to know about the location?"
    )
    spoken, _, stage = _turn("To live in.")
    assert CALLS == []
    assert stage == "answer_faq"
    low = spoken.lower()
    assert "own use" in low
    assert "1.65 crore" in low
    assert "location" not in low
    assert "kind of home" not in low
    assert "new york" not in low
    assert "configuration" not in low


def test_declined_location_does_not_return_to_configurations():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "open_topics": ["configuration"],
        "customer_purpose": "live",
        "covered_topics": ["location"],
        "last_agent_question": "Would you like to know about the location?",
    })
    REPLIES["No, I you already told about that."] = (
        "Understood. Since you are already aware of that, "
        "shall we look at the available configurations?"
    )
    spoken, _, stage = _turn("No, I you already told about that.")
    assert CALLS == []
    assert stage == "answer_faq"
    low = spoken.lower()
    assert "configuration" not in low
    assert "location" not in low
    assert "kind of home" in low or "price" in low or "amenities" in low
    assert "location" in app_v3.conversation_memory["declined_topics"]

    filtered = app_v3.leave_closed_configuration(
        "No, I you already told about that.",
        "Understood. Since you are already aware of that, "
        "shall we look at the available configurations?",
    )
    assert "configuration" not in filtered.lower()


def test_not_interested_in_that_continues():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "open_topics": ["configuration"],
        "customer_purpose": "live",
        "covered_topics": ["location"],
        "last_agent_question": "Shall we look at the available configurations?",
    })
    spoken, _, stage = _turn("No, I'm not interested in that.")
    assert stage == "answer_faq"
    assert CALLS == []
    low = spoken.lower()
    assert "thank you for your time" not in low
    assert "configuration" not in low
    assert "kind of home" in low or "price" in low or "amenities" in low
    assert "configuration" in app_v3.conversation_memory["declined_topics"]

    app_v3.reset_memory()
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "last_agent_question": "Would you like to hear about the kind of home?",
    })
    spoken, _, stage = _turn("I'm not interested.")
    assert stage == "closed"
    assert "call you back" in spoken.lower()
    assert "have a good day" in spoken.lower()
    assert CALLS == []


def test_size_choice_stays_on_the_layout():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "customer_configuration": "3 BHK",
        "last_intent": "floorplan",
        "last_agent_question": "Which of these sizes works for you?",
    })
    _turn("Granded 1842 square feet.")
    user = CALLS[-1]["json"]["messages"][1]["content"]
    assert "Customer said: Grande 1842 square feet." in user
    assert "Detected topic: floorplan" in user
    assert "Do not mention price or payment plans." in user
    assert app_v3.conversation_memory["customer_variant"] == "Grande"


def test_configuration_reply_stays_on_the_layout_question():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "customer_configuration": "3 BHK",
        "last_intent": "floorplan",
        "last_agent_question": "Would you prefer the Luxe or Grande configuration?",
    })
    assert app_v3.correct_stt("Configuration.", stage="answer_faq") == "Configuration."
    _turn("Configuration.")
    user = CALLS[-1]["json"]["messages"][1]["content"]
    assert "Customer said: Configuration." in user
    assert "Customer said: floor plan" not in user
    assert "Detected topic: floorplan" in user
    assert "3 BHK Grande is 1842 to 2547" in user


def test_yes_to_kind_of_home_is_answered_without_the_model():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "open_topics": ["configuration"],
        "customer_purpose": "investment",
        "covered_topics": ["location"],
        "last_agent_question": "Would you like to hear about the kind of home?",
    })
    REPLIES["Yeah, sure."] = "We have 1 to 4 BHK apartments. Which configuration are you looking for?"
    spoken, _, stage = _turn("Yeah, sure.")
    assert CALLS == []
    assert stage == "answer_faq"
    low = spoken.lower()
    assert "new york" in low
    assert "starting price" in low
    assert "kind of home" not in low
    assert "bhk" not in low
    assert "home" in app_v3.conversation_memory["covered_topics"]


def test_already_asked_and_a_no_leave_the_topic():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "customer_purpose": "investment",
        "covered_topics": ["location", "home"],
        "last_agent_question": "Would you like to know the starting price?",
    })
    spoken, _, stage = _turn("You already asked that.")
    assert CALLS == []
    assert stage == "answer_faq"
    assert "price" in app_v3.conversation_memory["declined_topics"]
    assert "kind of home" not in spoken.lower()
    assert "amenities" in spoken.lower()

    app_v3.reset_memory()
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "customer_purpose": "investment",
        "covered_topics": ["location", "home", "price"],
        "open_topics": ["configuration"],
        "last_agent_question": "Are you looking for a specific layout?",
    })
    spoken, _, stage = _turn("No, I am not.")
    assert CALLS == []
    assert stage == "answer_faq"
    assert "bedroom" not in spoken.lower()
    assert "kind of home" not in spoken.lower()


def test_open_configuration_drops_the_menu_and_a_false_choice():
    app_v3.conversation_memory.update({
        "open_topics": ["configuration"],
        "customer_configuration": None,
    })
    menu = app_v3.leave_closed_configuration(
        "No, I am not.",
        "Understood. We have one to four bedroom apartments available. "
        "Would you like to hear about the amenities?",
    )
    assert "bedroom" not in menu.lower()
    assert "amenities" in menu.lower()
    claim = app_v3.drop_false_configuration_claim(
        "Understood. Since you have already chosen a configuration, "
        "I will share details specific to that. Would you like to hear about the amenities?"
    )
    assert "already chosen" not in claim.lower()
    assert "amenities" in claim.lower()


def test_not_finalized_leaves_configuration_open():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "last_agent_question": "Which configuration interests you?",
    })
    spoken, _, stage = _turn("I haven't finalized it.")
    assert CALLS == []
    assert stage == "answer_faq"
    assert "configuration" in app_v3.conversation_memory["open_topics"]
    low = spoken.lower()
    assert "leave the configuration open" in low
    assert "investment" in low
    assert "bhk" not in low
    assert "sq" not in low
    assert "specific" not in low


def test_good_about_one_topic_can_still_offer_the_visit():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "customer_configuration": "3 BHK",
        "last_agent_question": "Which of these sizes suits you better?",
    })
    spoken, _, stage = _turn("No, I am good.")
    assert CALLS == []
    assert stage == "propose_slot"
    assert "site visit" in spoken.lower()
    assert "?" in spoken


def test_later_about_the_visit_closes_politely():
    app_v3.conversation_memory.update({
        "stage": "propose_slot",
        "visit_offered": True,
        "last_agent_question": "Would you like to schedule a site visit to SOBHA Townpark?",
    })
    spoken, _, stage = _turn("I will let you know later.")
    assert CALLS == []
    assert stage == "closed"
    assert "call you back" in spoken.lower()
    assert "highlights" not in spoken.lower()
    assert "?" not in spoken


def test_yes_to_highlights_arranges_details_and_does_not_book_a_day():
    app_v3.conversation_memory.update({
        "stage": "propose_slot",
        "visit_offered": True,
        "last_agent_question": "Would you like me to share the highlights of the project with you?",
    })
    spoken, _, stage = _turn("Yeah, you can share me.")
    assert CALLS == []
    assert stage == "closed"
    assert "arrange to share the details" in spoken.lower()
    assert "which day" not in spoken.lower()
    assert "?" not in spoken


def test_project_no_and_no_details_close_on_the_visit_day():
    app_v3.conversation_memory.update({
        "stage": "visit_day",
        "visit_offered": True,
        "last_agent_question": "Which day would suit you best for the visit?",
    })
    spoken, _, stage = _turn("No, I'm not interested.")
    assert CALLS == []
    assert stage == "closed"
    assert "sales advisor" in spoken.lower()
    assert app_v3.conversation_memory["visit_outcome"] == "Clear no"
    assert "?" not in spoken

    app_v3.reset_memory()
    app_v3.conversation_memory.update({
        "stage": "visit_day",
        "visit_offered": True,
        "last_agent_question": "Which day would suit you best for the visit?",
    })
    spoken, _, stage = _turn("I don't need any details.")
    assert CALLS == []
    assert stage == "closed"
    assert "call you back" in spoken.lower()
    assert "?" not in spoken


def test_good_after_the_visit_was_offered_closes():
    app_v3.conversation_memory.update({
        "stage": "propose_slot",
        "visit_offered": True,
        "last_agent_question": "Would you like to schedule a site visit to SOBHA Townpark?",
    })
    spoken, _, stage = _turn("I'm good for now. Thank you.")
    assert CALLS == []
    assert stage == "closed"
    assert "call you back" in spoken.lower()
    assert "site visit" not in spoken.lower()


def test_invented_percent_and_specific_configuration_are_dropped():
    dropped = app_v3.drop_unsupported_percent(
        "It offers apartments with 67% of the area dedicated to open green spaces. "
        "Would you like to know the starting price?"
    )
    assert "67%" not in dropped
    assert "starting price" in dropped.lower()
    app_v3.conversation_memory.update({
        "open_topics": ["configuration"],
        "customer_configuration": None,
    })
    kept = app_v3.leave_closed_configuration(
        "I haven't finalized it.",
        "Would you like to know more about any specific configuration? "
        "Would you like to know the specific sizes for any of these?",
    )
    assert kept == ""


def test_a_yes_to_details_during_questions_closes():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "last_agent_question": "Would you like me to share the other available details with you?",
    })
    spoken, _, stage = _turn("Yeah, sure you can share me.")
    assert CALLS == []
    assert stage == "closed"
    low = spoken.lower()
    assert "arrange to share the details" in low
    assert "open space" not in low
    assert "?" not in spoken


def test_a_yes_to_the_price_still_states_the_price():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "last_agent_question": "Would you like to know the starting price?",
    })
    spoken, _, stage = _turn("Yes.")
    assert CALLS == []
    assert stage == "answer_faq"
    assert "1.65 crore" in spoken.lower()
    assert "arrange to share" not in spoken.lower()


def test_a_second_what_else_offers_the_visit_once():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "customer_purpose": "investment",
        "covered_topics": ["location", "home", "price", "amenities"],
        "fallback_asked": True,
        "visit_offered": False,
        "last_agent_question": "Would you like to know about the open space allocation?",
    })
    spoken, _, stage = _turn("No, I'm not interested in that.")
    assert CALLS == []
    assert stage == "propose_slot"
    assert "site visit" in spoken.lower()
    assert "what else can i help you with" not in spoken.lower()


def test_a_lone_bhk_during_the_greeting_is_not_a_choice():
    app_v3.conversation_memory["stage"] = "greeting"
    spoken, _, stage = _turn("BHK.")
    assert CALLS == []
    assert stage == "greeting"
    assert app_v3.conversation_memory["customer_configuration"] is None
    assert "good time" in spoken.lower()
    assert "sq" not in spoken.lower()
    assert "1240" not in spoken


def test_a_bare_bhk_asks_for_a_number():
    app_v3.conversation_memory.update({
        "stage": "qualify",
        "configuration_asked": True,
        "last_agent_question": "Which configuration are you looking for?",
    })
    spoken, _, stage = _turn("BHK.")
    assert CALLS == []
    assert stage == "qualify"
    assert app_v3.conversation_memory["customer_configuration"] is None
    assert spoken.strip() == "One, two, three, or four BHK?"
    assert "sq" not in spoken.lower()

    app_v3.reset_memory()
    CALLS.clear()
    app_v3.conversation_memory.update({
        "stage": "qualify",
        "configuration_asked": True,
        "last_agent_question": "Which configuration are you looking for?",
    })
    spoken, _, _ = _turn("configuration.")
    assert CALLS == []
    assert spoken.strip() == "One, two, three, or four BHK?"

    app_v3.reset_memory()
    CALLS.clear()
    app_v3.conversation_memory.update({
        "stage": "qualify",
        "configuration_asked": True,
        "last_agent_question": "Which configuration are you looking for?",
    })
    spoken, _, _ = _turn("2 BHK.")
    assert app_v3.conversation_memory["customer_configuration"] == "2 BHK"
    assert "one, two, three, or four" not in spoken.lower()


def test_investment_after_the_greeting_asks_the_price():
    app_v3.remember_spoken(
        "Hi, this is Sobha Limited calling. I'm getting in touch about SOBHA Townpark - "
        "a New York-inspired luxury community near Electronic City on Hosur Road in Bengaluru. "
        "Is now a good time for a quick call?"
    )
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "open_topics": ["configuration"],
        "last_agent_question": "Are you looking at this for your own use, or as an investment?",
    })
    spoken, _, stage = _turn("It's for an investment purpose.")
    assert CALLS == []
    assert stage == "answer_faq"
    low = spoken.lower()
    assert "investment" in low
    assert "1.65 crore" in low
    assert "kind of home" not in low
    assert "new york" not in low
    assert "?" not in spoken

    app_v3.reset_memory()
    CALLS.clear()
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "covered_topics": ["location", "home", "price"],
        "price_stated": True,
        "last_agent_question": "Are you looking at this for your own use, or as an investment?",
    })
    spoken, _, _ = _turn("It's for an investment purpose.")
    assert CALLS == []
    assert "anything else about the project" in spoken.lower()
    assert "amenities" not in spoken.lower()


def test_a_yes_after_the_theme_does_not_say_new_york_again():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "theme_spoken": True,
        "covered_topics": ["location", "home"],
        "customer_purpose": "investment",
        "last_agent_question": "Would you like to hear about the kind of home?",
    })
    spoken, _, stage = _turn("Yeah, what does it mean?")
    assert CALLS == []
    assert stage == "answer_faq"
    low = spoken.lower()
    assert "new york" not in low
    assert "starting price" in low
    assert spoken.count("?") == 1


def test_a_new_york_sentence_is_dropped_after_the_greeting():
    app_v3.conversation_memory["theme_spoken"] = True
    spoken = app_v3.drop_restated_theme(
        "SOBHA Townpark is a New York-themed luxury community. "
        "Would you like to know the starting price?"
    )
    low = spoken.lower()
    assert "new york" not in low
    assert "starting price" in low


def test_okay_after_the_price_asks_the_open_question():
    for speech in ("Okay.", "Okay, that's good.", "That's good.", "Sounds good."):
        app_v3.reset_memory()
        CALLS.clear()
        app_v3.conversation_memory.update({
            "stage": "answer_faq",
            "price_stated": True,
            "covered_topics": ["price"],
            "last_agent_question": None,
        })
        spoken, _, stage = _turn(speech)
        assert CALLS == []
        assert stage == "answer_faq"
        low = spoken.lower()
        assert "anything else about the project" in low
        assert "amenities" not in low
        assert "flexible payment" not in low
        assert "home loan" not in low

    app_v3.reset_memory()
    CALLS.clear()
    app_v3.conversation_memory.update({"stage": "answer_faq", "price_stated": True})
    spoken, _, stage = _turn("What about the payment plans?")
    assert CALLS == []
    assert stage == "answer_faq"
    low = spoken.lower()
    assert "flexible payment plans" in low
    assert "home loan" in low
    assert "anything else about the project" in low


def test_a_lower_budget_offers_a_sales_callback():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "price_stated": True,
    })
    spoken, _, stage = _turn("It's too expensive and I am looking for a budget of 1.5 Cr or below.")
    assert CALLS == []
    assert stage == "answer_faq"
    low = spoken.lower()
    assert "sacred grove" in low
    assert "chartered birdsong" in low
    assert "hamptons" not in low
    assert "madison" not in low

    app_v3.reset_memory()
    CALLS.clear()
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "awaiting_callback": True,
    })
    spoken, _, stage = _turn("Yes.")
    assert CALLS == []
    assert stage == "closed"
    assert "call you back" in spoken.lower()

    app_v3.reset_memory()
    CALLS.clear()
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "awaiting_callback": True,
    })
    spoken, _, stage = _turn("No.")
    assert CALLS == []
    assert stage == "propose_slot"
    assert "site visit" in spoken.lower()


def test_a_no_to_anything_else_offers_the_visit():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "open_project_asked": True,
        "last_agent_question": "Would you like to know anything else about the project?",
    })
    spoken, _, stage = _turn("No.")
    assert CALLS == []
    assert stage == "propose_slot"
    assert "site visit" in spoken.lower()


def test_other_projects_answers_from_the_stored_matches():
    app_v3.conversation_memory.update({
        "stage": "qualify",
        "catalog_flow": True,
        "awaiting_suggestion": True,
        "pending_project_ids": ["sobha-one-world"],
        "customer_part": "East",
        "customer_bedrooms": 2,
        "customer_configuration": "2 BHK",
        "customer_purpose": "live",
        "purpose_prompted": True,
        "last_agent_question": (
            "We have SOBHA One World, near Whitefield, whose price starts from INR 1.8 Crore. "
            "Would you be interested to know about the project?"
        ),
    })
    spoken, _, stage = _turn("Are there any other projects or is this the only one?")
    assert CALLS == []
    assert stage == "qualify"
    low = spoken.lower()
    assert "only one that matches" in low
    assert "one world" in low
    assert "next-gen" not in low
    assert "mega community" not in low

    app_v3.reset_memory()
    CALLS.clear()
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "catalog_flow": True,
        "catalog_done": True,
        "active_project_ids": ["sobha-one-world"],
        "customer_part": "East",
        "customer_bedrooms": 2,
        "customer_configuration": "2 BHK",
        "customer_purpose": "live",
        "last_agent_question": "Would you like to know anything else about the project?",
    })
    spoken, _, stage = _turn("Are there any other projects or is this the only one?")
    assert CALLS == []
    assert stage == "answer_faq"
    low = spoken.lower()
    assert "only one that matches" in low
    assert "next-gen" not in low
    assert "greater whitefield" not in low

    app_v3.reset_memory()
    CALLS.clear()
    app_v3.conversation_memory.update({
        "stage": "qualify",
        "catalog_flow": True,
        "awaiting_suggestion": True,
        "pending_project_ids": ["sobha-townpark"],
        "customer_part": "South",
        "customer_bedrooms": 2,
        "customer_configuration": "2 BHK",
        "purpose_prompted": True,
        "last_agent_question": "Would you be interested to know about the project?",
    })
    spoken, _, stage = _turn("Are there any other projects or is this the only one?")
    assert CALLS == []
    assert stage == "qualify"
    low = spoken.lower()
    assert "not the only one" in low
    assert "valley view" in low
    assert "next-gen" not in low


def test_a_polite_no_after_anything_else_closes():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "open_project_asked": True,
        "catalog_flow": True,
        "catalog_done": True,
        "active_project_ids": ["sobha-one-world"],
        "last_agent_question": "Would you like to know anything else about the project?",
    })
    spoken, _, stage = _turn("No, not that much, thank you.")
    assert CALLS == []
    assert stage == "propose_slot"
    assert "site visit" in spoken.lower()
    assert "sales advisor" not in spoken.lower()

    app_v3.reset_memory()
    CALLS.clear()
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "open_project_asked": True,
        "catalog_flow": True,
        "catalog_done": True,
        "active_project_ids": ["sobha-one-world"],
        "last_agent_question": "Would you like to know anything else about the project?",
    })
    spoken, _, stage = _turn("Ah no. Thank you.")
    assert CALLS == []
    assert stage == "propose_slot"
    assert "site visit" in spoken.lower()

    app_v3.reset_memory()
    CALLS.clear()
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "last_agent_question": "Would you like to hear about the amenities?",
    })
    spoken, _, stage = _turn("No, I am not interested to know about them.")
    assert CALLS == []
    assert stage == "answer_faq"
    low = spoken.lower()
    assert "anything else about the project" in low
    assert "what else can i help you with" not in low
    assert "sales advisor" not in low


def test_okay_thank_you_offers_the_visit():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "catalog_done": True,
        "active_project_ids": ["sobha-townpark"],
        "last_agent_question": "The price for SOBHA Townpark will be discussed by our sales advisor.",
    })
    spoken, _, stage = _turn("Okay, thank you.")
    assert CALLS == []
    assert stage == "propose_slot"
    assert "site visit" in spoken.lower()

    app_v3.reset_memory()
    CALLS.clear()
    app_v3.conversation_memory.update({
        "stage": "propose_slot",
        "visit_offered": True,
        "active_project_ids": ["sobha-townpark"],
        "last_agent_question": "Would you like to schedule a site visit to SOBHA Townpark?",
    })
    spoken, _, stage = _turn("Okay, thank you.")
    assert CALLS == []
    assert stage == "closed"
    assert app_v3.conversation_memory.get("visit_outcome") != "Clear yes"
    assert "date and time" not in spoken.lower()


def test_unsure_after_the_open_question_offers_the_visit():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "open_project_asked": True,
        "customer_purpose": "investment",
        "covered_topics": ["location", "home", "price", "amenities"],
        "last_agent_question": "Would you like to know anything else about the project?",
    })
    spoken, _, stage = _turn("I'm not sure what to ask.")
    assert CALLS == []
    assert stage == "propose_slot"
    low = spoken.lower()
    assert "site visit" in low
    assert "what else can i help you with" not in low
    assert "cannot book" not in low

    app_v3.reset_memory()
    CALLS.clear()
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "fallback_asked": True,
        "customer_purpose": "investment",
        "covered_topics": ["location", "home", "price", "amenities"],
        "last_agent_question": "What else would you like to know?",
    })
    spoken, _, stage = _turn("I'm not sure about this.")
    assert CALLS == []
    assert stage == "propose_slot"
    low = spoken.lower()
    assert "site visit" in low
    assert "what else can i help you with" not in low


def test_a_question_about_the_visit_offers_the_visit():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "price_stated": True,
        "open_project_asked": True,
        "last_agent_question": "Would you like to know anything else about the project?",
    })
    spoken, _, stage = _turn("Can you let me know about the visit?")
    assert CALLS == []
    assert stage == "propose_slot"
    low = spoken.lower()
    assert "site visit" in low
    assert "which day" not in low
    assert "cannot book" not in low
    assert "share the" not in low

    spoken, _, stage = _turn("Yes.")
    assert CALLS == []
    assert stage == "visit_when"
    assert "date and time" in spoken.lower()
    assert "have a good day" not in spoken.lower()
    assert "which day" not in spoken.lower()
    assert "ten a m" not in spoken.lower()

    app_v3.reset_memory()
    CALLS.clear()
    app_v3.conversation_memory.update({"stage": "answer_faq"})
    spoken, _, stage = _turn("I want to book a visit.")
    assert CALLS == []
    assert stage == "visit_when"
    assert "date and time" in spoken.lower()
    assert "which day" not in spoken.lower()
    assert "ten a m" not in spoken.lower()


def test_come_back_later_closes_the_visit():
    app_v3.conversation_memory.update({
        "stage": "propose_slot",
        "visit_offered": True,
        "last_agent_question": "Would you like to schedule a site visit to SOBHA Townpark?",
    })
    spoken, _, stage = _turn("I will come back to you later.")
    assert CALLS == []
    assert stage == "closed"
    assert "call you back" in spoken.lower()
    assert "?" not in spoken


def test_a_refusal_of_details_closes():
    app_v3.conversation_memory.update({
        "stage": "propose_slot",
        "visit_offered": True,
        "last_agent_question": "Would you like me to share the available details for later?",
    })
    spoken, _, stage = _turn("No, I don't want any details.")
    assert CALLS == []
    assert stage == "closed"
    assert "call you back" in spoken.lower()
    assert "?" not in spoken


def test_any_configuration_stays_open():
    app_v3.conversation_memory.update({
        "stage": "qualify",
        "configuration_asked": True,
        "last_agent_question": "Which configuration are you looking for?",
    })
    spoken, _, _stage = _turn("I am okay with any configuration.")
    assert CALLS == []
    low = spoken.lower()
    assert "leave the configuration open" in low
    assert "754" not in low
    assert "1240" not in low


def test_any_configuration_and_the_project_states_the_price():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "configuration_asked": True,
        "open_topics": ["configuration"],
        "last_agent_question": "Which one interests you?",
    })
    spoken, _, _stage = _turn(
        "Again, I am okay with any configuration. You can let me know about the project."
    )
    assert CALLS == []
    low = spoken.lower()
    assert "leave the configuration open" in low
    assert "1.65" in low
    assert "754" not in low
    assert "1240" not in low


def test_a_layout_question_does_not_invent_a_floor_plan():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "customer_configuration": "1 BHK",
        "last_spoken_reply": "The 1 BHK Luxe is 754 sq. ft. Would you like to know more about the layout?",
        "last_agent_question": "Would you like to know more about the layout?",
    })
    spoken, _, _stage = _turn("What's the layout?")
    assert CALLS == []
    low = spoken.lower()
    assert "floor plan" in low
    assert "zoning" not in low
    assert "joining" not in low
    assert "754" not in spoken

    app_v3.reset_memory()
    CALLS.clear()
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "customer_configuration": "1 BHK",
        "last_spoken_reply": "Would you like to know about the internal zoning?",
        "last_agent_question": "Would you like to know about the internal zoning?",
    })
    spoken, _, _stage = _turn("What does internal joining mean?")
    assert CALLS == []
    low = spoken.lower()
    assert "floor plan" in low
    assert "754" in spoken
    assert "zoning" not in low
    assert "seamless" not in low


def test_a_model_layout_question_is_dropped():
    spoken = app_v3.drop_invented_floor_plan(
        "The 1 BHK Luxe is 754 sq. ft. Would you like to know about the internal zoning?"
    )
    assert "754" in spoken
    assert "zoning" not in spoken.lower()
    assert "?" not in spoken


def test_to_live_in_is_a_purpose_not_an_amenity():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "customer_configuration": "3 BHK",
        "last_agent_question": "Are you looking at this for your own use, or as an investment?",
    })
    spoken, _, stage = _turn("It's to live in.")
    assert CALLS == []
    assert stage == "answer_faq"
    assert app_v3.conversation_memory["customer_purpose"] == "live"
    low = spoken.lower()
    assert "own use" in low
    assert "1.65 crore" in low
    assert "open space" not in low
    assert "clubhouse" not in low
    assert "?" not in spoken


def test_a_worded_percent_is_dropped_unless_the_source_has_it():
    dropped = app_v3.drop_unsupported_percent(
        "Sixty seven percent of the total area is open space. "
        "Would you like to know the starting price?"
    )
    assert "percent" not in dropped.lower()
    assert "starting price" in dropped.lower()
    kept = app_v3.drop_unsupported_percent(
        "Sixty seven percent of the total area is open space.",
        "The brochure says 67% of the land is open.",
    )
    assert "sixty seven percent" in kept.lower()


def test_an_unasked_clubhouse_question_is_replaced():
    spoken = app_v3.drop_unasked_amenity_question(
        "It's to live in.",
        "Noted. Would you like to know about the clubhouse and swimming pool facilities?",
    )
    low = spoken.lower()
    assert "clubhouse" not in low
    assert "swimming" not in low
    assert "anything else about the project" in low


def test_decide_later_leaves_the_size_open():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "customer_configuration": "3 BHK",
        "last_spoken_reply": (
            "For 3 BHK, Luxe is 1506 to 1514 sq. ft. and Grande is 1842 to 2547 sq. ft. "
            "Which one interests you?"
        ),
        "last_agent_question": "Which one interests you?",
    })
    spoken, _, stage = _turn("I will decide this later after seeing.")
    assert CALLS == []
    assert stage == "answer_faq"
    low = spoken.lower()
    assert "leave the size open" in low
    assert "not listed" not in low
    assert "own use" in low


def test_a_denial_of_listed_sizes_is_replaced():
    app_v3.conversation_memory["customer_configuration"] = "3 BHK"
    spoken = app_v3.restore_denied_sizes(
        "Noted. For the 3 BHK, the available sizes are not listed here. "
        "Would you like me to share the other details?"
    )
    low = spoken.lower()
    assert "not listed" not in low
    assert "1506" in spoken
    assert "1842" in spoken
    assert "2547" in spoken
    assert "share" not in low
    assert "anything else about the project" in low


def test_a_saturday_sentence_is_confirmed_as_the_day():
    app_v3.conversation_memory.update({
        "stage": "visit_day",
        "visit_offered": True,
        "last_agent_question": "Which day would suit you best for the visit?",
    })
    spoken, _, stage = _turn("This Saturday would be fine.")
    assert CALLS == []
    assert stage == "closed"
    low = spoken.lower()
    assert "call you back" in low
    assert "have a good day" in low
    assert "which day" not in low
    assert "ten a m" not in low
    assert "booked for" not in low

    app_v3.reset_memory()
    CALLS.clear()
    app_v3.conversation_memory.update({
        "stage": "visit_pick_slot",
        "visit_offered": True,
        "last_agent_question": "Which one works best for you?",
    })
    spoken, _, stage = _turn("4 p.m. would be fine.")
    assert CALLS == []
    assert stage == "closed"
    low = spoken.lower()
    assert "call you back" in low
    assert "ten a m" not in low
    assert "booked for" not in low
    assert "SOBHA" in app_v3.visit_schedule_question()


_PURPOSE = {
    "customer_configuration": "2 BHK",
    "configuration_asked": True,
    "last_agent_question": "Are you looking at this for your own use, or as an investment?",
}
_VISIT = {
    "visit_offered": True,
    "last_agent_question": "Would you like to schedule a site visit to SOBHA Townpark?",
}


@pytest.mark.parametrize(
    ("stage", "speech", "prepare", "expect_stage", "needle", "marker"),
    [
        ("greeting", "Yes.", {}, "qualify", "may i have your name", ""),
        ("greeting", "Not now.", {}, "closed", "lovely day", ""),
        (
            "greeting",
            "Hmm.",
            {"last_agent_question": "Is now a good time for a quick call?"},
            "greeting",
            "good time",
            "model",
        ),
        (
            "greeting",
            "Maybe.",
            {"last_agent_question": "Is now a good time for a quick call?"},
            "greeting",
            "good time",
            "model",
        ),
        ("qualify", "Sounds good.", _PURPOSE, "answer_faq", "location", "purpose-kept"),
        ("qualify", "No.", _PURPOSE, "answer_faq", "location", "purpose-declined"),
        ("qualify", "Hmm.", _PURPOSE, "answer_faq", "location", "purpose-kept"),
        ("qualify", "Maybe.", _PURPOSE, "answer_faq", "location", "purpose-open"),
        (
            "answer_faq",
            "Sounds good.",
            {
                "customer_configuration": "2 BHK",
                "last_agent_question": "Would you like to know about the location?",
            },
            "answer_faq",
            "electronic city",
            "",
        ),
        ("answer_faq", "No.", _PURPOSE, "answer_faq", "what would you like to know next", ""),
        ("answer_faq", "I see.", _PURPOSE, "answer_faq", "location", "purpose-kept"),
        ("answer_faq", "Maybe.", _PURPOSE, "answer_faq", "location", "purpose-open"),
        ("propose_slot", "Yes.", _VISIT, "visit_when", "date and time", ""),
        ("propose_slot", "No.", _VISIT, "closed", "sales advisor", ""),
        ("propose_slot", "Hmm.", _VISIT, "propose_slot", "leave it for now", ""),
        ("propose_slot", "Maybe.", _VISIT, "visit_when", "date and time", ""),
    ],
)
def test_reply_kind_covers_each_stage(stage, speech, prepare, expect_stage, needle, marker):
    app_v3.conversation_memory.update({"stage": stage, **prepare})
    spoken, _, got = _turn(speech)
    if marker == "model":
        assert CALLS
    else:
        assert CALLS == []
    assert got == expect_stage
    assert needle in spoken.lower()
    if marker == "purpose-open":
        assert "purpose" in app_v3.conversation_memory["open_topics"]
    elif marker == "purpose-declined":
        assert "purpose" in app_v3.conversation_memory["declined_topics"]
    elif marker == "purpose-kept":
        assert "purpose" not in app_v3.conversation_memory["open_topics"]


def test_naming_townpark_locks_that_project():
    app_v3.conversation_memory.update({"stage": "greeting"})
    spoken, _, stage = _turn("Yes, tell me about Townpark.")
    assert CALLS == []
    assert stage == "qualify"
    assert "may i have your name" in spoken.lower()
    assert "townpark" not in spoken.lower()
    spoken, _, stage = _turn("Nishanth")
    assert CALLS == []
    assert "okay nishanth" in spoken.lower()
    assert "stay with sobha townpark" in spoken.lower()
    assert "own use" in spoken.lower()
    spoken, _, stage = _turn("It is for my own use.")
    assert stage == "answer_faq"
    assert "1.65 crore" in spoken.lower()
    assert "10:00" not in spoken.lower()
    assert app_v3.conversation_memory["customer_name"] == "Nishanth"


def test_a_declined_name_still_asks_the_area():
    app_v3.conversation_memory.update({"stage": "greeting"})
    _turn("Yes.")
    spoken, _, stage = _turn("I'd rather not.")
    assert CALLS == []
    assert stage == "qualify"
    low = spoken.lower()
    assert "okay" not in low
    assert "part of bengaluru" in low
    assert app_v3.conversation_memory["customer_name"] is None


def test_a_yeah_before_the_introduction_keeps_only_the_name():
    app_v3.conversation_memory.update({"stage": "greeting"})
    _turn("Yes.")
    spoken, _, stage = _turn("Yeah, I'm Prashant.")
    assert CALLS == []
    assert stage == "qualify"
    assert app_v3.conversation_memory["customer_name"] == "Prashant"
    assert "okay prashant" in spoken.lower()
    assert "i'm prashant" not in spoken.lower()
    app_v3.reset_memory()
    app_v3.conversation_memory.update({"stage": "greeting"})
    _turn("Yes.")
    spoken, _, stage = _turn("Yeah, my name is Prashant.")
    assert CALLS == []
    assert app_v3.conversation_memory["customer_name"] == "Prashant"
    assert "okay prashant" in spoken.lower()


def test_ankitha_is_stored_as_the_name():
    app_v3.conversation_memory.update({"stage": "greeting"})
    _turn("Yes.")
    spoken, _, stage = _turn("My name is Ankitha.")
    assert CALLS == []
    assert stage == "qualify"
    assert app_v3.conversation_memory["customer_name"] == "Ankitha"
    assert "okay ankitha" in spoken.lower()
    assert "part of bengaluru" in spoken.lower()


def test_a_brand_name_is_asked_again_before_it_is_stored():
    app_v3.conversation_memory.update({"stage": "greeting"})
    _turn("Yes.")
    spoken, _, stage = _turn("My name is Sobha.")
    assert CALLS == []
    assert stage == "qualify"
    assert app_v3.conversation_memory["customer_name"] is None
    assert app_v3.conversation_memory["awaiting_name"] is True
    low = spoken.lower()
    assert "didn't catch your name" in low
    assert "may i have your name" in low
    assert "okay sobha" not in low
    spoken, _, stage = _turn("My name is Ankitha.")
    assert app_v3.conversation_memory["customer_name"] == "Ankitha"
    assert "okay ankitha" in spoken.lower()


def test_our_teeth_is_asked_again_before_it_is_stored():
    app_v3.conversation_memory.update({"stage": "greeting"})
    _turn("Yes.")
    spoken, _, stage = _turn("Yeah, our teeth.")
    assert CALLS == []
    assert stage == "qualify"
    assert app_v3.conversation_memory["customer_name"] is None
    assert "didn't catch your name" in spoken.lower()
    assert "okay our teeth" not in spoken.lower()
    spoken, _, stage = _turn("Siddharth.")
    assert app_v3.conversation_memory["customer_name"] == "Siddharth"
    assert "okay siddharth" in spoken.lower()


def _ready_for_a_name():
    app_v3.conversation_memory.update({"stage": "greeting"})
    _turn("Yes.")


def _ready_for_an_east_place():
    app_v3.conversation_memory.update({
        "stage": "qualify",
        "catalog_flow": True,
        "part_asked": True,
        "customer_part": "East",
        "config_prompted": True,
        "customer_bedrooms": 3,
        "customer_configuration": "3 BHK",
        "purpose_prompted": True,
        "customer_purpose": "live",
        "last_agent_question": (
            "Are you looking closer to Whitefield, Panathur, Sarjapur, "
            "Koramangala, or Bhoganahalli?"
        ),
    })


def _ready_for_the_open_question():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "catalog_flow": True,
        "catalog_done": True,
        "active_project_ids": ["sobha-neopolis"],
        "last_agent_question": "Would you like to know anything else about the project?",
    })


@pytest.mark.parametrize(
    ("speech", "kind"),
    [
        ("Yeah, our teeth.", "ask-name"),
        ("The Siddharth.", "ask-name"),
        ("A teeth.", "ask-name"),
        ("My name is Siddharth.", "store-name"),
        ("3 BHK.", "stay-english"),
        ("Yes, maybe a 3BHK.", "stay-english"),
        ("Khoramangala.", "stay-english"),
        ("plots.", "stay-english"),
        ("own use.", "stay-english"),
        ("I would like a larger home", "may-switch"),
        ("Khoramangala.", "place"),
        ("Whitefeld.", "place"),
        ("Panathar.", "place"),
        ("Kannamangala.", "place"),
        ("Bhoganahalli.", "place"),
        ("Sarbajapura.", "place"),
        ("I'm looking closer to SOBHA.", "place"),
        ("Ah no. Thank you.", "offer-visit"),
        ("No, not that much, thank you.", "offer-visit"),
        ("Okay, thank you.", "offer-visit"),
        ("What is the price?", "answer-price"),
    ],
)
def test_a_reply_of_the_same_kind_follows_one_rule(speech, kind):
    if kind == "ask-name":
        _ready_for_a_name()
        spoken, _, stage = _turn(speech)
        assert CALLS == []
        assert stage == "qualify"
        assert app_v3.conversation_memory["customer_name"] is None
        assert "didn't catch your name" in spoken.lower()
        assert speech.rstrip(".").lower() not in spoken.lower()
        return
    if kind == "store-name":
        _ready_for_a_name()
        spoken, _, stage = _turn(speech)
        assert CALLS == []
        assert stage == "qualify"
        assert app_v3.conversation_memory["customer_name"] == "Siddharth"
        assert "okay siddharth" in spoken.lower()
        return
    if kind == "stay-english":
        app_v3.note_detected_language("te-IN", speech)
        app_v3.note_detected_language("kn-IN", speech)
        assert app_v3.customer_language() == "en-IN"
        return
    if kind == "may-switch":
        app_v3.note_detected_language("te-IN", speech)
        assert app_v3.customer_language() == "te-IN"
        return
    if kind == "place":
        _ready_for_an_east_place()
        if speech != "I'm looking closer to SOBHA.":
            app_v3.note_detected_language("kn-IN", speech)
            assert app_v3.customer_language() == "en-IN"
        spoken, _, stage = _turn(speech)
        assert CALLS == []
        if speech != "I'm looking closer to SOBHA.":
            assert app_v3.customer_language() == "en-IN"
        low = spoken.lower()
        place = app_v3.conversation_memory["customer_place"]
        if speech == "Kannamangala.":
            assert place == "Kannamangala"
            assert "koramangala" not in low
            assert "infinia" not in low
            return
        if speech == "I'm looking closer to SOBHA.":
            assert place is None
            assert "closer to" in low
            assert "sarjapur" in low
            return
        assert stage == "qualify"
        assert "closer to" not in low
        if speech == "Khoramangala.":
            assert place == "Koramangala"
            assert "infinia" in low
        elif speech == "Whitefeld.":
            assert place == "Whitefield"
            assert "one world" in low
        elif speech == "Panathar.":
            assert place == "Panathur"
            assert "neopolis" in low
            assert "ayana" in low
        elif speech == "Sarbajapura.":
            assert place == "Sarjapur"
            assert "altair" in low
        else:
            assert place == "Bhoganahalli"
            assert "insignia" in low
        return
    _ready_for_the_open_question()
    spoken, _, stage = _turn(speech)
    assert CALLS == []
    low = spoken.lower()
    if kind == "offer-visit":
        assert stage == "propose_slot"
        assert "site visit" in low
        return
    assert "neopolis" in low
    assert "2.3 crore" in low
    assert "site visit" not in low


def test_a_second_sobha_is_the_customers_name():
    app_v3.conversation_memory.update({"stage": "greeting"})
    _turn("Yes.")
    _turn("My name is Sobha.")
    spoken, _, stage = _turn("My name is Sobha.")
    assert CALLS == []
    assert stage == "qualify"
    assert app_v3.conversation_memory["customer_name"] == "Sobha"
    assert "okay sobha" in spoken.lower()


def test_an_unclear_name_is_asked_once():
    app_v3.conversation_memory.update({"stage": "greeting"})
    _turn("Yes.")
    spoken, _, stage = _turn("I wanted to tell you something about the weather today.")
    assert CALLS == []
    assert stage == "qualify"
    assert app_v3.conversation_memory["customer_name"] is None
    assert app_v3.conversation_memory["awaiting_name"] is True
    assert "didn't catch your name" in spoken.lower()
    spoken, _, stage = _turn("The weather is still quite unclear to me today.")
    assert app_v3.conversation_memory["customer_name"] is None
    assert app_v3.conversation_memory["awaiting_name"] is False
    low = spoken.lower()
    assert "okay" not in low
    assert "part of bengaluru" in low


def test_a_bare_yes_continues_without_a_name():
    app_v3.conversation_memory.update({"stage": "greeting"})
    _turn("Yes.")
    spoken, _, stage = _turn("Yes.")
    assert CALLS == []
    assert stage == "qualify"
    low = spoken.lower()
    assert "okay" not in low
    assert "part of bengaluru" in low
    assert app_v3.conversation_memory["customer_name"] is None


def test_a_name_with_a_place_keeps_both():
    app_v3.conversation_memory.update({"stage": "greeting"})
    _turn("Yes.")
    spoken, _, stage = _turn("Anita from Whitefield")
    assert CALLS == []
    assert stage == "qualify"
    low = spoken.lower()
    assert "okay anita" in low
    assert "part of bengaluru" not in low
    assert app_v3.conversation_memory["customer_name"] == "Anita"
    assert app_v3.conversation_memory["customer_place"] == "Whitefield"


def test_a_place_spoken_instead_of_a_name_is_kept():
    app_v3.conversation_memory.update({"stage": "greeting"})
    _turn("Yes.")
    spoken, _, stage = _turn("Whitefield")
    assert CALLS == []
    assert stage == "qualify"
    low = spoken.lower()
    assert "okay whitefield" not in low
    assert "part of bengaluru" not in low
    assert app_v3.conversation_memory["customer_name"] is None
    assert app_v3.conversation_memory["customer_place"] == "Whitefield"


def test_a_quiet_so_on_the_area_question_is_south():
    app_v3.conversation_memory.update({
        "stage": "qualify",
        "catalog_flow": True,
        "part_asked": True,
        "last_agent_question": app_v3.catalog.AREA_QUESTION,
    })
    spoken, _, stage = _turn("I'm considering so in Bengaluru.")
    assert CALLS == []
    assert stage == "qualify"
    assert app_v3.conversation_memory["customer_part"] == "South"
    assert "configuration" in spoken.lower()


def test_so_during_another_question_is_not_south():
    app_v3.conversation_memory.update({
        "stage": "qualify",
        "catalog_flow": True,
        "part_asked": True,
        "config_prompted": True,
        "last_agent_question": app_v3.catalog.CONFIGURATION_QUESTION,
    })
    _turn("I'm considering so in Bengaluru.")
    assert app_v3.conversation_memory["customer_part"] is None


def test_east_three_bedroom_asks_which_location_first():
    app_v3.conversation_memory.update({
        "stage": "qualify",
        "catalog_flow": True,
        "part_asked": True,
        "customer_part": "East",
        "config_prompted": True,
        "customer_bedrooms": 3,
        "customer_configuration": "3 BHK",
        "purpose_prompted": True,
        "customer_purpose": "live",
        "purpose_skipped": False,
    })
    spoken, _, stage = _turn("East, a three bedroom, to live in.")
    assert CALLS == []
    assert stage == "qualify"
    assert "that's good" in spoken.lower()
    assert "whitefield" in spoken.lower()
    assert "panathur" in spoken.lower()
    assert "a few projects fit" not in spoken.lower()
    assert "1.65" not in spoken.lower()


def test_two_projects_at_the_same_place_are_named_together():
    app_v3.conversation_memory.update({
        "stage": "qualify",
        "catalog_flow": True,
        "part_asked": True,
        "part_skipped": True,
        "config_prompted": True,
        "customer_bedrooms": 3,
        "purpose_prompted": True,
        "purpose_skipped": True,
        "customer_place": "Panathur",
    })
    spoken, _, stage = _turn("Panathur.")
    assert CALLS == []
    assert "neopolis" in spoken.lower()
    assert "ayana" in spoken.lower()
    assert spoken.lower().count("2.3 crore") == 1
    assert "both at panathur" in spoken.lower()
    assert "two projects fit" not in spoken.lower()
    assert "start from" in spoken.lower()
    assert stage == "qualify"


def test_a_budget_under_one_crore_suggests_the_plotted_project():
    app_v3.conversation_memory.update({"stage": "qualify", "catalog_flow": True, "part_asked": True})
    spoken, _, stage = _turn("I want something below 1 crore.")
    assert CALLS == []
    assert "sacred grove" in spoken.lower()
    assert "plotted" in spoken.lower()
    assert "86 lakh" in spoken.lower()
    assert "configuration" not in spoken.lower()
    assert stage == "qualify"


def test_a_project_outside_the_twelve_closes():
    app_v3.conversation_memory.update({"stage": "qualify", "catalog_flow": True, "part_asked": True})
    spoken, _, stage = _turn("I am interested in Dream Gardens.")
    assert CALLS == []
    assert stage == "closed"
    assert "call you back" in spoken.lower()
    assert "dream gardens" not in spoken.lower()


def test_not_sure_still_gets_the_closest_projects():
    app_v3.conversation_memory.update({
        "stage": "qualify",
        "catalog_flow": True,
        "part_asked": True,
        "last_agent_question": "Which part of Bengaluru are you considering — North, East, or South?",
    })
    spoken, _, _stage = _turn("I haven't decided.")
    assert "part of bengaluru" not in spoken.lower()
    spoken, _, _stage = _turn("Not sure.")
    spoken, _, stage = _turn("Not sure about that either.")
    assert CALLS == []
    assert "sacred grove" in spoken.lower() or "townpark" in spoken.lower() or "one world" in spoken.lower()
    assert stage in {"qualify", "answer_faq"}


def test_yes_i_would_like_to_see_closes_the_visit():
    app_v3.conversation_memory.update({
        "stage": "propose_slot",
        "catalog_flow": True,
        "visit_offered": True,
        "active_project_ids": ["sobha-valley-view"],
        "last_agent_question": "Would you like to schedule a site visit to SOBHA Valley View?",
    })
    spoken, _, stage = _turn("Yes, I would like to see.")
    assert CALLS == []
    assert stage == "visit_when"
    assert "date and time" in spoken.lower()
    assert "have a good day" not in spoken.lower()
    assert app_v3.conversation_memory["visit_outcome"] == "Clear yes"
    spoken, _, stage = _turn("This Saturday at 4 PM.")
    assert CALLS == []
    assert stage == "closed"
    assert app_v3.conversation_memory["visit_day"] == "5 December"
    assert app_v3.conversation_memory["selected_slot"] == "4:00 PM"
    assert "sales advisor" in spoken.lower()
    assert "visit to sobha valley view" in spoken.lower()
    assert "cannot arrange" not in spoken.lower()
    assert "share the available details" not in spoken.lower()

    app_v3.reset_memory()
    CALLS.clear()
    app_v3.conversation_memory.update({
        "stage": "propose_slot",
        "catalog_flow": True,
        "visit_offered": True,
        "active_project_ids": ["sobha-valley-view"],
        "last_agent_question": "Would you like to schedule a site visit to SOBHA Valley View?",
    })
    spoken, _, stage = _turn("I would like to know the price.")
    assert stage != "closed"
    assert "have a good day" not in spoken.lower()


def test_a_size_line_does_not_repeat_the_period():
    line = app_v3._home_line(app_v3.catalog.BY_ID["sobha-valley-view"], include_size=True)
    assert "sq. ft." in line
    assert "sq. ft.." not in line


def test_a_yes_to_a_visit_names_the_locked_project():
    app_v3.conversation_memory.update({
        "stage": "propose_slot",
        "active_project_ids": ["sobha-townpark"],
        "visit_offered": True,
        "last_agent_question": "Would you like to schedule a site visit to SOBHA Townpark?",
    })
    spoken, _, stage = _turn("Yes.")
    assert CALLS == []
    assert stage == "visit_when"
    assert "date and time" in spoken.lower()
    assert "have a good day" not in spoken.lower()
    spoken, _, stage = _turn("This Saturday at 4 PM.")
    assert stage == "closed"
    assert app_v3.conversation_memory["visit_day"] == "5 December"
    assert app_v3.conversation_memory["selected_slot"] == "4:00 PM"
    assert "visit to sobha townpark" in spoken.lower()
    assert "have a good day" in spoken.lower()
    assert "which day" not in spoken.lower()
    assert "ten a m" not in spoken.lower()


def test_a_named_saturday_is_the_date_of_that_call():
    app_v3.conversation_memory.update({
        "stage": "visit_when",
        "visit_offered": True,
        "visit_outcome": "Clear yes",
        "active_project_ids": ["sobha-one-world"],
        "last_agent_question": "What date and time would suit you for the visit?",
    })
    spoken, _, stage = _turn("I will visit on Saturday.")
    assert CALLS == []
    assert stage == "closed"
    assert app_v3.conversation_memory["visit_day"] == "5 December"
    assert app_v3.conversation_memory["selected_slot"] is None
    assert "visit to sobha one world" in spoken.lower()

    app_v3.reset_memory()
    CALLS.clear()
    app_v3.conversation_memory.update({
        "stage": "visit_when",
        "visit_offered": True,
        "visit_outcome": "Clear yes",
        "active_project_ids": ["sobha-one-world"],
        "last_agent_question": "What date and time would suit you for the visit?",
    })
    spoken, _, stage = _turn("Saturday evening.")
    assert stage == "closed"
    assert app_v3.conversation_memory["visit_day"] == "5 December"
    assert app_v3.conversation_memory["selected_slot"] == "Evening"
    assert "visit to sobha one world" in spoken.lower()

    app_v3.reset_memory()
    CALLS.clear()
    app_v3.conversation_memory.update({
        "stage": "visit_when",
        "visit_offered": True,
        "visit_outcome": "Clear yes",
        "active_project_ids": ["sobha-one-world"],
        "last_agent_question": "What date and time would suit you for the visit?",
    })
    _turn("4 in the evening.")
    assert app_v3.conversation_memory["selected_slot"] == "4:00 PM"
    assert app_v3.conversation_memory["visit_day"] is None

    app_v3.reset_memory()
    CALLS.clear()
    app_v3.conversation_memory.update({
        "stage": "visit_when",
        "visit_offered": True,
        "visit_outcome": "Clear yes",
        "active_project_ids": ["sobha-townpark"],
        "last_agent_question": "What date and time would suit you for the visit?",
    })
    spoken, _, stage = _turn("Maybe on Friday at in the afternoon.")
    assert stage == "closed"
    assert app_v3.conversation_memory["visit_day"] == "4 December"
    assert app_v3.conversation_memory["selected_slot"] == "Afternoon"
    assert "visit to sobha townpark" in spoken.lower()
    assert app_v3.chosen_time("at night") == "Night"
    assert app_v3.chosen_time("in the forenoon") == "Forenoon"
    assert app_v3.chosen_time("4 in the afternoon") == "4:00 PM"


def test_a_calendar_day_and_an_unclear_time_are_kept():
    app_v3.conversation_memory.update({
        "stage": "visit_when",
        "visit_offered": True,
        "visit_outcome": "Clear yes",
        "active_project_ids": ["sobha-one-world"],
        "last_agent_question": "What date and time would suit you for the visit?",
    })
    spoken, _, stage = _turn("15 December at 11:30.")
    assert CALLS == []
    assert stage == "closed"
    assert app_v3.conversation_memory["visit_day"] == "15 December"
    assert app_v3.conversation_memory["selected_slot"] == "11:30 AM"
    assert "visit to sobha one world" in spoken.lower()

    app_v3.reset_memory()
    CALLS.clear()
    app_v3.conversation_memory.update({
        "stage": "visit_when",
        "visit_offered": True,
        "visit_outcome": "Clear yes",
        "active_project_ids": ["sobha-one-world"],
        "last_agent_question": "What date and time would suit you for the visit?",
    })
    spoken, _, stage = _turn("Whenever you can manage it.")
    assert stage == "closed"
    assert app_v3.conversation_memory["visit_day"] == "Whenever you can manage it."
    assert app_v3.conversation_memory["selected_slot"] is None
    assert "visit to sobha one world" in spoken.lower()


def test_west_bengaluru_is_answered_and_not_stored_as_whitefield():
    app_v3.reset_memory()
    app_v3.conversation_memory.update({
        "stage": "qualify",
        "catalog_flow": True,
        "part_asked": True,
        "last_agent_question": "Which part of Bengaluru are you considering — North, East, or South?",
        "last_spoken_reply": (
            "Thanks for taking the call. Which part of Bengaluru are you considering "
            "— North, East, or South?"
        ),
    })
    heard = app_v3.correct_stt(
        "Oh, is there any projects in West Bengal?",
        stage="qualify",
    )
    assert heard == "Oh, is there any projects in West Bengaluru?"
    assert app_v3.correct_stt("West Bengaluru.", stage="qualify") == "West Bengaluru."
    spoken, _, stage = _turn("Oh, is there any projects in West Bengal?")
    assert CALLS == []
    assert stage == "qualify"
    low = spoken.lower()
    assert "there is no west bengaluru project" in low
    assert "north, east, or south" in low
    assert app_v3.conversation_memory["customer_place"] is None
    assert app_v3.conversation_memory["customer_part"] is None
    assert low.count("?") == 1


def test_south_named_with_west_continues_to_configuration():
    app_v3.reset_memory()
    app_v3.conversation_memory.update({
        "stage": "qualify",
        "catalog_flow": True,
        "part_asked": True,
        "last_agent_question": "Which part of Bengaluru are you considering — North, East, or South?",
    })
    spoken, _, stage = _turn(
        "I'm considering South or West Bengaluru. Are there any projects in West Bengaluru?"
    )
    assert CALLS == []
    assert stage == "qualify"
    low = spoken.lower()
    assert "there is no west bengaluru project" in low
    assert "south bengaluru" in low
    assert "configuration" in low
    assert "which part of bengaluru" not in low
    assert app_v3.conversation_memory["customer_part"] == "South"
    assert app_v3.conversation_memory["customer_place"] is None
    assert low.count("?") == 1


def test_a_greeting_question_is_answered_before_the_permission_question():
    speech = "May I know who is this?"
    REPLIES[speech] = (
        "I am calling from Sobha Limited regarding our residential projects in Bengaluru. "
        "It is not confirmed how this number was obtained."
    )
    app_v3.conversation_memory.update({
        "stage": "greeting",
        "last_agent_question": "Is now a good time for a quick call?",
    })
    try:
        spoken, _, stage = _turn(speech)
    finally:
        REPLIES.pop(speech, None)
    assert stage == "greeting"
    assert CALLS
    system = CALLS[-1]["json"]["messages"][0]["content"].lower()
    assert "do not ask a question." in system
    assert "do not name a price." in system
    assert "number" not in system
    low = spoken.lower()
    assert "good time" in low
    assert "sobha limited" in low
    assert "number" not in low
    assert "obtained" not in low
    assert "not confirmed" not in low
    assert low.count("?") == 1


def test_a_number_question_says_the_detail_is_unavailable():
    app_v3.conversation_memory.update({
        "stage": "greeting",
        "last_agent_question": "Is now a good time for a quick call?",
    })
    spoken, _, stage = _turn("How did you get my number?")
    assert stage == "greeting"
    assert CALLS
    system = CALLS[-1]["json"]["messages"][0]["content"]
    assert "not available" in system
    low = spoken.lower()
    assert "good time" in low
    assert "how this number was selected is not available" in low
    assert low.count("?") == 1


def test_an_unmatched_question_keeps_the_open_catalog_step():
    app_v3.conversation_memory.update({
        "stage": "qualify",
        "catalog_flow": True,
        "part_asked": True,
        "last_agent_question": "Which part of Bengaluru are you considering — North, East, or South?",
    })
    spoken, _, stage = _turn("May I know who is this? Why are you calling?")
    assert CALLS
    assert stage == "qualify"
    assert app_v3.conversation_memory["customer_part"] is None
    assert app_v3.conversation_memory["customer_place"] is None
    low = spoken.lower()
    assert "north, east, or south" in low
    assert low.count("?") == 1


def test_east_bengaluru_is_kept_and_then_asks_the_places():
    app_v3.conversation_memory.update({
        "stage": "qualify",
        "catalog_flow": True,
        "part_asked": True,
        "last_agent_question": "Which part of Bengaluru are you considering — North, East, or South?",
    })
    assert app_v3.correct_stt("East Bengaluru.", stage="qualify") == "East Bengaluru."
    spoken, _, _stage = _turn("East Bengaluru.")
    assert app_v3.conversation_memory["customer_part"] == "East"
    assert "configuration" in spoken.lower()
    spoken, _, _stage = _turn("Three BHK.")
    assert "own use" in spoken.lower()
    spoken, _, stage = _turn("That's for investment purpose.")
    assert CALLS == []
    assert stage == "qualify"
    assert "that's good" in spoken.lower()
    assert "whitefield" in spoken.lower()
    assert "panathur" in spoken.lower()
    assert "a few projects fit" not in spoken.lower()
    assert "townpark" not in spoken.lower()
    assert "1.65" not in spoken.lower()
    assert "two projects fit" not in spoken.lower()


def test_an_investment_answer_names_the_two_bedroom_match():
    app_v3.conversation_memory.update({
        "stage": "qualify",
        "catalog_flow": True,
        "part_asked": True,
        "customer_part": "East",
        "config_prompted": True,
        "customer_bedrooms": 2,
        "customer_configuration": "2 BHK",
        "purpose_prompted": True,
        "last_agent_question": "Are you looking at this for your own use, or as an investment?",
    })
    spoken, _, stage = _turn("I am looking for investment.")
    assert CALLS == []
    assert stage == "qualify"
    low = spoken.lower()
    assert "looking at this as an investment" in low
    assert "one world" in low
    assert "2 bhk" in low
    assert "whitefield" in low
    assert "1.8 crore" in low
    assert spoken.count("?") == 1


def test_covering_both_names_each_location_and_where_stays_on_the_cards():
    app_v3.conversation_memory.update({
        "stage": "qualify",
        "catalog_flow": True,
        "awaiting_suggestion": True,
        "pending_project_ids": ["sobha-neopolis", "sobha-ayana"],
        "last_agent_question": "Which one shall I tell you about, or shall I cover both?",
    })
    spoken, _, stage = _turn("You can let me know about both.")
    assert CALLS == []
    assert stage == "answer_faq"
    assert "neopolis" in spoken.lower()
    assert "ayana" in spoken.lower()
    assert "greek-themed" in spoken.lower()
    assert "modern tropical" in spoken.lower()
    assert "both are at panathur" in spoken.lower()
    assert "marathahalli" in spoken.lower()
    assert "1611" in spoken
    assert "1553" in spoken
    assert "is located" not in spoken.lower()
    assert "i'll cover" not in spoken.lower()
    assert "what would you like to know about them" not in spoken.lower()
    assert "anything else about the projects" in spoken.lower()
    spoken, _, _stage = _turn("I would like to know where exactly are the projects.")
    assert CALLS == []
    assert "neopolis" in spoken.lower()
    assert "ayana" in spoken.lower()
    assert "both at panathur" in spoken.lower()
    assert "is located" not in spoken.lower()
    assert "metro" not in spoken.lower()
    assert "electronic city" not in spoken.lower()


def test_continue_after_both_does_not_call_the_model():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "catalog_flow": True,
        "catalog_done": True,
        "active_project_ids": ["sobha-townpark", "sobha-one-world"],
        "customer_configuration": "3 BHK",
        "customer_bedrooms": 3,
    })
    spoken, _, _stage = _turn("Yeah, okay, you can continue.")
    assert CALLS == []
    assert "townpark" in spoken.lower()
    assert "one world" in spoken.lower()
    assert "electronic city" in spoken.lower()
    assert "whitefield" in spoken.lower()
    assert "anything else about the projects" in spoken.lower()
    assert "1506" not in spoken


def test_naangur_asks_for_a_repeat():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "catalog_flow": True,
        "catalog_done": True,
        "active_project_ids": ["sobha-townpark", "sobha-one-world"],
        "customer_configuration": "3 BHK",
        "last_agent_question": "What would you like to know about them?",
    })
    spoken, _, _stage = _turn("Naangur.")
    assert CALLS == []
    assert "repeat" in spoken.lower()
    assert "1506" not in spoken
    assert "luxe" not in spoken.lower()
    assert "metro" not in spoken.lower()


def test_a_location_passage_is_not_an_amenity_answer():
    assert app_v3.passage_supports_intent(
        "amenities", "LOCATION CDP Road Panathur Road Outer Ring Road"
    ) is False
    assert app_v3.passage_supports_intent(
        "amenities", "The clubhouse includes a swimming pool and a fitness room."
    ) is True
    dropped = app_v3.drop_unsupported_amenity_claims(
        "The amenities include an Aqua Park, a Kids' Zone, and a jogging track.",
        "LOCATION CDP Road Panathur Road Outer Ring Road",
    )
    assert dropped == ""
    kept = app_v3.drop_unsupported_amenity_claims(
        "The amenities include a swimming pool and a clubhouse.",
        "The clubhouse and the swimming pool are on the podium.",
    )
    assert "swimming" in kept.lower()
    assert "clubhouse" in kept.lower()
    priced = app_v3.drop_unsupported_amenity_claims(
        "The amenities open in 2028 and start from INR 9.9 Crore.",
        "The clubhouse and the swimming pool are on the podium.",
    )
    assert priced == ""


def test_a_brochure_amenity_answer_uses_the_script_question(monkeypatch):
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "catalog_flow": True,
        "catalog_done": True,
        "active_project_ids": ["sobha-neopolis", "sobha-ayana"],
        "last_agent_question": "Would you like to know anything else about the projects?",
        "last_spoken_reply": "Would you like to know anything else about the projects?",
    })
    monkeypatch.setattr(
        app_v3,
        "retrieve_context",
        lambda intent, query: (
            "SOBHA Neopolis. The clubhouse includes a swimming pool.",
            0.4,
        ),
    )
    REPLIES["Can you let me know about the amenities?"] = (
        "For SOBHA Neopolis, the amenities include an Aqua Park and a Kids' Zone. "
        "Would you like to know about the tower layouts?"
    )
    spoken, _, _stage = _turn("Can you let me know about the amenities?")
    REPLIES.pop("Can you let me know about the amenities?", None)
    low = spoken.lower()
    assert "aqua" not in low
    assert "tower" not in low
    assert "not confirmed" in low
    assert low.count("?") == 1
    assert "what else would you like to know" in low or "anything else" in low


def test_a_repeated_amenity_answer_names_the_other_project():
    app_v3.conversation_memory.update({
        "active_project_ids": ["sobha-neopolis", "sobha-ayana"],
        "last_spoken_reply": (
            "For SOBHA Neopolis, the amenities include a swimming pool and a clubhouse. "
            "What else would you like to know?"
        ),
    })
    repeated = (
        "For SOBHA Neopolis, the amenities include a swimming pool and a clubhouse."
    )
    assert app_v3._repeats_last_amenity(repeated) is True
    other = app_v3._other_project_amenity_line()
    assert "Ayana" in other
    assert "not confirmed" in other.lower()
    assert "Neopolis" not in other


def test_neopolis_and_ayana_amenities_come_from_the_brochure():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "catalog_flow": True,
        "catalog_done": True,
        "active_project_ids": ["sobha-neopolis", "sobha-ayana"],
        "last_agent_question": "Would you like to know anything else about the projects?",
    })
    spoken, _, _stage = _turn(
        "I don't know, can you let me know about the amenities of the projects?"
    )
    low = spoken.lower()
    assert "that's alright" not in low
    assert "don't have that detail" not in low
    assert "sales team can share the latest amenities" not in low
    assert CALLS
    prompt = CALLS[0]["json"]["messages"][1]["content"]
    assert "Brochure excerpts:" in prompt
    assert "SOBHA Neopolis" in prompt
    assert "SOBHA Ayana" in prompt


def test_townpark_amenities_stay_written_and_neopolis_price_stays_on_the_card():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "active_project_ids": ["sobha-townpark"],
        "last_agent_question": "Would you like to hear about the amenities?",
    })
    spoken, _, _stage = _turn("Yes.")
    assert CALLS == []
    assert "clubhouses, swimming pools, sports courts" in spoken.lower()

    CALLS.clear()
    app_v3.reset_memory()
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "catalog_done": True,
        "active_project_ids": ["sobha-neopolis"],
        "last_agent_question": "What would you like to know about it?",
    })
    spoken, _, _stage = _turn("What is the price?")
    assert CALLS == []
    assert "SOBHA Neopolis" in spoken
    assert "INR 2.3 Crore" in spoken


def test_an_unsure_reply_after_both_projects_asks_what_else():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "catalog_flow": True,
        "catalog_done": True,
        "active_project_ids": ["sobha-neopolis", "sobha-ayana"],
        "customer_purpose": "investment",
        "covered_topics": ["location"],
        "pair_briefed": True,
        "last_agent_question": "What would you like to know about them?",
    })
    spoken, _, _stage = _turn("Not sure what task.")
    assert CALLS == []
    assert "kind of home" not in spoken.lower()
    assert "anything else about the projects" in spoken.lower()


def test_a_yes_to_one_project_gives_the_place_and_configuration():
    app_v3.conversation_memory.update({
        "stage": "qualify",
        "catalog_flow": True,
        "awaiting_suggestion": True,
        "pending_project_ids": ["sobha-altair"],
        "customer_part": "East",
        "customer_bedrooms": 3,
        "customer_configuration": "3 BHK",
        "customer_place": "Sarjapur",
        "last_agent_question": (
            "SOBHA Altair, near Sarjapur, starts from INR 3.6 Crore. "
            "Shall I tell you about that?"
        ),
    })
    spoken, _, stage = _turn("Yeah, you can let me know about that.")
    assert CALLS == []
    assert stage == "answer_faq"
    low = spoken.lower()
    assert "shall i tell you about that" not in low
    assert "luxury homes" in low
    assert "off sarjapur" in low
    assert "stay with" not in low
    assert "what would you like to know about it" not in low
    assert "1506" not in spoken
    spoken, _, _stage = _turn("Yeah, you already told that. Do you have any other details?")
    assert CALLS == []
    low = spoken.lower()
    assert "1894" in spoken
    assert "2570" in spoken
    assert "luxe" not in low
    assert "1506" not in spoken
    assert "altair" in low


def test_a_later_place_switches_to_the_matching_project():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "catalog_flow": True,
        "catalog_done": True,
        "active_project_ids": ["sobha-townpark"],
        "customer_part": "South",
        "customer_bedrooms": 3,
        "customer_configuration": "3 BHK",
        "customer_purpose": "investment",
        "price_stated": True,
        "last_agent_question": "SOBHA Townpark starts from INR 1.65 Crore.",
    })
    spoken, _, stage = _turn("No, I meant Bannerghatta.")
    assert CALLS == []
    assert stage == "qualify"
    low = spoken.lower()
    assert "magnus" in low
    assert "3.4" in spoken
    assert "bannerghatta" in low
    assert "do not have details" not in low
    spoken, _, stage = _turn("Yeah, you can let me know about that.")
    assert CALLS == []
    assert stage == "answer_faq"
    low = spoken.lower()
    assert "magnus" in low
    assert "eco-luxe" in low
    assert "bannerghatta main road" in low
    assert "stay with" not in low
    assert "what would you like to know about it" not in low
    assert "1506" not in spoken
    assert "luxe" not in low or "eco-luxe" in low


ANTHONY_PLACE = (
    "No, actually I am interested to know about the projects near Banner, "
    "not Banargatta but Banashankari."
)


def _magnus_offer():
    app_v3.conversation_memory.update({
        "stage": "qualify",
        "catalog_flow": True,
        "part_asked": True,
        "config_prompted": True,
        "purpose_prompted": True,
        "customer_part": "South",
        "customer_bedrooms": 3,
        "customer_configuration": "3 BHK",
        "customer_purpose": "live",
        "customer_place": "Bannerghatta",
        "narrow_asked": True,
        "awaiting_suggestion": True,
        "pending_project_ids": ["sobha-magnus"],
        "last_agent_question": (
            "We have SOBHA Magnus, near Bannerghatta, with 3 BHK residences, "
            "whose price starts from INR 3.4 Crore. "
            "Would you be interested to know about the project?"
        ),
    })


def _magnus_open():
    _magnus_offer()
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "catalog_done": True,
        "awaiting_suggestion": False,
        "active_project_ids": ["sobha-magnus"],
        "pending_project_ids": [],
        "price_stated": True,
    })


def test_a_different_place_replaces_the_waiting_offer():
    _magnus_offer()
    spoken, _, stage = _turn(ANTHONY_PLACE)
    assert CALLS == []
    assert stage == "qualify"
    low = spoken.lower()
    assert "valley view" in low
    assert "banashankari" in low
    assert "magnus" not in low
    assert "main road" not in low
    assert app_v3.conversation_memory["customer_place"] == "Banashankari"
    assert app_v3.conversation_memory["customer_bedrooms"] == 3


def test_a_different_place_replaces_the_open_project():
    _magnus_open()
    spoken, _, stage = _turn(ANTHONY_PLACE)
    assert CALLS == []
    assert stage == "qualify"
    low = spoken.lower()
    assert "valley view" in low
    assert "banashankari" in low
    assert "magnus" not in low
    assert "main road" not in low


def test_a_place_after_but_is_the_one_being_chosen():
    _magnus_offer()
    spoken, _, stage = _turn("Not Bannerghatta but Banashankari.")
    assert CALLS == []
    assert stage == "qualify"
    low = spoken.lower()
    assert "valley view" in low
    assert "banashankari" in low
    assert "magnus" not in low


def test_a_later_part_replaces_the_open_project():
    _magnus_open()
    spoken, _, stage = _turn("I want to look at North Bengaluru instead.")
    assert CALLS == []
    assert stage == "qualify"
    low = spoken.lower()
    assert "birdsong" in low
    assert "magnus" not in low
    assert "bannerghatta" not in low
    assert app_v3.conversation_memory["customer_part"] == "North"
    assert app_v3.conversation_memory["customer_bedrooms"] == 3
    assert app_v3.conversation_memory["customer_place"] is None


def test_a_later_configuration_replaces_the_open_project():
    _magnus_open()
    spoken, _, stage = _turn("I want a 2 BHK instead.")
    assert CALLS == []
    assert stage == "qualify"
    low = spoken.lower()
    assert "magnus" not in low
    assert "main road" not in low
    assert "townpark" in low or "valley view" in low
    assert app_v3.conversation_memory["customer_bedrooms"] == 2
    assert app_v3.conversation_memory["customer_part"] == "South"


def test_where_is_it_stays_on_the_open_project():
    _magnus_open()
    spoken, _, stage = _turn("Where is it?")
    assert CALLS == []
    assert stage == "answer_faq"
    low = spoken.lower()
    assert "bannerghatta" in low
    assert "magnus" in low


def test_a_yes_to_the_townpark_options_speaks_the_stored_ranges():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "catalog_flow": True,
        "catalog_done": True,
        "active_project_ids": ["sobha-townpark"],
        "customer_configuration": "3 BHK",
        "customer_bedrooms": 3,
        "last_agent_question": "Would you like to know about the 3 BHK options we have here?",
    })
    spoken, _, _stage = _turn("That's what I asked.")
    assert CALLS == []
    assert "1506" in spoken
    assert "1842" in spoken
    assert "luxe" in spoken.lower()
    assert "grande" in spoken.lower()


def test_an_open_configuration_stays_with_apartments_and_one_world():
    app_v3.conversation_memory.update({
        "stage": "qualify",
        "catalog_flow": True,
        "part_asked": True,
        "customer_part": "East",
        "config_prompted": True,
        "last_agent_question": "May I know which configuration you are interested in?",
    })
    spoken, _, _stage = _turn("I haven't finalized that. I can decide it later.")
    assert CALLS == []
    assert app_v3.conversation_memory["configuration_skipped"] is True
    low = spoken.lower()
    assert "own use" in low
    assert "bedroom count" not in low
    assert "chikka" not in low
    spoken, _, _stage = _turn("It's to live in.")
    assert CALLS == []
    low = spoken.lower()
    assert "whitefield" in low
    assert "panathur" in low
    assert "chikka" not in low
    assert "kannamangala" not in low
    spoken, _, stage = _turn("I am looking closer to Whitefield.")
    assert CALLS == []
    assert "one world" in spoken.lower()
    assert "1.8 crore" in spoken.lower()
    assert "interested to know about the project" in spoken.lower()
    spoken, _, stage = _turn("Yeah, you can let me know about that.")
    assert CALLS == []
    assert stage == "answer_faq"
    low = spoken.lower()
    assert "shall i tell you about that" not in low
    assert "next-gen" in low
    assert "greater whitefield" in low
    assert "1063" in spoken
    assert "what would you like to know about it" not in low
    assert "bedroom count" not in low
    spoken, _, _stage = _turn("You can continue.")
    assert CALLS == []
    low = spoken.lower()
    assert "1063" in spoken
    assert "2415" in spoken
    assert "luxe" not in low
    assert "bedroom" not in low
    spoken, _, _stage = _turn("Can I know where exactly the project is located?")
    assert CALLS == []
    assert "exact location" in spoken.lower()
    assert "is at whitefield." not in spoken.lower()
    spoken, _, stage = _turn("No, I am good.")
    assert stage == "propose_slot"
    spoken, _, stage = _turn("I will look into the project and decide later.")
    assert CALLS == []
    assert stage == "closed"
    assert "call you back" in spoken.lower()
    assert "?" not in spoken


def test_another_project_does_not_inherit_townpark_sizes():
    app_v3.conversation_memory.update({
        "active_project_ids": ["sobha-altair"],
        "customer_configuration": "3 BHK",
    })
    fixed = app_v3.use_unit_sizes(
        "Okay, that's fine.",
        "Understood. 3 BHK Luxe is 1506 to 1514 sq. ft. "
        "3 BHK Grande is 1842 to 2547 sq. ft. Which size within this range interests you?",
    )
    low = fixed.lower()
    assert "1506" not in fixed
    assert "luxe" not in low
    assert "altair" in low
    assert "1894" in fixed


def test_the_judge_receives_the_named_project_card():
    from local_call.server import project_facts

    facts = project_facts({
        "turns": [
            {
                "customer": "I am looking closer to Sarjapur.",
                "reply": "SOBHA Altair, near Sarjapur, starts from INR 3.6 Crore.",
            }
        ]
    })
    blob = " ".join(facts["catalog_cards"]).lower()
    assert "altair" in blob
    assert "3.6" in blob
    assert facts["sizes_apply_to"] == "SOBHA Townpark only"


def _infinia_offer():
    app_v3.conversation_memory.update({
        "stage": "qualify",
        "catalog_flow": True,
        "awaiting_suggestion": True,
        "pending_project_ids": ["sobha-infinia"],
        "customer_part": "East",
        "configuration_skipped": True,
        "customer_purpose": "investment",
        "purpose_prompted": True,
        "last_agent_question": (
            "SOBHA Infinia, near Koramangala, starts from INR 4.3 Crore. "
            "Shall I tell you about that?"
        ),
    })


def test_a_hold_during_the_offer_does_not_repeat_it():
    _infinia_offer()
    spoken, _, stage = _turn("One minute.")
    assert CALLS == []
    assert stage == "qualify"
    assert "i will wait" in spoken.lower()
    assert "shall i tell you" not in spoken.lower()
    assert "4.3" not in spoken
    spoken, _, _stage = _turn("One minute wait, do one minute.")
    assert CALLS == []
    assert "i will wait" in spoken.lower()
    assert "shall i tell you" not in spoken.lower()


def test_tamil_opens_the_offered_project():
    _infinia_offer()
    spoken, _, stage = _turn("Can you speak in Tamil?")
    assert CALLS == []
    assert stage == "answer_faq"
    low = spoken.lower()
    assert app_v3.customer_language() == "ta-IN"
    assert "i can continue in english" not in low
    assert "infinia" in low
    assert "koramangala" in low

    app_v3.reset_memory()
    CALLS.clear()
    _infinia_offer()
    spoken, _, _stage = _turn("Can you speak in French?")
    assert "i can continue in english" in spoken.lower()
    assert app_v3.customer_language() == "en-IN"


def test_hindi_and_already_told_move_on_from_the_offer():
    _infinia_offer()
    spoken, _, stage = _turn("Can you speak in Hindi?")
    assert CALLS == []
    assert stage == "answer_faq"
    low = spoken.lower()
    assert app_v3.customer_language() == "hi-IN"
    assert "i can continue in english" not in low
    assert "infinia" in low
    assert "ultra-luxe" in low
    assert "koramangala" in low
    assert "what would you like to know about it" not in low
    assert "shall i tell you about that" not in low
    assert "4.3" not in spoken

    app_v3.reset_memory()
    CALLS.clear()
    _infinia_offer()
    spoken, _, stage = _turn("You already told me about that.")
    assert CALLS == []
    assert stage == "answer_faq"
    low = spoken.lower()
    assert "infinia" in low
    assert "ultra-luxe" in low
    assert "koramangala" in low
    assert "what would you like to know about it" not in low
    assert "shall i tell you about that" not in low
    assert "4.3" not in spoken


def test_planning_the_visit_later_closes():
    app_v3.conversation_memory.update({
        "stage": "propose_slot",
        "catalog_flow": True,
        "catalog_done": True,
        "visit_offered": True,
        "active_project_ids": ["sobha-infinia"],
        "configuration_skipped": True,
        "last_agent_question": "Would you like to schedule a site visit to SOBHA Infinia?",
    })
    spoken, _, stage = _turn("I will plan and decide it later.")
    assert CALLS == []
    assert stage == "closed"
    assert "call you back" in spoken.lower()
    assert "1768" not in spoken
    assert "bedroom" not in spoken.lower()

    app_v3.reset_memory()
    CALLS.clear()
    app_v3.conversation_memory.update({
        "stage": "propose_slot",
        "catalog_flow": True,
        "catalog_done": True,
        "visit_offered": True,
        "active_project_ids": ["chartered-birdsong"],
        "last_agent_question": "Would you like to schedule a site visit to Chartered Birdsong?",
    })
    spoken, _, stage = _turn("I will decide and tell you later.")
    assert CALLS == []
    assert stage == "closed"
    assert "call you back" in spoken.lower()
    assert "have a good day" in spoken.lower()

    app_v3.reset_memory()
    CALLS.clear()
    app_v3.conversation_memory.update({
        "stage": "propose_slot",
        "catalog_flow": True,
        "visit_offered": True,
        "active_project_ids": ["sobha-valley-view"],
        "last_agent_question": "Would you like to schedule a site visit to SOBHA Valley View?",
    })
    spoken, _, stage = _turn("I would like to know the price.")
    assert stage != "closed"


def test_an_open_configuration_drops_a_bedroom_choice():
    app_v3.conversation_memory.update({
        "configuration_skipped": True,
        "active_project_ids": ["sobha-infinia"],
        "catalog_flow": True,
        "catalog_done": True,
    })
    fixed = app_v3.leave_closed_configuration(
        "Okay, that's fine.",
        "SOBHA Infinia offers 3 and 4 Bed Residences, 1768 to 3264 sq. ft. "
        "Would you prefer the 3 bedroom or 4 bedroom range?",
    )
    low = fixed.lower()
    assert "prefer the 3" not in low
    assert "1768" in fixed


def test_a_price_approval_does_not_reread_the_size():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "catalog_flow": True,
        "catalog_done": True,
        "price_stated": True,
        "active_project_ids": ["chartered-birdsong"],
        "customer_part": "North",
        "customer_purpose": "live",
        "last_agent_question": "Chartered Birdsong starts from INR 1.2 Crore.",
    })
    spoken, _, stage = _turn("Okay, and that's fine.")
    assert CALLS == []
    assert stage == "answer_faq"
    low = spoken.lower()
    assert "understood" in low
    assert "anything else" in low
    assert "933" not in spoken
    assert "5000" not in spoken


def test_a_location_question_answers_both_offered_projects():
    app_v3.conversation_memory.update({
        "stage": "qualify",
        "catalog_flow": True,
        "awaiting_suggestion": True,
        "pending_project_ids": ["sobha-townpark", "sobha-valley-view"],
        "customer_part": "South",
        "customer_bedrooms": 2,
        "customer_configuration": "2 BHK",
        "last_agent_question": (
            "SOBHA Townpark starts from INR 1.65 Crore. "
            "SOBHA Valley View starts from INR 2 Crore. "
            "Which one shall I tell you about, or shall I cover both?"
        ),
    })
    spoken, _, stage = _turn("Can you let me the exact location of the projects.")
    assert CALLS == []
    assert stage == "answer_faq"
    low = spoken.lower()
    assert "near electronic city" in low
    assert "banashankari" in low
    assert "which one shall i" not in low
    assert "1.65" not in spoken
    assert "2 crore" not in low
    spoken, _, _stage = _turn(
        "I got that. I wanted to know about the exact location of "
        "the Shobha Valley View and Townpark."
    )
    assert CALLS == []
    low = spoken.lower()
    assert "exact location" in low
    assert "which one shall i" not in low
    assert "1.65" not in spoken


def test_bannerghatta_is_introduced_and_a_four_bedroom_price_is_answered():
    app_v3.conversation_memory.update({
        "stage": "qualify",
        "catalog_flow": True,
        "part_asked": True,
        "config_prompted": True,
        "configuration_skipped": True,
        "purpose_prompted": True,
        "customer_part": "South",
        "customer_purpose": "live",
        "last_agent_question": (
            "Okay, that's good. Are you looking closer to Electronic City, "
            "Bannerghatta, or Banashankari?"
        ),
    })
    spoken, _, stage = _turn("I'm looking closer to Bannerghatta.")
    assert CALLS == []
    assert stage == "qualify"
    low = spoken.lower()
    assert "we have sobha magnus" in low
    assert "near bannerghatta" in low
    assert "3.4 crore" in low
    assert "interested to know about the project" in low
    assert "shall i tell you about that" not in low
    spoken, _, stage = _turn("Yeah, you can let me know about that project.")
    assert CALLS == []
    assert stage == "answer_faq"
    low = spoken.lower()
    assert "eco-luxe" in low
    assert "bannerghatta main road" in low
    assert "3 and 4" in low
    assert "1856" in spoken
    assert "2578" in spoken
    assert "stay with" not in low
    assert "what would you like to know about it" not in low
    spoken, _, _stage = _turn("So what is the price of 4 BHK?")
    assert CALLS == []
    low = spoken.lower()
    assert "3.4 crore" in low
    assert "4 bedroom" in low
    assert "1856" not in spoken
    spoken, _, _stage = _turn("Okay, that's fine.")
    assert CALLS == []
    low = spoken.lower()
    assert "understood" in low
    assert "anything else about the project" in low
    assert "1856" not in spoken
    assert "noted" not in low


def test_a_garbled_purpose_and_covering_both_gives_the_brief():
    app_v3.conversation_memory.update({
        "stage": "qualify",
        "catalog_flow": True,
        "part_asked": True,
        "config_prompted": True,
        "configuration_skipped": True,
        "purpose_prompted": True,
        "customer_part": "East",
        "last_agent_question": "Are you looking at this for your own use, or as an investment?",
    })
    spoken, _, stage = _turn("IHT 11.")
    assert CALLS == []
    assert stage == "qualify"
    low = spoken.lower()
    assert "didn't catch" in low
    assert "own use" in low
    assert "that's good" not in low
    assert "whitefield" not in low
    spoken, _, _stage = _turn("It's to live in.")
    assert CALLS == []
    assert "panathur" in spoken.lower()
    spoken, _, _stage = _turn("I am looking somewhere closer to Panathur.")
    assert CALLS == []
    assert "neopolis" in spoken.lower()
    assert "ayana" in spoken.lower()
    spoken, _, stage = _turn(
        "You can cover both because I am not sure what are the projects regarding."
    )
    assert CALLS == []
    assert stage == "answer_faq"
    low = spoken.lower()
    assert "greek-themed" in low
    assert "modern tropical" in low
    assert "both are at panathur" in low
    assert "1611" in spoken
    assert "1553" in spoken
    assert "anything else about the projects" in low
    assert "i'll cover" not in low
    assert "what would you like to know about them" not in low
    spoken, _, _stage = _turn("I'm not sure what to ask.")
    assert CALLS == []
    low = spoken.lower()
    assert "anything else about the project." not in low
    assert "projects" in low or "site visit" in low


def test_a_townpark_yes_asks_what_else_and_a_floor_plan_stays_with_the_advisor():
    app_v3.conversation_memory.update({
        "stage": "qualify",
        "catalog_flow": True,
        "awaiting_suggestion": True,
        "pending_project_ids": ["sobha-townpark"],
        "customer_part": "South",
        "customer_bedrooms": 3,
        "customer_configuration": "3 BHK",
        "customer_place": "Electronic City",
        "purpose_skipped": True,
        "last_agent_question": (
            "We have SOBHA Townpark, near Electronic City, "
            "whose price starts from INR 1.65 Crore. "
            "Would you be interested to know about the project?"
        ),
    })
    spoken, _, stage = _turn("Yeah, you can let me know.")
    assert CALLS == []
    assert stage == "answer_faq"
    low = spoken.lower()
    assert "new york" in low
    assert "electronic city" in low
    assert "anything else about the project" in low
    assert "1506" not in spoken
    assert "what would you like to know about it" not in low
    spoken, _, stage = _turn("I'm good.")
    assert CALLS == []
    assert stage == "propose_slot"
    assert "site visit" in spoken.lower()
    spoken, _, stage = _turn(
        "Can you share me any information such as floor plan and all, then I will decide."
    )
    assert CALLS == []
    assert stage == "closed"
    low = spoken.lower()
    assert "1506" in spoken
    assert "1842" in spoken
    assert "sales advisor can share the floor plans" in low
    assert "have a good day" in low
    assert "don't have a floor plan" not in low
    assert "anything else" not in low
    assert "site visit" not in low


def test_a_budget_below_two_crore_stays_in_east():
    app_v3.conversation_memory.update({
        "stage": "qualify",
        "catalog_flow": True,
        "awaiting_suggestion": True,
        "pending_project_ids": ["sobha-infinia"],
        "customer_part": "East",
        "customer_place": "Koramangala",
        "configuration_skipped": True,
        "purpose_prompted": True,
        "customer_purpose": "investment",
        "last_agent_question": (
            "We have SOBHA Infinia, near Koramangala, "
            "whose price starts from INR 4.3 Crore. "
            "Would you be interested to know about the project?"
        ),
    })
    spoken, _, stage = _turn("For me, my budget is below 2 crore.")
    assert CALLS == []
    assert stage == "qualify"
    low = spoken.lower()
    assert "one world" in low
    assert "1.8 crore" in low
    assert "sacred grove" in low
    assert "86 lakh" in low
    assert "nothing stored" not in low
    assert "valley view" not in low


def test_a_north_budget_below_one_crore_names_the_east_project():
    app_v3.conversation_memory.update({
        "stage": "qualify",
        "catalog_flow": True,
        "awaiting_suggestion": True,
        "pending_project_ids": ["chartered-birdsong"],
        "customer_part": "North",
        "purpose_skipped": True,
        "last_agent_question": (
            "We have Chartered Birdsong, near Rajanukunte, "
            "whose price starts from INR 1.2 Crore. "
            "Would you be interested to know about the project?"
        ),
    })
    spoken, _, stage = _turn("Is there anything below 1 crore?")
    assert CALLS == []
    assert stage == "qualify"
    low = spoken.lower()
    assert "there is no north bengaluru project below 1 crore" in low
    assert "sacred grove by the lake in east bengaluru starts from inr 86 lakh" in low
    assert "shall i tell you about that" in low
    assert "nothing stored" not in low
    assert "look further" not in low
    assert "1.0" not in spoken
    spoken, _, stage = _turn("Yeah, you can let me know.")
    assert CALLS == []
    assert stage == "answer_faq"
    low = spoken.lower()
    assert "sacred grove" in low
    assert "chikka tirupathi" in low
    assert "anything else about the project" in low


def test_floor_plans_during_a_visit_close_with_the_advisor():
    app_v3.conversation_memory.update({
        "stage": "propose_slot",
        "catalog_flow": True,
        "catalog_done": True,
        "visit_offered": True,
        "active_project_ids": ["sobha-valley-view"],
        "customer_part": "South",
        "last_agent_question": "Would you like to schedule a site visit to SOBHA Valley View?",
        "last_spoken_reply": (
            "SOBHA Valley View offers 2 and 3 Bed Residences, 1304 to 1817 sq. ft. "
            "Would you like to know anything else about the project?"
        ),
    })
    spoken, _, stage = _turn(
        "Could you arrange to send me the floor plans, then I will decide."
    )
    assert CALLS == []
    assert stage == "closed"
    low = spoken.lower()
    assert "sales advisor can share the floor plans" in low
    assert "have a good day" in low
    assert "1304" not in spoken
    assert "1817" not in spoken


def test_an_east_place_question_does_not_lock_townpark():
    app_v3.conversation_memory.update({
        "stage": "qualify",
        "catalog_flow": True,
        "part_asked": True,
        "customer_part": "East",
        "config_prompted": True,
        "customer_bedrooms": 3,
        "customer_configuration": "3 BHK",
        "purpose_prompted": True,
        "customer_purpose": "investment",
        "last_agent_question": (
            "Are you looking closer to Whitefield, Panathur, Sarjapur, "
            "Koramangala, or Bhoganahalli?"
        ),
    })
    spoken, _, stage = _turn("Yes, I am looking near Townpark.")
    assert CALLS == []
    assert stage == "qualify"
    assert app_v3.conversation_memory["active_project_ids"] == []
    low = spoken.lower()
    assert "townpark" not in low
    assert "panathur" in low
    assert "whitefield" in low


def test_khoramangala_is_koramangala_and_stays_in_english():
    app_v3.conversation_memory.update({
        "stage": "qualify",
        "catalog_flow": True,
        "part_asked": True,
        "customer_part": "East",
        "config_prompted": True,
        "customer_bedrooms": 3,
        "customer_configuration": "3 BHK",
        "purpose_prompted": True,
        "customer_purpose": "live",
        "last_agent_question": (
            "Are you looking closer to Whitefield, Panathur, Sarjapur, "
            "Koramangala, or Bhoganahalli?"
        ),
    })
    app_v3.note_detected_language("kn-IN", "Khoramangala.")
    spoken, _, stage = _turn("Khoramangala.")
    assert CALLS == []
    assert stage == "qualify"
    assert app_v3.customer_language() == "en-IN"
    assert app_v3.conversation_memory["customer_place"] == "Koramangala"
    low = spoken.lower()
    assert "infinia" in low
    assert "koramangala" in low
    assert "closer to" not in low


def _magnus_id():
    for project in app_v3.catalog.PROJECTS:
        if "magnus" in project["spoken"].lower():
            return project["id"]
    raise AssertionError("SOBHA Magnus is not on the project card")


def _ready_magnus():
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "catalog_flow": True,
        "catalog_done": True,
        "active_project_ids": [_magnus_id()],
        "customer_configuration": "3 BHK",
        "customer_purpose": "live",
        "price_stated": True,
        "last_agent_question": "What would you like to know about it?",
        "last_spoken_reply": "What would you like to know about it?",
    })


def test_okay_fine_and_you_can_proceed_stay_on_the_script():
    for speech in ("Okay, fine.", "Fine.", "Okay, you can proceed."):
        _ready_magnus()
        app_v3.conversation_memory["last_spoken_reply"] = (
            "SOBHA Magnus offers 3 and 4 Bed Residences, 1856 sq. ft. to 2578 sq. ft."
        )
        CALLS.clear()
        spoken, _, _stage = _turn(speech)
        assert CALLS == [], speech
        low = spoken.lower()
        assert "1856" not in spoken
        assert "kalena" not in low
        assert "that's alright" in low
        assert "what else" in low or "anything else" in low


def test_you_can_proceed_after_the_greeting_asks_for_the_name():
    spoken, _, stage = _turn("You can proceed.")
    assert CALLS == []
    assert stage == "qualify"
    assert "name" in spoken.lower()


def test_a_building_area_question_speaks_the_card_sentence():
    _ready_magnus()
    spoken, _, _stage = _turn("What is the building area?")
    assert CALLS == []
    low = spoken.lower()
    assert "1856" in spoken
    assert "2578" in spoken
    assert "kalena" not in low
    assert "not confirmed" not in low
    assert "?" not in spoken


def test_a_repeated_area_answer_moves_to_the_next_question():
    _ready_magnus()
    first, _, _stage = _turn("What is the building area?")
    assert "1856" in first
    CALLS.clear()
    spoken, _, _stage = _turn("What is the exact area?")
    assert CALLS == []
    assert "1856" not in spoken
    assert "2578" not in spoken
    low = spoken.lower()
    assert "what else" in low or "anything else" in low


def test_an_unwritten_place_time_and_date_are_not_spoken(monkeypatch):
    _ready_magnus()
    monkeypatch.setattr(app_v3, "_load_focus_brochures", lambda projects: None)
    monkeypatch.setattr(
        app_v3,
        "retrieve_context",
        lambda intent, query: ("SOBHA Magnus is on Bannerghatta Main Road.", 0.4),
    )
    spoken, _, _stage = _turn("How far is Kalena Agrahara metro?")
    assert CALLS == []
    low = spoken.lower()
    assert "not confirmed" in low
    assert "kalena" not in low
    assert "minute" not in low
    assert "2026" not in low
    assert "december" not in low


def test_a_written_brochure_sentence_is_spoken_for_that_place(monkeypatch):
    _ready_magnus()
    sentence = "Kalena Agrahara Metro is a short walk from the project."
    monkeypatch.setattr(app_v3, "_load_focus_brochures", lambda projects: None)
    monkeypatch.setattr(
        app_v3,
        "retrieve_context",
        lambda intent, query: (sentence, 0.4),
    )
    spoken, _, _stage = _turn("How far is Kalena Agrahara metro?")
    assert CALLS == []
    assert sentence in spoken
    assert "landmark" not in spoken.lower()
    assert spoken.count("?") == 0


def test_the_model_cannot_add_an_unasked_place(monkeypatch):
    _ready_magnus()
    monkeypatch.setattr(app_v3, "_load_focus_brochures", lambda projects: None)
    monkeypatch.setattr(
        app_v3,
        "retrieve_context",
        lambda intent, query: ("SOBHA Magnus is an eco-luxe project.", 0.2),
    )
    question = "Is the construction quality good?"
    REPLIES[question] = (
        "The homes are well built. It is a 10 minute walk to Kalena Agrahara Metro, "
        "and Pink Line Phase 2 opens by December 2026. "
        "Would you like to know about landmarks near Kalena Agrahara?"
    )
    spoken, _, _stage = _turn(question)
    REPLIES.pop(question, None)
    low = spoken.lower()
    assert "kalena" not in low
    assert "december" not in low
    assert "2026" not in low
    assert "landmark" not in low
    assert "minute" not in low
    assert "not confirmed" in low
