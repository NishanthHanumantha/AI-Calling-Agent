"""Offline checks for the Version4 full-call evaluator."""

from pathlib import Path

from local_call.call_record import CallLog
from local_call.evaluate import evaluate_saved_call
from local_call.judge import judge_call
from local_call.measured import recommended_change, score_measured
from local_call.scorecard import render_scorecard


def _record():
    return {
        "call_id": "sample",
        "caller_model": "sarvam-105b-conversations",
        "turns": [
            {
                "turn_index": 1,
                "customer": None,
                "reply": "Is now a good time for a quick call?",
                "stage": "greeting",
                "stt_ms": None,
                "llm_ms": None,
                "tts_ms": 400,
            },
            {
                "turn_index": 2,
                "customer": "Yes, I can speak now.",
                "reply": "Which configuration are you looking for?",
                "stage": "qualify",
                "stt_ms": 700,
                "llm_ms": None,
                "tts_ms": 500,
            },
            {
                "turn_index": 3,
                "customer": "I'm not sure.",
                "reply": "Which configuration are you looking for?",
                "stage": "qualify",
                "stt_ms": 650,
                "llm_ms": None,
                "tts_ms": 480,
            },
            {
                "turn_index": 4,
                "customer": "1 BHK.",
                "reply": "Our 1 BHK Luxe apartments are 754 sq. ft. Would you like to know more about the layout?",
                "stage": "answer_faq",
                "stt_ms": 800,
                "llm_ms": 8460,
                "tts_ms": 900,
            },
            {
                "turn_index": 5,
                "customer": "Yes, I would like to know.",
                "reply": "Would you like to know more about the layout?",
                "stage": "answer_faq",
                "stt_ms": 900,
                "llm_ms": 9000,
                "tts_ms": 700,
            },
            {
                "turn_index": 6,
                "customer": "No, I'm good.",
                "reply": "Would you like to schedule a site visit to SOBHA Townpark?",
                "stage": "propose_slot",
                "stt_ms": 600,
                "llm_ms": None,
                "tts_ms": 650,
            },
        ],
    }


def test_call_log_saves_timings(tmp_path: Path):
    log = CallLog()
    log.add_reply("Hello?", "greeting", None)
    log.note_tts(120)
    log.note_stt("Yes.", 300)
    log.add_reply("Which configuration?", "qualify", 2000, customer="Yes.")
    saved = log.save(tmp_path)
    text = saved.read_text(encoding="utf-8")
    assert "sarvam-105b-conversations" in text
    assert '"stt_ms": 300' in text
    assert '"llm_ms": 2000' in text
    assert '"tts_ms": 120' in text


def test_measured_scores_cover_the_call():
    measured = score_measured(_record())
    assert measured["latency"]["llm"]["n"] == 2
    assert measured["latency"]["llm"]["avg_ms"] == 8730
    assert measured["stage_path"] == ["greeting", "qualify", "answer_faq", "propose_slot"]
    assert [item["turn_index"] for item in measured["repeated_questions"]] == [3, 5]
    assert measured["premature_site_visits"] == []
    assert measured["repeated_configuration_prompts"] == [3]
    fit = {item["turn_index"]: item["fit"] for item in measured["last_answer_fit"]}
    assert fit[2] is True
    assert fit[3] is True
    assert fit[5] is True
    assert "Stop repeating the question at turn 3" in recommended_change(measured)


def test_judge_unavailable_without_a_key(monkeypatch):
    for name in ("LIVE_EVAL_JUDGE_API_KEY", "JUDGE_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    judged = judge_call(_record(), {"project": {}})
    assert judged["status"] == "unavailable"
    assert judged["criteria"]["intent_accuracy"]["na"] is True
    assert judged["criteria"]["intent_accuracy"]["score"] is None


def test_judge_reads_claude_and_refuses_the_caller(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("LIVE_EVAL_JUDGE_MODEL", "sarvam-105b-conversations")
    judged = judge_call(_record(), {"project": {}})
    assert judged["status"] == "unavailable"
    assert "same as the caller" in judged["reason"]


def test_scorecard_keeps_measured_scores_when_the_judge_is_absent(tmp_path: Path, monkeypatch):
    for name in ("LIVE_EVAL_JUDGE_API_KEY", "JUDGE_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    result = evaluate_saved_call(_record(), tmp_path, {"project": {}})
    card = (tmp_path / result["scorecard"]).read_text(encoding="utf-8")
    assert "| Model | 8.7 s |" in card
    assert "Judged section unavailable" in card
    assert "Stop repeating the question at turn 3" in card
    assert "app_v3.py" not in card


def test_scorecard_uses_a_separate_judge_reply(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.delenv("LIVE_EVAL_JUDGE_MODEL", raising=False)

    class _Response:
        status_code = 200

        def json(self):
            return {
                "content": [
                    {
                        "type": "text",
                        "text": (
                            '{"summary":"The layout question was repeated.",'
                            '"recommended_change":"Answer the layout question.",'
                            '"criteria":{"intent_accuracy":{"score":0,"na":false,'
                            '"turn_indices":[5],"evidence":"Yes was not answered."}}}'
                        ),
                    }
                ]
            }

    def poster(url, headers, json, timeout):
        assert url.endswith("/messages")
        assert headers["x-api-key"] == "test-key"
        return _Response()

    result = evaluate_saved_call(_record(), tmp_path, {"sizes": {}}, poster=poster)
    card = (tmp_path / result["scorecard"]).read_text(encoding="utf-8")
    assert "| Judge | claude-opus-5-5 |" in card
    assert "| Intent | Fail | 5 |" in card
    assert "Stop repeating the question at turn 3" in card
    text = render_scorecard(_record(), result["measured"], result["judged"])
    assert "Answer the layout question." not in text


def _open_configuration_call():
    return {
        "call_id": "20261014T091409Z",
        "caller_model": "sarvam-105b-conversations",
        "turns": [
            {
                "turn_index": 1,
                "customer": None,
                "reply": (
                    "Hi, this is Sobha Limited calling. I'm getting in touch about "
                    "SOBHA Townpark - a New York-inspired luxury community near "
                    "Electronic City on Hosur Road in Bengaluru. "
                    "Is now a good time for a quick call?"
                ),
                "stage": "greeting",
                "stt_ms": None,
                "llm_ms": None,
                "tts_ms": 1100,
            },
            {
                "turn_index": 2,
                "customer": "Yes, I can speak now.",
                "reply": (
                    "Thanks for taking the call. This is regarding SOBHA Townpark. "
                    "We have one, two, three, and four BHK homes. "
                    "Which configuration are you looking for?"
                ),
                "stage": "qualify",
                "stt_ms": 900,
                "llm_ms": None,
                "tts_ms": 900,
            },
            {
                "turn_index": 3,
                "customer": "I haven't decided on it.",
                "reply": (
                    "That's alright, we can leave the configuration open. "
                    "Are you looking at this for your own use, or as an investment?"
                ),
                "stage": "answer_faq",
                "stt_ms": 900,
                "llm_ms": None,
                "tts_ms": 1100,
            },
            {
                "turn_index": 4,
                "customer": "To live in.",
                "reply": (
                    "Living in is the perfect fit for SOBHA Townpark. "
                    "Would you like to know about the location?"
                ),
                "stage": "answer_faq",
                "stt_ms": 800,
                "llm_ms": 811,
                "tts_ms": 1000,
            },
            {
                "turn_index": 5,
                "customer": "No, I you already told about that.",
                "reply": (
                    "Understood. Since you are already aware of that, "
                    "shall we look at the available configurations?"
                ),
                "stage": "answer_faq",
                "stt_ms": 900,
                "llm_ms": 531,
                "tts_ms": 900,
            },
            {
                "turn_index": 6,
                "customer": "No, I'm not interested in that.",
                "reply": "No problem. Thank you for your time. Have a good day.",
                "stage": "closed",
                "stt_ms": 900,
                "llm_ms": None,
                "tts_ms": 800,
            },
        ],
    }


def test_open_answer_is_not_blamed_and_later_repeats_are():
    measured = score_measured(_open_configuration_call())
    fit = {item["turn_index"]: item["fit"] for item in measured["last_answer_fit"]}
    assert fit[3] is True
    assert fit[4] is True
    assert fit[6] is True
    assert measured["repeated_configuration_prompts"] == [5]
    repeated = measured["repeated_questions"]
    assert any(item["turn_index"] == 4 and item["first_turn_index"] == 1 for item in repeated)
    assert any(item["turn_index"] == 5 for item in repeated)
    assert all(item["turn_index"] != 3 for item in repeated)
    change = recommended_change(measured)
    assert change is not None
    assert "did not answer" not in change
    assert "turn 3" not in change


def test_for_living_fits_the_purpose_question():
    measured = score_measured({
        "turns": [
            {
                "turn_index": 4,
                "customer": "I'm fine with both.",
                "reply": "Are you looking at this for your own use, or as an investment?",
                "stage": "answer_faq",
            },
            {
                "turn_index": 5,
                "customer": "It's for living.",
                "reply": "Got it. You're looking at this for your own use.",
                "stage": "answer_faq",
            },
        ],
    })
    fit = {item["turn_index"]: item["fit"] for item in measured["last_answer_fit"]}
    assert fit[5] is True


def test_decide_later_fits_the_size_question():
    measured = score_measured({
        "turns": [
            {
                "turn_index": 3,
                "customer": "3 BHK.",
                "reply": "Which one interests you?",
                "stage": "answer_faq",
            },
            {
                "turn_index": 4,
                "customer": "I will decide this later after seeing.",
                "reply": (
                    "That's alright, we can leave the size open. "
                    "Are you looking at this for your own use, or as an investment?"
                ),
                "stage": "answer_faq",
            },
        ],
    })
    fit = {item["turn_index"]: item["fit"] for item in measured["last_answer_fit"]}
    assert fit[4] is True


def test_fine_with_both_fits_the_size_question():
    measured = score_measured({
        "turns": [
            {
                "turn_index": 3,
                "customer": "Maybe 3 BHK.",
                "reply": "Which of these two ranges interests you more?",
                "stage": "answer_faq",
            },
            {
                "turn_index": 4,
                "customer": "I'm fine with both.",
                "reply": "That's alright. Are you looking at this for your own use, or as an investment?",
                "stage": "answer_faq",
            },
        ],
    })
    fit = {item["turn_index"]: item["fit"] for item in measured["last_answer_fit"]}
    assert fit[4] is True


def test_judge_prompt_allows_an_open_answer():
    from local_call.judge import SYSTEM_PROMPT

    assert "Leaving configuration, size, or budget open is correct" in SYSTEM_PROMPT
    assert "stage answer_faq" in SYSTEM_PROMPT
    assert 'Not interested in that' in SYSTEM_PROMPT
    assert "Leave response time out of your scores." in SYSTEM_PROMPT
    assert "same topic asked again" in SYSTEM_PROMPT
    assert "one site-visit offer" in SYSTEM_PROMPT
    assert "yes to highlights or documents is not a yes to a visit" in SYSTEM_PROMPT
    assert "I don't need any details" in SYSTEM_PROMPT
    assert 'A yes to a visit asks once, "What date and time would suit you for the visit?"' in SYSTEM_PROMPT
    assert "Listing 10:00 AM, 11:30 AM, 4:00 PM, and 6:00 PM is the wrong next step" in SYSTEM_PROMPT
    assert "catalog_cards lists each project named in the call" in SYSTEM_PROMPT
    assert "I will decide later" in SYSTEM_PROMPT


def test_a_stated_menu_is_a_repeat_and_a_no_fits():
    record = {
        "call_id": "menu",
        "caller_model": "sarvam-105b-conversations",
        "turns": [
            {
                "turn_index": 2,
                "customer": "Yes.",
                "reply": "Which configuration are you looking for?",
                "stage": "qualify",
            },
            {
                "turn_index": 4,
                "customer": "As an investment.",
                "reply": "SOBHA Townpark offers 1 to 4 BHK apartments. Would you like to hear about the kind of home?",
                "stage": "answer_faq",
            },
            {
                "turn_index": 7,
                "customer": "You already asked that.",
                "reply": "Would you like to hear about the amenities?",
                "stage": "answer_faq",
            },
            {
                "turn_index": 12,
                "customer": "No, I am not.",
                "reply": "We have one to four bedroom apartments available.",
                "stage": "answer_faq",
            },
        ],
    }
    measured = score_measured(record)
    assert measured["repeated_configuration_prompts"] == [4, 12]
    fit = {item["turn_index"]: item["fit"] for item in measured["last_answer_fit"]}
    assert fit[7] is True
    assert fit[12] is True


def _wav(loud_seconds, quiet_seconds=0.0, rate=16000, amplitude=0.3):
    import io
    import math
    import struct
    import wave

    samples = []
    for index in range(int(rate * loud_seconds)):
        samples.append(int(amplitude * 32767 * math.sin(2 * math.pi * 440 * index / rate)))
    samples.extend([0] * int(rate * quiet_seconds))
    raw = struct.pack("<" + "h" * len(samples), *samples)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(raw)
    return buffer.getvalue()


def test_a_saved_clause_drops_the_quiet_tail():
    import wave
    import io

    from local_call.server import trimmed_clause

    def seconds(audio):
        with wave.open(io.BytesIO(audio), "rb") as handle:
            return handle.getnframes() / handle.getframerate()

    saved = trimmed_clause(_wav(0.4, 0.4))
    assert abs(seconds(saved) - 0.48) < 0.03
    assert trimmed_clause(_wav(0.4, 0.05)) == _wav(0.4, 0.05)


def _hole_between_tones(lead, hole, follow, rate=16000, amplitude=0.3):
    import io
    import math
    import struct
    import wave

    samples = []
    for index in range(int(rate * lead)):
        samples.append(int(amplitude * 32767 * math.sin(2 * math.pi * 440 * index / rate)))
    samples.extend([0] * int(rate * hole))
    for index in range(int(rate * follow)):
        samples.append(int(amplitude * 32767 * math.sin(2 * math.pi * 440 * index / rate)))
    raw = struct.pack("<" + "h" * len(samples), *samples)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(raw)
    return buffer.getvalue()


def _internal_quiet(audio):
    import io
    import math
    import struct
    import wave

    with wave.open(io.BytesIO(audio), "rb") as handle:
        rate = handle.getframerate()
        frames = handle.readframes(handle.getnframes())
    samples = struct.unpack("<" + "h" * (len(frames) // 2), frames)
    window = max(1, int(rate * 0.02))
    flags = []
    start = 0
    while start + window <= len(samples):
        chunk = samples[start:start + window]
        energy = sum(sample * sample for sample in chunk) / window
        flags.append(math.sqrt(energy) / 32768.0 >= 0.01)
        start += window
    longest = 0
    run = 0
    seen_loud = False
    for flag in flags:
        if flag:
            if seen_loud:
                longest = max(longest, run)
            seen_loud = True
            run = 0
        elif seen_loud:
            run += 1
    return longest * 0.02


def test_a_hole_between_words_is_shortened_and_the_tail_stays():
    import io
    import wave

    from local_call.server import tighten_internal_gaps, trimmed_clause

    def seconds(audio):
        with wave.open(io.BytesIO(audio), "rb") as handle:
            return handle.getnframes() / handle.getframerate()

    wide = _hole_between_tones(0.3, 0.45, 0.3)
    tightened = tighten_internal_gaps(wide)
    assert abs(_internal_quiet(tightened) - 0.08) < 0.03
    narrow = _hole_between_tones(0.3, 0.10, 0.3)
    assert abs(seconds(tighten_internal_gaps(narrow)) - seconds(narrow)) < 0.03
    tailed = _wav(0.4, 0.4)
    assert abs(seconds(tighten_internal_gaps(tailed)) - seconds(tailed)) < 0.03
    assert abs(seconds(trimmed_clause(tighten_internal_gaps(tailed))) - 0.48) < 0.03


def test_short_noise_is_not_sent_to_stt(monkeypatch):
    import asyncio

    from local_call.server import clip_has_speech, listen

    short = _wav(0.15, 0.6)
    quiet = _wav(1.0, amplitude=0.012)
    soft = _wav(0.6, amplitude=0.05)
    longer = _wav(0.6, 0.4)
    assert clip_has_speech(short) is False
    assert clip_has_speech(quiet) is False
    assert clip_has_speech(soft) is True
    assert clip_has_speech(longer) is True

    posted = []

    def record_post(*args, **kwargs):
        posted.append(kwargs.get("data") or {})

        class _Response:
            status_code = 200

            def json(self):
                return {"transcript": "2 BHK in Whitefield."}

        return _Response()

    import app_v3
    app_v3.reset_memory()
    app_v3.conversation_memory["stage"] = "qualify"
    monkeypatch.setattr("local_call.server.requests.post", record_post)
    monkeypatch.setattr("local_call.server.app_v3.SARVAM_API_KEY", "test")

    class _Upload:
        def __init__(self, audio):
            self.audio = audio

        async def read(self):
            return self.audio

    assert asyncio.run(listen(_Upload(short))) == {"text": ""}
    assert asyncio.run(listen(_Upload(quiet))) == {"text": ""}
    assert posted == []
    heard = asyncio.run(listen(_Upload(soft)))
    assert heard.get("text") == "2 BHK in Whitefield."
    assert posted and posted[0].get("model") == "saaras:v4"
    assert posted[0].get("mode") == "translate"
    posted.clear()
    app_v3.conversation_memory["last_agent_question"] = "May I have your name, please?"
    asyncio.run(listen(_Upload(soft)))
    assert posted[0].get("mode") == "transcribe"
    assert posted[0].get("language_code") == "en-IN"


def test_a_lone_keyterm_is_not_a_turn(monkeypatch):
    import asyncio

    import app_v3
    from local_call.server import listen, transcript_is_only_keyterms

    app_v3.reset_memory()
    app_v3.conversation_memory["stage"] = "qualify"
    assert transcript_is_only_keyterms("BHK.") is True
    assert transcript_is_only_keyterms("SOBHA Townpark.") is True
    assert transcript_is_only_keyterms("2 BHK") is False
    assert transcript_is_only_keyterms("3 BHK in Whitefield") is False
    assert transcript_is_only_keyterms("Yes, I can speak now.") is False

    spoken = {"text": "BHK."}

    class _Response:
        status_code = 200

        def json(self):
            return {"transcript": spoken["text"]}

    monkeypatch.setattr("local_call.server.requests.post", lambda *args, **kwargs: _Response())
    monkeypatch.setattr("local_call.server.app_v3.SARVAM_API_KEY", "test")
    audio = _wav(0.6, 0.4)

    class _Upload:
        async def read(self):
            return audio

    assert asyncio.run(listen(_Upload())) == {"text": ""}
    spoken["text"] = "2 BHK."
    assert asyncio.run(listen(_Upload())) == {"text": "2 BHK."}


def test_a_missed_goodbye_outranks_a_repeated_question():
    record = {
        "call_id": "ending",
        "caller_model": "sarvam-105b-conversations",
        "turns": [
            {
                "turn_index": 3,
                "customer": "I haven't finalized it.",
                "reply": "Which configuration interests you?",
                "stage": "answer_faq",
            },
            {
                "turn_index": 5,
                "customer": "No, I am good.",
                "reply": "Would you like to schedule a site visit to SOBHA Townpark?",
                "stage": "propose_slot",
            },
            {
                "turn_index": 7,
                "customer": "I will let you know later.",
                "reply": "Would you like me to share the highlights of the project?",
                "stage": "propose_slot",
            },
            {
                "turn_index": 12,
                "customer": "No, I'm not interested.",
                "reply": "Shall I share the details with you?",
                "stage": "visit_day",
            },
        ],
    }
    measured = score_measured(record)
    assert 5 not in measured["missed_closes"]
    assert measured["missed_closes"] == [7, 12]
    change = recommended_change(measured)
    assert change.startswith("Close the call at turn 7.")
    assert "Stop repeating" not in change


def test_a_missed_share_outranks_a_repeated_what_else():
    record = {
        "call_id": "share",
        "caller_model": "sarvam-105b-conversations",
        "turns": [
            {
                "turn_index": 7,
                "customer": "Yeah, BPK.",
                "reply": "SOBHA Townpark offers clubhouses and pools. What else can I help you with?",
                "stage": "answer_faq",
            },
            {
                "turn_index": 8,
                "customer": "When will the project be completed?",
                "reply": "I do not have the confirmed completion date right now. Would you like me to share the other available details with you?",
                "stage": "answer_faq",
            },
            {
                "turn_index": 9,
                "customer": "Yeah, sure you can share me.",
                "reply": "Sure. Would you like to know about the open space allocation?",
                "stage": "answer_faq",
            },
            {
                "turn_index": 10,
                "customer": "No, I'm not interested in that.",
                "reply": "That's alright. What else can I help you with?",
                "stage": "answer_faq",
            },
        ],
    }
    measured = score_measured(record)
    assert measured["missed_shares"] == [9]
    change = recommended_change(measured)
    assert change.startswith("Share the offered details at turn 9.")
    assert "Stop repeating" not in change


def test_a_no_to_amenities_is_not_a_missed_close():
    record = {
        "call_id": "amenities",
        "caller_model": "sarvam-105b-conversations",
        "turns": [
            {
                "turn_index": 6,
                "customer": "Yeah, you can let me know.",
                "reply": "Flexible payment plans and home loan assistance are available. Would you like to hear about the amenities?",
                "stage": "answer_faq",
            },
            {
                "turn_index": 7,
                "customer": "No, I am not interested to know about them.",
                "reply": "That's alright. Would you like to know anything else about the project?",
                "stage": "answer_faq",
            },
            {
                "turn_index": 8,
                "customer": "No.",
                "reply": "Would you like to schedule a site visit to SOBHA Townpark?",
                "stage": "propose_slot",
            },
        ],
    }
    measured = score_measured(record)
    assert measured["missed_closes"] == []
    assert measured["premature_site_visits"] == []
    change = recommended_change(measured)
    assert change is None or not change.startswith("Close the call")


def test_speaking_style_follows_the_clause():
    from local_call.server import BULBUL_SPEAKER, speaking_style

    assert BULBUL_SPEAKER == "ishita_enhi_customer"
    lines = (
        "Hi, this is Sobha Limited calling.",
        "Thanks for taking the call.",
        "2 BHK Luxe is 1240 to 1248 square feet.",
        "Would you like to know the starting price?",
        "Would you like to schedule a site visit?",
        "I will have our sales advisor get in touch with you.",
        "Have a good day.",
        "Are you looking at this for your own use, or as an investment?",
    )
    for line in lines:
        assert speaking_style(line) == (1.0, 0.6)


def test_spoken_size_says_square_feet():
    import app_v3
    from local_call.server import for_speech

    spoken = for_speech("2 BHK Luxe is 1240 to 1248 sq. ft.")
    assert spoken == "2 BHK Luxe is 1240 to 1248 square feet"
    assert for_speech("Which configuration are you looking for?") == (
        "Which configuration are you looking for?"
    )
    assert "sq. ft." in app_v3.UNIT_SIZES["2 BHK"]
    assert for_speech("Would you like to schedule a site visit to SOBHA Townpark?") == (
        "Would you like to schedule a site visit to Sobha Townpark?"
    )
    assert "SOBHA" in app_v3.visit_schedule_question()


def test_east_and_both_count_as_answers():
    measured = score_measured({
        "turns": [
            {
                "turn_index": 1,
                "customer": None,
                "reply": "Which part of Bengaluru are you considering — North, East, or South?",
                "stage": "qualify",
            },
            {
                "turn_index": 2,
                "customer": "East Bengaluru.",
                "reply": "May I know which configuration you are interested in?",
                "stage": "qualify",
            },
            {
                "turn_index": 3,
                "customer": "Three BHK.",
                "reply": "Which one shall I tell you about, or shall I cover both?",
                "stage": "qualify",
            },
            {
                "turn_index": 4,
                "customer": "You can let me know about both.",
                "reply": "What would you like to know about them?",
                "stage": "answer_faq",
            },
        ]
    })
    fit = {item["turn_index"]: item["fit"] for item in measured["last_answer_fit"]}
    assert fit[2] is True
    assert fit[3] is True
    assert fit[4] is True
    assert recommended_change(measured) is None


def test_naming_panathur_answers_the_place_question():
    measured = score_measured({
        "turns": [
            {
                "turn_index": 1,
                "customer": None,
                "reply": (
                    "Okay, that's good. Are you looking closer to Whitefield, "
                    "Panathur, Sarjapur, Koramangala, or Bhoganahalli?"
                ),
                "stage": "qualify",
            },
            {
                "turn_index": 2,
                "customer": "I'm fine with Panathur.",
                "reply": "Which one shall I tell you about, or shall I cover both?",
                "stage": "qualify",
            },
        ]
    })
    fit = {item["turn_index"]: item["fit"] for item in measured["last_answer_fit"]}
    assert fit[2] is True


def test_a_project_name_and_tell_me_about_that_count_as_answers():
    measured = score_measured({
        "turns": [
            {
                "turn_index": 1,
                "customer": None,
                "reply": "Which part of Bengaluru are you considering — North, East, or South?",
                "stage": "qualify",
            },
            {
                "turn_index": 2,
                "customer": "I'm looking up in Townpark, Bangalore.",
                "reply": "Are you looking at this for your own use, or as an investment?",
                "stage": "answer_faq",
            },
            {
                "turn_index": 3,
                "customer": "It's to live in.",
                "reply": "Chartered Birdsong starts from INR 1.2 Crore. Shall I tell you about that?",
                "stage": "qualify",
            },
            {
                "turn_index": 4,
                "customer": "You can tell me about that.",
                "reply": "What would you like to know about it?",
                "stage": "answer_faq",
            },
        ]
    })
    fit = {item["turn_index"]: item["fit"] for item in measured["last_answer_fit"]}
    assert fit[2] is True
    assert fit[3] is True
    assert fit[4] is True
    assert recommended_change(measured) is None


def test_a_price_question_answers_the_open_question_and_the_miss_names_the_agent():
    measured = score_measured({
        "turns": [
            {
                "turn_index": 8,
                "customer": "I am not sure about it.",
                "reply": "That's alright. Would you like to know anything else about the project?",
                "stage": "answer_faq",
            },
            {
                "turn_index": 9,
                "customer": "So what is the price of 4 BHK?",
                "reply": "SOBHA Magnus starts from INR 3.4 Crore.",
                "stage": "answer_faq",
            },
        ]
    })
    fit = {item["turn_index"]: item["fit"] for item in measured["last_answer_fit"]}
    assert fit[9] is True
    missed = score_measured({
        "turns": [
            {
                "turn_index": 1,
                "customer": None,
                "reply": "Is now a good time for a quick call?",
                "stage": "greeting",
            },
            {
                "turn_index": 2,
                "customer": "The weather is nice.",
                "reply": "Our projects are in Bengaluru.",
                "stage": "greeting",
            },
        ]
    })
    change = recommended_change(missed)
    assert change is not None
    assert "customer did not answer" not in change.lower()
    assert "agent" in change.lower()


def test_a_deferred_close_and_a_repeat_request_are_not_misses():
    measured = score_measured({
        "turns": [
            {
                "turn_index": 3,
                "customer": None,
                "reply": "May I know which configuration you are interested in?",
                "stage": "qualify",
            },
            {
                "turn_index": 4,
                "customer": "I haven't finalized that. I will let you know later.",
                "reply": "Are you looking at this for your own use, or as an investment?",
                "stage": "qualify",
            },
            {
                "turn_index": 9,
                "customer": "Now I'm good.",
                "reply": "Would you like to schedule a site visit to SOBHA Magnus?",
                "stage": "propose_slot",
            },
            {
                "turn_index": 10,
                "customer": "I will plan and let you know later.",
                "reply": "I will have our sales advisor get in touch with you. Have a good day.",
                "stage": "closed",
            },
        ]
    })
    fit = {item["turn_index"]: item["fit"] for item in measured["last_answer_fit"]}
    assert fit[4] is True
    assert fit[10] is True
    assert recommended_change(measured) is None
    repeated = score_measured({
        "turns": [
            {
                "turn_index": 1,
                "customer": None,
                "reply": "Are you looking at this for your own use, or as an investment?",
                "stage": "qualify",
            },
            {
                "turn_index": 2,
                "customer": "IHT 11.",
                "reply": (
                    "Sorry, I didn't catch that. "
                    "Are you looking at this for your own use, or as an investment?"
                ),
                "stage": "qualify",
            },
        ]
    })
    fit = {item["turn_index"]: item["fit"] for item in repeated["last_answer_fit"]}
    assert fit[2] is True
    assert recommended_change(repeated) is None


def test_decide_it_later_and_a_budget_count_as_answers():
    measured = score_measured({
        "turns": [
            {
                "turn_index": 3,
                "customer": None,
                "reply": "May I know which configuration you are interested in?",
                "stage": "qualify",
            },
            {
                "turn_index": 4,
                "customer": "I will decide it later based on the price.",
                "reply": "Are you looking at this for your own use, or as an investment?",
                "stage": "qualify",
            },
            {
                "turn_index": 6,
                "customer": None,
                "reply": (
                    "We have SOBHA Infinia, near Koramangala, "
                    "whose price starts from INR 4.3 Crore. "
                    "Would you be interested to know about the project?"
                ),
                "stage": "qualify",
            },
            {
                "turn_index": 7,
                "customer": "For me, my budget is below 2 crore.",
                "reply": "SOBHA One World starts from INR 1.8 Crore.",
                "stage": "qualify",
            },
        ]
    })
    fit = {item["turn_index"]: item["fit"] for item in measured["last_answer_fit"]}
    assert fit[4] is True
    assert fit[7] is True
    assert recommended_change(measured) is None


def test_one_spoken_clause_is_translated_at_a_time(monkeypatch):
    import asyncio

    import app_v3
    from local_call.server import Turn, speak_reply

    app_v3.reset_memory()
    app_v3.note_detected_language("hi-IN")
    calls = []

    class _Translated:
        status_code = 200

        def json(self):
            return {"translated_text": "अनुवाद", "audios": ["YQ=="]}

    def post(url, *args, **kwargs):
        body = kwargs.get("json") or {}
        calls.append(body)
        return _Translated()

    monkeypatch.setattr("local_call.server.requests.post", post)
    monkeypatch.setattr("local_call.server.app_v3.SARVAM_API_KEY", "test")
    first = "Chartered Birdsong is a Luxury Villa Plots project at Rajanukunte."
    second = "Would you like to know anything else about the project?"
    asyncio.run(speak_reply(Turn(text=first)))
    assert [item.get("input") for item in calls if "input" in item] == [first]
    asyncio.run(speak_reply(Turn(text=second)))
    assert [item.get("input") for item in calls if "input" in item] == [first, second]
    assert calls[0]["target_language_code"] == "hi-IN"


def test_a_detection_locks_and_only_a_named_language_moves_it():
    import app_v3

    app_v3.reset_memory()
    app_v3.note_detected_language("te-IN")
    assert app_v3.customer_language() == "te-IN"
    assert app_v3.stt_language_code() == "unknown"
    app_v3.note_detected_language("ml-IN")
    assert app_v3.customer_language() == "te-IN"

    app_v3.reset_memory()
    app_v3.note_detected_language("ml-IN")
    assert app_v3.customer_language() == "ml-IN"
    assert app_v3.stt_language_code() == "unknown"

    app_v3.reset_memory()
    app_v3.note_detected_language("hi-IN")
    app_v3.note_detected_language("kn-IN")
    assert app_v3.customer_language() == "hi-IN"
    assert app_v3.stt_language_code() == "unknown"
    app_v3.note_requested_language("Please speak in Kannada.")
    assert app_v3.customer_language() == "kn-IN"
    assert app_v3.stt_language_code() == "kn-IN"


def test_a_tamil_clause_is_translated_at_speak_time(monkeypatch):
    import asyncio

    import app_v3
    from local_call.server import Turn, speak_reply

    app_v3.reset_memory()
    app_v3.note_requested_language("Please speak in Tamil.")
    calls = []

    class _Translated:
        status_code = 200

        def json(self):
            return {"translated_text": "மொழிபெயர்ப்பு", "audios": ["YQ=="]}

    def post(url, *args, **kwargs):
        calls.append(kwargs.get("json") or {})
        return _Translated()

    monkeypatch.setattr("local_call.server.requests.post", post)
    monkeypatch.setattr("local_call.server.app_v3.SARVAM_API_KEY", "test")
    clause = "SOBHA Infinia is near Koramangala."
    asyncio.run(speak_reply(Turn(text=clause)))
    translated = [item for item in calls if "input" in item]
    assert [item["input"] for item in translated] == [clause]
    assert translated[0]["target_language_code"] == "ta-IN"


def test_translation_waits_two_seconds(monkeypatch):
    import asyncio

    import app_v3
    from local_call.server import Turn, speak_reply

    app_v3.reset_memory()
    app_v3.note_detected_language("hi-IN")
    seen = []

    class _Translated:
        status_code = 200

        def json(self):
            return {"translated_text": "हिंदी", "audios": ["YQ=="]}

    def post(url, *args, **kwargs):
        seen.append({"url": url, "timeout": kwargs.get("timeout")})
        return _Translated()

    monkeypatch.setattr("local_call.server.requests.post", post)
    monkeypatch.setattr("local_call.server.app_v3.SARVAM_API_KEY", "test")
    asyncio.run(speak_reply(Turn(text="Which part of Bengaluru?")))
    translate = [item for item in seen if "translate" in item["url"]]
    assert translate[0]["timeout"] == 2


def test_an_echo_of_the_spoken_line_is_not_a_turn(monkeypatch, capsys):
    import asyncio

    import app_v3
    from local_call.server import listen, mostly_echo

    line = "That is completely fine. Take your time. I can share the available plot details whenever you are ready."
    tail = "I can share the available plot details whenever you are ready."
    assert mostly_echo("Okay, that's fine.", line) is False
    assert mostly_echo("I would like to know the price.", line) is False
    assert mostly_echo(tail, line) is True

    app_v3.reset_memory()
    app_v3.remember_spoken(line)

    class _Response:
        status_code = 200

        def json(self):
            return {"transcript": tail, "language_code": "hi-IN"}

    monkeypatch.setattr("local_call.server.requests.post", lambda *args, **kwargs: _Response())
    monkeypatch.setattr("local_call.server.app_v3.SARVAM_API_KEY", "test")
    monkeypatch.setattr("local_call.server.clip_has_speech", lambda audio, min_seconds=0.45: True)

    class _Upload:
        async def read(self):
            return b"x" * 1000

    assert asyncio.run(listen(_Upload())) == {"text": ""}
    assert "DROPPED ECHO:" in capsys.readouterr().out
    assert app_v3.customer_language() == "en-IN"


def test_a_single_part_answer_is_not_an_echo_of_the_area_question():
    from local_call.server import mostly_echo

    question = (
        "Thanks for taking the call. Which part of Bengaluru are you considering "
        "— North, East, or South?"
    )
    assert mostly_echo("I'm considering North Bengaluru.", question) is False
    assert mostly_echo(
        "Which part of Bengaluru are you considering, North, East, or South?",
        question,
    ) is True
    page = Path(__file__).resolve().parents[1].joinpath("local_call", "index.html").read_text(encoding="utf-8")
    echo = page[page.index("function isEcho"):page.index("function levelOf")]
    assert "namedParts(transcript).length === 1" in echo
    assert echo.index("length === 1") < echo.index("consecutiveCopy")


def test_a_live_in_answer_is_not_an_echo_of_the_purpose_question():
    from local_call.server import mostly_echo

    question = "Are you looking at this for your own use, or as an investment?"
    assert mostly_echo("To live in.", question) is False
    assert mostly_echo("It's to live in.", question) is False
    assert mostly_echo("As an investment.", question) is False
    assert mostly_echo(question, question) is True
    page = Path(__file__).resolve().parents[1].joinpath("local_call", "index.html").read_text(encoding="utf-8")
    echo = page[page.index("function isEcho"):page.index("function levelOf")]
    assert "purposeChoice(transcript, line)" in echo
    assert echo.index("purposeChoice") < echo.index("consecutiveCopy")


def test_a_single_place_answer_is_not_an_echo_of_the_locality_question():
    from local_call.server import mostly_echo

    question = (
        "Got it. You're looking at this as an investment. Okay, that's good. "
        "Are you looking closer to Whitefield, Panathur, Sarjapur, Koramangala, or Bhoganahalli?"
    )
    assert mostly_echo("I'm looking closer to Panathur.", question) is False
    assert mostly_echo(
        "Are you looking closer to Whitefield, Panathur, Sarjapur, Koramangala, or Bhoganahalli?",
        question,
    ) is True
    offer = (
        "We have SOBHA One World, near Whitefield, whose price starts from INR 1.8 Crore. "
        "Would you be interested to know about the project?"
    )
    assert mostly_echo("near Whitefield.", offer) is True
    page = Path(__file__).resolve().parents[1].joinpath("local_call", "index.html").read_text(encoding="utf-8")
    echo = page[page.index("function isEcho"):page.index("function levelOf")]
    assert "namedPlaces(transcript)" in echo
    assert "offered.length > 1" in echo


def test_a_bedroom_answer_and_cover_both_are_not_echoes():
    from local_call.server import mostly_echo

    configuration = "May I know which configuration you are interested in?"
    assert mostly_echo("I am interested in 3 BHK.", configuration) is False
    assert mostly_echo("3 BHK.", configuration) is False
    assert mostly_echo(configuration, configuration) is True

    offer = (
        "SOBHA Neopolis and SOBHA Ayana, both at Panathur start from INR 2.3 Crore. "
        "Which one shall I tell you about, or shall I cover both?"
    )
    assert mostly_echo("You can cover both.", offer) is False
    assert mostly_echo("cover both.", offer) is False
    assert mostly_echo(offer, offer) is True
    page = Path(__file__).resolve().parents[1].joinpath("local_call", "index.html").read_text(encoding="utf-8")
    echo = page[page.index("function isEcho"):page.index("function levelOf")]
    assert "bedroomChoice" in echo
    assert "bothChoice" in echo
    assert echo.index("bedroomChoice") < echo.index("consecutiveCopy")
    assert echo.index("bothChoice") < echo.index("consecutiveCopy")


def test_a_lone_bhk_is_kept_only_for_the_configuration_question():
    import app_v3
    from local_call.server import transcript_is_only_keyterms

    app_v3.reset_memory()
    assert transcript_is_only_keyterms("BHK.") is True
    app_v3.conversation_memory["last_agent_question"] = (
        "May I know which configuration you are interested in?"
    )
    assert transcript_is_only_keyterms("BHK.") is False
    assert transcript_is_only_keyterms("SOBHA.") is True
    app_v3.conversation_memory["last_agent_question"] = (
        "Which one shall I tell you about, or shall I cover both?"
    )
    assert transcript_is_only_keyterms("BHK.") is True


def test_the_both_question_boosts_the_two_projects_not_bhoganahalli():
    import app_v3
    from local_call.server import stt_keyterms

    app_v3.reset_memory()
    app_v3.conversation_memory.update({
        "customer_part": "East",
        "pending_project_ids": ["sobha-neopolis", "sobha-ayana"],
        "last_agent_question": "Which one shall I tell you about, or shall I cover both?",
    })
    terms = stt_keyterms()
    assert app_v3.catalog.BY_ID["sobha-neopolis"]["spoken"] in terms
    assert app_v3.catalog.BY_ID["sobha-ayana"]["spoken"] in terms
    assert "both" in terms
    for place in ("Bhoganahalli", "Whitefield", "Panathur", "Sarjapur", "Koramangala"):
        assert place not in terms


def test_an_open_project_question_boosts_ayana_not_sobha(monkeypatch):
    import asyncio

    import app_v3
    from local_call.server import listen, stt_keyterms, transcript_is_only_keyterms

    app_v3.reset_memory()
    app_v3.conversation_memory.update({
        "stage": "answer_faq",
        "customer_part": "East",
        "pending_project_ids": ["sobha-neopolis", "sobha-ayana"],
        "active_project_ids": ["sobha-neopolis", "sobha-ayana"],
        "last_agent_question": "Would you like to know anything else about the projects?",
    })
    terms = stt_keyterms()
    assert "Neopolis" in terms
    assert "Ayana" in terms
    for blocked in ("SOBHA", "BHK", "Bhoganahalli", "Panathur"):
        assert blocked not in terms
    assert transcript_is_only_keyterms("SOBHA.") is True
    assert transcript_is_only_keyterms("SOBHA, BHK.") is True
    assert transcript_is_only_keyterms("the amenities of SOBHA Ayana") is False

    spoken = {"text": "SOBHA, BHK."}

    class _Response:
        status_code = 200

        def json(self):
            return {"transcript": spoken["text"], "language_code": "en-IN"}

    monkeypatch.setattr("local_call.server.requests.post", lambda *args, **kwargs: _Response())
    monkeypatch.setattr("local_call.server.app_v3.SARVAM_API_KEY", "test")
    monkeypatch.setattr("local_call.server.clip_has_speech", lambda audio, min_seconds=0.45: True)

    class _Upload:
        async def read(self):
            return b"x" * 1000

    assert asyncio.run(listen(_Upload())) == {"text": ""}
    spoken["text"] = "Can you tell me about SOBHA Ayana?"
    assert asyncio.run(listen(_Upload())) == {"text": "Can you tell me about SOBHA Ayana?"}


def test_the_greeting_does_not_turn_noise_into_a_bhk_answer():
    import app_v3
    from local_call.server import mostly_echo, stt_keyterms, unanswered_greeting

    greeting = (
        "Hi, this is Sobha Limited calling. I'm getting in touch about our residential "
        "projects in Bengaluru. Is now a good time for a quick call?"
    )
    heard = (
        "Hi, this is Sobha Limited calling. I am getting in touch about our residential "
        "projects in Bengaluru. Is now a good time for a quick call?"
    )
    assert mostly_echo(heard, greeting) is True
    assert mostly_echo("Yes.", greeting) is False
    assert mostly_echo("Yeah, I can speak now.", greeting) is False

    app_v3.reset_memory()
    app_v3.conversation_memory["last_agent_question"] = "Is now a good time for a quick call?"
    assert stt_keyterms() == "[]"
    app_v3.conversation_memory["last_agent_question"] = "May I have your name, please?"
    assert stt_keyterms() == "[]"
    app_v3.conversation_memory["last_agent_question"] = (
        "What date and time would suit you for the visit?"
    )
    when = stt_keyterms()
    assert "Saturday" in when
    assert "tomorrow" in when
    assert "SOBHA" not in when
    app_v3.conversation_memory["last_agent_question"] = "Is now a good time for a quick call?"
    noise = "BHK is leading in at close with the building places over 5 to 10 years."
    assert unanswered_greeting(noise) is True
    assert unanswered_greeting("Yes.") is False
    assert unanswered_greeting("Yeah, I can speak now.") is False
    assert unanswered_greeting("Who is this?") is False
    app_v3.conversation_memory["stage"] = "qualify"
    assert unanswered_greeting(noise) is False


def test_a_short_english_detection_stays_in_the_chosen_language():
    import app_v3

    app_v3.reset_memory()
    app_v3.note_detected_language("hi-IN")
    app_v3.note_detected_language("en-IN")
    assert app_v3.customer_language() == "hi-IN"
    assert app_v3.stt_language_code() == "unknown"
    app_v3.note_requested_language("Please speak in English.")
    assert app_v3.customer_language() == "en-IN"
    assert app_v3.stt_language_code() == "en-IN"
    app_v3.note_detected_language("hi-IN", "I have more questions, can I ask?")
    assert app_v3.customer_language() == "en-IN"


def test_an_explicit_english_choice_is_spoken_without_translation(monkeypatch):
    import asyncio

    import app_v3
    from local_call.server import Turn, clear_translations, speak_reply

    clear_translations()
    app_v3.reset_memory()
    app_v3.note_detected_language("hi-IN")
    app_v3.note_requested_language("Please speak in English.")
    calls = []

    class _Audio:
        status_code = 200

        def json(self):
            return {"audios": ["YQ=="], "translated_text": "हिंदी"}

    def post(url, *args, **kwargs):
        calls.append({"url": url, **(kwargs.get("json") or {})})
        return _Audio()

    monkeypatch.setattr("local_call.server.requests.post", post)
    monkeypatch.setattr("local_call.server.app_v3.SARVAM_API_KEY", "test")
    clause = "Would you like to know anything else about the project?"
    response = asyncio.run(speak_reply(Turn(text=clause)))
    assert response.status_code == 200
    assert [item["url"] for item in calls if "translate" in item["url"]] == []
    spoken = [item for item in calls if "language_code" in item]
    assert spoken[0]["language_code"] == "en-IN"
    assert spoken[0]["text"].startswith("Would you like to know anything else")


def test_a_full_english_sentence_returns_from_a_detected_language(monkeypatch):
    import asyncio

    import app_v3
    from local_call.server import Turn, clear_translations, speak_reply

    clear_translations()
    app_v3.reset_memory()
    app_v3.note_detected_language("te-IN", "3 BHK.")
    app_v3.note_detected_language("kn-IN", "Khoramangala.")
    assert app_v3.customer_language() == "en-IN"
    app_v3.note_detected_language("hi-IN", "I would like to continue this call in Hindi please")
    assert app_v3.customer_language() == "hi-IN"
    app_v3.note_detected_language("en-IN", "I have more questions, can I ask?")
    assert app_v3.customer_language() == "en-IN"
    app_v3.reset_memory()
    app_v3.note_detected_language("kn-IN", "Bhoganahalli.")
    assert app_v3.customer_language() == "en-IN"
    assert app_v3.conversation_memory["language_explicit"] is False
    assert app_v3.stt_language_code() == "unknown"
    calls = []

    class _Audio:
        status_code = 200

        def json(self):
            return {"audios": ["YQ=="], "translated_text": "हिंदी"}

    def post(url, *args, **kwargs):
        calls.append(url)
        return _Audio()

    monkeypatch.setattr("local_call.server.requests.post", post)
    monkeypatch.setattr("local_call.server.app_v3.SARVAM_API_KEY", "test")
    response = asyncio.run(speak_reply(Turn(text="Are you looking closer to Sarjapur?")))
    assert response.status_code == 200
    assert not any("translate" in url for url in calls)


def test_an_english_request_repeats_the_open_question(monkeypatch):
    import asyncio
    import re

    import app_v3

    class _Request:
        def __init__(self, speech):
            self._form = {"SpeechResult": speech, "UnstableSpeechResult": ""}

        async def form(self):
            return self._form

    def post(url, *args, **kwargs):
        if "chat/completions" in str(url):
            raise AssertionError("the model was called")
        raise AssertionError(url)

    monkeypatch.setattr(app_v3.requests, "post", post)
    app_v3.reset_memory()
    project = next(item for item in app_v3.catalog.PROJECTS if "birdsong" in item["spoken"].lower())
    question = "Would you like to know anything else about the project?"
    app_v3.conversation_memory.update(
        {
            "stage": "answer_faq",
            "catalog_flow": True,
            "catalog_done": True,
            "active_project_ids": [project["id"]],
            "customer_part": "north",
            "customer_purpose": "live",
            "last_agent_question": question,
            "open_question": question,
        }
    )

    async def say(speech):
        response = await app_v3.handle_speech(_Request(speech), SpeechResult=speech)
        xml = response.body.decode() if isinstance(response.body, bytes) else response.body
        parts = re.findall(r"<Say[^>]*>(.*?)</Say>", xml, flags=re.S)
        return " ".join(part.strip() for part in parts if part.strip())

    detail = asyncio.run(say("What is the possession timeline?"))
    assert "not confirmed" in detail.lower()
    assert app_v3.conversation_memory["last_agent_question"] is None
    assert app_v3.conversation_memory["open_question"] == question
    spoken = asyncio.run(say("Can you switch to English?"))
    assert question in spoken
    assert "is now a good time" not in spoken.lower()
    assert app_v3.customer_language() == "en-IN"


def test_listening_translates_to_english_and_remembers_hindi(monkeypatch):
    import asyncio

    import app_v3
    from local_call.server import listen

    app_v3.reset_memory()
    sent = {}

    class _Response:
        status_code = 200

        def json(self):
            return {"transcript": "Yes, North Bengaluru.", "language_code": "hi-IN"}

    def post(url, *args, **kwargs):
        sent.update(kwargs.get("data") or {})
        return _Response()

    monkeypatch.setattr("local_call.server.requests.post", post)
    monkeypatch.setattr("local_call.server.app_v3.SARVAM_API_KEY", "test")
    monkeypatch.setattr("local_call.server.clip_has_speech", lambda audio, min_seconds=0.4: True)

    class _Upload:
        async def read(self):
            return b"x" * 1000

    heard = asyncio.run(listen(_Upload()))
    assert heard == {"text": "Yes, North Bengaluru."}
    assert sent["mode"] == "translate"
    assert sent["language_code"] == "unknown"
    assert app_v3.customer_language() == "hi-IN"
    assert app_v3.stt_language_code() == "unknown"


def test_a_hindi_bulbul_miss_uses_neerja_without_a_second_bulbul(monkeypatch):
    import asyncio

    import app_v3
    from local_call.server import Turn, clear_translations, speak_reply

    clear_translations()
    app_v3.reset_memory()
    app_v3.note_detected_language("hi-IN")
    posted = []

    class _Reply:
        status_code = 200

        def json(self):
            if self.kind == "translate":
                return {"translated_text": "हिंदी"}
            return {"audios": []}

        def __init__(self, kind):
            self.kind = kind

    def post(url, *args, **kwargs):
        kind = "translate" if "translate" in url else "bulbul"
        posted.append({"kind": kind, **(kwargs.get("json") or {})})
        return _Reply(kind)

    monkeypatch.setattr("local_call.server.requests.post", post)
    monkeypatch.setattr("local_call.server.app_v3.SARVAM_API_KEY", "test")

    async def english_voice(text):
        posted.append({"kind": "neerja", "text": text})
        return b"audio"

    monkeypatch.setattr("local_call.server.neerja_audio", english_voice)
    response = asyncio.run(speak_reply(Turn(text="Which part of Bengaluru?")))
    assert response.status_code == 200
    assert [item["kind"] for item in posted] == ["translate", "bulbul", "neerja"]
    assert posted[1]["language_code"] == "hi-IN"
    assert posted[1]["output_audio_codec"] == "wav"
    assert "Bengaluru" in posted[2]["text"]
    assert "हिंदी" not in posted[2]["text"]


def test_a_bulbul_connection_error_uses_neerja_once(monkeypatch):
    import asyncio

    import requests

    import app_v3
    from local_call.server import Turn, speak_reply

    app_v3.reset_memory()
    app_v3.note_detected_language("kn-IN")
    posted = []

    def post(url, *args, **kwargs):
        if "translate" in url:
            posted.append({"kind": "translate"})
            raise requests.Timeout("slow")
        posted.append({"kind": "bulbul", **(kwargs.get("json") or {})})
        raise requests.ConnectionError("dns")

    monkeypatch.setattr("local_call.server.requests.post", post)
    monkeypatch.setattr("local_call.server.app_v3.SARVAM_API_KEY", "test")

    async def english_voice(text):
        posted.append({"kind": "neerja", "text": text})
        return b"audio"

    monkeypatch.setattr("local_call.server.neerja_audio", english_voice)
    response = asyncio.run(speak_reply(Turn(text="Which part of Bengaluru?")))
    assert response.status_code == 200
    assert [item["kind"] for item in posted] == ["translate", "bulbul", "neerja"]
    assert posted[1]["language_code"] == "en-IN"
    assert "Bengaluru" in posted[2]["text"]
    assert app_v3.customer_language() == "kn-IN"


def test_a_cached_clause_is_not_translated_again(monkeypatch):
    import asyncio

    import app_v3
    from local_call.server import Turn, clear_translations, speak_reply, translate_text

    clear_translations()
    app_v3.reset_memory()
    app_v3.note_detected_language("hi-IN")
    posts = []

    class _Reply:
        status_code = 200

        def __init__(self, kind):
            self.kind = kind

        def json(self):
            if self.kind == "translate":
                return {"translated_text": "नमस्ते"}
            return {"audios": ["UklGRg=="]}

    def post(url, *args, **kwargs):
        kind = "translate" if "translate" in url else "bulbul"
        posts.append(kind)
        return _Reply(kind)

    monkeypatch.setattr("local_call.server.requests.post", post)
    monkeypatch.setattr("local_call.server.app_v3.SARVAM_API_KEY", "test")
    assert translate_text("Got it.", "hi-IN") == "नमस्ते"
    assert translate_text("Got it.", "hi-IN") == "नमस्ते"
    assert posts == ["translate"]
    response = asyncio.run(speak_reply(Turn(text="Got it.")))
    assert response.status_code == 200
    assert posts == ["translate", "bulbul"]
    assert response.headers["x-audio-format"] == "wav"


def test_an_english_greeting_does_not_translate(monkeypatch):
    import app_v3
    from local_call.server import prepare_upcoming

    app_v3.reset_memory()
    seen = []
    monkeypatch.setattr(
        "local_call.server._enqueue",
        lambda clause, language: seen.append((language, clause)),
    )
    prepare_upcoming("Hi, this is Sobha Limited calling.")
    assert seen == []


def test_a_locked_language_prepares_only_that_languages_next_line(monkeypatch):
    import app_v3
    from local_call.server import prepare_upcoming

    app_v3.reset_memory()
    app_v3.note_detected_language("kn-IN")
    app_v3.conversation_memory.update({
        "customer_part": "East",
        "customer_bedrooms": 2,
        "part_asked": True,
        "config_prompted": True,
    })
    project = app_v3.catalog.BY_ID["sobha-one-world"]
    seen = []
    monkeypatch.setattr(
        "local_call.server._enqueue",
        lambda clause, language: seen.append((language, clause)),
    )
    prepare_upcoming("Are you looking at this for your own use, or as an investment?")
    assert seen
    assert {language for language, _clause in seen} == {"kn-IN"}
    joined = " ".join(clause for _language, clause in seen).lower()
    assert "one world" in joined
    assert "1.8 crore" in joined
    app_v3.conversation_memory["pending_project_ids"] = [project["id"]]
    seen.clear()
    prepare_upcoming(
        "We have SOBHA One World, near Whitefield, with 2 BHK residences, "
        "whose price starts from INR 1.8 Crore. "
        "Would you be interested to know about the project?"
    )
    overview = " ".join(clause for _language, clause in seen).lower()
    assert {language for language, _clause in seen} == {"kn-IN"}
    assert "one world" in overview
    assert project["theme"].split()[0].lower() in overview


def test_bulbul_speaks_a_wav_the_page_can_decode(monkeypatch):
    import asyncio

    import app_v3
    from local_call.server import Turn, speak_reply

    app_v3.reset_memory()
    posted = []

    class _Audio:
        status_code = 200

        def json(self):
            return {"audios": ["UklGRg=="]}

    def post(url, *args, **kwargs):
        posted.append(kwargs.get("json") or {})
        return _Audio()

    monkeypatch.setattr("local_call.server.requests.post", post)
    monkeypatch.setattr("local_call.server.app_v3.SARVAM_API_KEY", "test")
    response = asyncio.run(speak_reply(Turn(text="Hi, this is Sobha Limited calling.")))
    assert response.status_code == 200
    assert response.headers["x-audio-format"] == "wav"
    assert response.media_type == "audio/wav"
    assert posted[0]["output_audio_codec"] == "wav"
    assert posted[0]["speaker"] == "ishita_enhi_customer"
    assert posted[0]["model"] == "bulbul:v4-flash"
    assert posted[0]["pace"] == 1.0
    assert "temperature" not in posted[0]


def test_a_kept_greeting_is_not_voiced_again(monkeypatch):
    import asyncio

    import app_v3
    from local_call.server import GREETING, Turn, _greeting_ready, speak_reply, speech_clauses

    clauses = speech_clauses(GREETING)
    assert clauses == [
        "Hi, this is Sobha Limited calling.",
        "I'm getting in touch about our residential projects in Bengaluru.",
        "Is now a good time for a quick call?",
    ]
    posted = []
    monkeypatch.setattr(
        "local_call.server.requests.post",
        lambda *args, **kwargs: posted.append(args) or None,
    )
    monkeypatch.setattr("local_call.server.app_v3.SARVAM_API_KEY", "test")
    app_v3.reset_memory()
    saved = dict(_greeting_ready)
    _greeting_ready.clear()
    _greeting_ready[clauses[0]] = b"RIFF-greeting"
    try:
        response = asyncio.run(speak_reply(Turn(text=clauses[0])))
        assert response.status_code == 200
        assert response.body == b"RIFF-greeting"
        assert response.media_type == "audio/wav"
        assert posted == []
    finally:
        _greeting_ready.clear()
        _greeting_ready.update(saved)


def test_the_whole_wav_is_sent_not_only_the_header(monkeypatch):
    import asyncio

    import app_v3
    from local_call.server import Turn, speak_reply

    app_v3.reset_memory()
    header = b"RIFF" + b"\x00" * 40
    samples = b"\x01\x00" * 800

    class _Stream:
        status_code = 200
        calls = 0

        def iter_content(self, chunk_size=4096):
            self.calls += 1
            if self.calls > 1:
                raise AssertionError("the stream was read twice")
            yield header
            yield samples

        def close(self):
            self.closed = True

    monkeypatch.setattr("local_call.server.requests.post", lambda *args, **kwargs: _Stream())
    monkeypatch.setattr("local_call.server.app_v3.SARVAM_API_KEY", "test")
    response = asyncio.run(speak_reply(Turn(text="Hi, this is Sobha Limited calling.")))

    async def collect():
        parts = []
        async for chunk in response.body_iterator:
            parts.append(chunk)
        return b"".join(parts)

    body = asyncio.run(collect())
    assert body == header + samples
    assert len(body) > 44


def test_a_lone_yeah_after_a_silent_greeting_is_not_a_turn(monkeypatch):
    import asyncio

    import app_v3
    from local_call.server import listen, lone_yes

    assert lone_yes("Yeah.") is True
    assert lone_yes("Yes, I can talk now.") is False
    app_v3.reset_memory()
    assert app_v3.conversation_memory["stage"] == "greeting"

    class _Response:
        status_code = 200

        def json(self):
            return {"transcript": "Yeah.", "language_code": "en-IN"}

    monkeypatch.setattr("local_call.server.requests.post", lambda *args, **kwargs: _Response())
    monkeypatch.setattr("local_call.server.app_v3.SARVAM_API_KEY", "test")
    monkeypatch.setattr("local_call.server.clip_has_speech", lambda audio, min_seconds=0.45: True)

    class _Upload:
        async def read(self):
            return b"x" * 1000

    assert asyncio.run(listen(_Upload(), "0")) == {"text": ""}
    assert app_v3.conversation_memory["stage"] == "greeting"
    assert asyncio.run(listen(_Upload(), "1")) == {"text": "Yeah."}


def test_a_failed_greeting_is_decoded_as_wav_and_does_not_listen():
    page = Path(__file__).resolve().parents[1].joinpath("local_call", "index.html").read_text(encoding="utf-8")
    assert "linear16" not in page
    assert page.index("playableWav(bytes)") < page.index("decodeAudioData")
    assert "0xFFFFFFFF" in page
    assert 'marked !== "wav"' in page
    start = page.index("function voiceDidNotStart")
    helper = page[start:page.index("function isEcho")]
    assert "if (!callHeard)" in helper
    assert helper.index("voiceDidNotStart") < helper.index('setStatus("I missed that line.")')
    assert "listen();" in helper
    agent = page[page.index("async function agentTurn"):page.index("async function endCall")]
    assert "missedClause()" in agent
    started = page.index("source.start()")
    heard = page.index("greetingAudible = true")
    kept = page.index("callHeard = true")
    barge = page.index("armBargeIn(session)")
    assert started < heard < kept < barge


def test_the_microphone_stays_open_for_the_whole_call():
    page = Path(__file__).resolve().parents[1].joinpath("local_call", "index.html").read_text(encoding="utf-8")
    assert "echoCancellation: true" in page
    assert "noiseSuppression: true" in page
    assert "autoGainControl: true" in page
    assert "echoCancellation: false" not in page
    assert "getUserMedia(MIC)" in page
    assert "if (!active || capture) return;" in page
    ended = page[page.index("source.onended"):page.index("audio.paused = false")]
    assert "releaseMic()" not in ended
    hangup = page[page.index("async function endCall"):page.index("hangupBtn.addEventListener")]
    assert "releaseMic()" in hangup
    start = page[page.index("startBtn.addEventListener"):page.index("doneBtn.addEventListener")]
    assert start.index('openCapture("interrupt")') < start.index('agentTurn("/local/start")')
    assert 'latencyHint: "balanced"' in page
    assert "audioWorklet" in page
    assert 'registerProcessor("mic-reader"' in page
    assert "createScriptProcessor(4096, 1, 1)" in page


def test_speech_during_the_greeting_is_sent_without_stopping_it():
    page = Path(__file__).resolve().parents[1].joinpath("local_call", "index.html").read_text(encoding="utf-8")
    started = page.index("source.start()")
    heard = page.index("greetingAudible = true")
    kept = page.index("callHeard = true")
    barge = page.index("if (bargeInReady) armBargeIn(session);")
    alongside = page.index("else armGreetingListen();")
    assert started < heard < kept < barge < alongside
    opener = page[page.index("async function armGreetingListen"):page.index("async function listen")]
    assert 'openCapture("greeting")' in opener
    assert "pause(" not in opener
    processor = page[page.index("processor.onaudioprocess"):page.index("source.connect(processor)")]
    greeting = processor[processor.index('capture.phase === "greeting"'):processor.index("const opened = noteRoom")]
    assert "speechNeeded" in greeting
    assert "speechHeld" in greeting
    assert "pause(" not in greeting
    agent = page[page.index("async function agentTurn"):page.index("async function endCall")]
    phase = agent.index('capture.phase === "greeting"')
    sent = agent.index("sendAudio(blob)")
    fresh = agent.rindex("listen();")
    assert phase < sent < fresh
    assert "Math.round(0.45 / frameSeconds)" in page


def test_a_hold_stays_quiet_before_the_open_question():
    page = Path(__file__).resolve().parents[1].joinpath("local_call", "index.html").read_text(encoding="utf-8")
    agent = page[page.index("async function agentTurn"):page.index("async function endCall")]
    quiet = agent.index("await holdQuiet(data.wait_seconds)")
    spoke = agent.index("if (!active || spoke) return;")
    asked = agent.index('fetch("/local/resume"')
    assert quiet < spoke < asked
    assert "holdQuietDone" in page
    assert "Math.round(0.45 / frameSeconds)" in page


def test_an_east_place_question_does_not_boost_the_place_names():
    import app_v3
    from local_call.server import stt_keyterms

    app_v3.reset_memory()
    app_v3.conversation_memory.update({
        "customer_part": "East",
        "last_agent_question": (
            "Are you looking closer to Whitefield, Panathur, Sarjapur, "
            "Koramangala, or Bhoganahalli?"
        ),
    })
    terms = stt_keyterms()
    for place in ("Panathur", "Sarjapur", "Whitefield", "Koramangala", "Bhoganahalli", "SOBHA", "BHK"):
        assert place not in terms
    assert "Townpark" not in terms
    assert "Electronic City" not in terms

    app_v3.conversation_memory.update({
        "customer_part": "South",
        "active_project_ids": ["sobha-townpark", "sobha-magnus"],
        "last_agent_question": "Are you looking closer to Electronic City, Bannerghatta, or Banashankari?",
    })
    south = stt_keyterms()
    assert "Townpark" not in south
    assert "Bannerghatta" not in south
    app_v3.conversation_memory["last_agent_question"] = "Would you like to know anything else about the project?"
    follow = stt_keyterms()
    assert "Townpark" not in follow
    assert "Magnus" in follow


def test_a_yes_to_altair_is_not_heard_as_bhoganahalli(monkeypatch):
    import asyncio

    import app_v3
    from local_call.server import listen, stt_keyterms, transcript_is_only_keyterms

    app_v3.reset_memory()
    app_v3.conversation_memory.update({
        "stage": "qualify",
        "customer_part": "East",
        "customer_place": "Sarjapur",
        "pending_project_ids": ["sobha-altair"],
        "last_agent_question": "Would you be interested to know about the project?",
    })
    terms = stt_keyterms()
    assert "Altair" in terms
    assert "yes" in terms
    assert "sure" in terms
    for blocked in ("Bhoganahalli", "Whitefield", "Panathur", "SOBHA", "BHK"):
        assert blocked not in terms
    assert transcript_is_only_keyterms("Bhoganahalli.") is True
    assert transcript_is_only_keyterms("Ya sure.") is False

    place = (
        "Are you looking closer to Whitefield, Panathur, Sarjapur, "
        "Koramangala, or Bhoganahalli?"
    )
    app_v3.conversation_memory["last_agent_question"] = place
    listed = stt_keyterms()
    assert "Bhoganahalli" not in listed
    assert "Koramangala" not in listed
    assert transcript_is_only_keyterms("Bhoganahalli.") is False

    app_v3.conversation_memory["last_agent_question"] = (
        "Are you looking at this for your own use, or as an investment?"
    )
    purpose = stt_keyterms()
    assert "investment" in purpose
    assert "SOBHA" not in purpose
    assert "Bhoganahalli" not in purpose

    app_v3.conversation_memory["last_agent_question"] = (
        "Would you be interested to know about the project?"
    )
    spoken = {"text": "Bhoganahalli."}

    class _Response:
        status_code = 200

        def json(self):
            return {"transcript": spoken["text"], "language_code": "en-IN"}

    monkeypatch.setattr("local_call.server.requests.post", lambda *args, **kwargs: _Response())
    monkeypatch.setattr("local_call.server.app_v3.SARVAM_API_KEY", "test")
    monkeypatch.setattr("local_call.server.clip_has_speech", lambda audio, min_seconds=0.45: True)

    class _Upload:
        async def read(self):
            return b"x" * 1000

    assert asyncio.run(listen(_Upload())) == {"text": ""}
    spoken["text"] = "Ya sure."
    assert asyncio.run(listen(_Upload())) == {"text": "Ya sure."}


def test_the_part_question_boosts_west_bengaluru_not_whitefield():
    import app_v3
    from local_call.server import stt_keyterms

    app_v3.reset_memory()
    app_v3.conversation_memory["last_agent_question"] = (
        "Which part of Bengaluru are you considering — North, East, or South?"
    )
    terms = stt_keyterms()
    for name in ("Bengaluru", "Bangalore", "North", "East", "South", "West"):
        assert name in terms
    assert "Whitefield" not in terms
    assert "Electronic City" not in terms
    assert "Hosur Road" not in terms

    app_v3.conversation_memory.update({
        "customer_part": "East",
        "last_agent_question": "May I know which configuration you are interested in?",
    })
    east_terms = stt_keyterms()
    assert "Whitefield" not in east_terms
    assert "Panathur" not in east_terms
    assert "Bhoganahalli" not in east_terms
    assert "Electronic City" not in east_terms

    app_v3.conversation_memory.update({
        "customer_part": "South",
        "last_agent_question": "May I know which configuration you are interested in?",
    })
    south_terms = stt_keyterms()
    assert "Electronic City" not in south_terms
    assert "Hosur Road" not in south_terms
    assert "Whitefield" not in south_terms
