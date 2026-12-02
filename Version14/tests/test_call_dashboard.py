"""The call dashboard reads saved notes and leaves recording empty."""

import json
from pathlib import Path

from local_call.dashboard import list_calls, load_call


def _write(folder: Path, call_id: str, **extra) -> None:
    record = {
        "call_id": call_id,
        "started_at": "2026-11-18T12:24:11+00:00",
        "turns": [
            {
                "customer": None,
                "reply": "Hi, this is Sobha Limited calling.",
                "source": "written greeting",
            },
            {
                "customer": "I am Nishant.",
                "reply": "Okay Nishant. Which part of Bengaluru are you considering?",
                "source": "written, projects.py AREA_QUESTION",
            },
            {
                "customer": "What is the price?",
                "reply": "I will ask our sales advisor to share that.",
                "source": "language model, chat",
            },
        ],
        "usage": {"inr_ex_gst": 0.44},
        "recording": None,
    }
    record.update(extra)
    (folder / f"{call_id}.json").write_text(json.dumps(record), encoding="utf-8")


def test_the_list_uses_the_sales_sheet_and_leaves_recording_empty(tmp_path):
    from openpyxl import Workbook

    _write(tmp_path, "20261118T122411Z")
    book = Workbook()
    sheet = book.active
    sheet.title = "Calls"
    sheet.append(["Call id", "Customer name", "Phone", "Project", "Site visit", "Part of Bengaluru", "Location", "Language", "Purpose", "Configuration", "Call date", "Call time"])
    sheet.append(["20261118T122411Z", "Nishant", "", "SOBHA Townpark", "Not discussed", "South", "Electronic City", "English", "Own use", "3 BHK", "18 Nov 2026", "5:54 PM"])
    sheet_path = tmp_path / "calls.xlsx"
    book.save(sheet_path)

    listed = list_calls(tmp_path, sheet_path)

    assert listed[0]["name"] == "Nishant"
    assert listed[0]["project"] == "SOBHA Townpark"
    assert listed[0]["visit"] == "Not discussed"
    assert listed[0]["cost"] == 0.44
    assert listed[0]["recording"] is None
    assert listed[0]["phone"] == ""


def test_a_call_that_stops_at_the_name_stays_in_the_dialled_list(tmp_path):
    _write(
        tmp_path,
        "20261125T123351Z",
        details={
            "Customer name": "Written",
            "Project": "Not discussed",
            "Part of Bengaluru": "Not discussed",
            "Site visit": "Not discussed",
        },
    )
    _write(
        tmp_path,
        "20261125T093555Z",
        details={
            "Customer name": "Prasanna",
            "Project": "Not discussed",
            "Part of Bengaluru": "South",
            "Configuration": "3 BHK",
        },
    )

    listed = list_calls(tmp_path, tmp_path / "missing.xlsx")

    assert [(call["name"], call["progressed"]) for call in listed] == [
        ("Written", False),
        ("Prasanna", True),
    ]


def test_opening_a_call_keeps_the_spoken_order_and_who_wrote_the_reply(tmp_path):
    _write(
        tmp_path,
        "20261118T130000Z",
        details={
            "Customer name": "Nishant",
            "Project": "SOBHA Townpark",
            "Site visit": "Will visit",
            "Call date": "18 Nov 2026",
            "Call time": "6:30 PM",
        },
    )

    opened = load_call(tmp_path, "20261118T130000Z", tmp_path / "missing.xlsx")

    assert [line["speaker"] for line in opened["turns"]] == ["Agent", "Customer", "Agent", "Customer", "Agent"]
    assert opened["turns"][0]["origin"] == "Written sentence"
    assert opened["turns"][-1]["origin"] == "Written by Sarvam 105B"
    assert opened["name"] == "Nishant"
    assert opened["recording"] is None


def test_a_response_average_uses_only_the_answered_turn(tmp_path):
    _write(
        tmp_path,
        "20261118T140000Z",
        turns=[
            {
                "customer": None,
                "reply": "Hi, this is Sobha Limited calling.",
                "source": "written greeting",
                "stt_ms": None,
                "decision_ms": 5,
                "tts_ms": 800,
            },
            {
                "customer": "I am Nishant.",
                "reply": "Okay Nishant.",
                "source": "written script, qualify",
                "stt_ms": 400,
                "decision_ms": 200,
                "tts_ms": 300,
            },
            {
                "customer": "What is the price?",
                "reply": "Our advisor can share that.",
                "source": "language model, chat",
                "stt_ms": 600,
                "decision_ms": 100,
                "tts_ms": None,
            },
        ],
    )

    opened = load_call(tmp_path, "20261118T140000Z", tmp_path / "missing.xlsx")

    assert opened["latency"]["response_ms"] == 500
    assert opened["latency"]["hearing_ms"] == 500
    assert opened["latency"]["decision_ms"] == 150
    assert opened["latency"]["first_voice_ms"] == 300
    agent = [line for line in opened["turns"] if line["speaker"] == "Agent"]
    assert agent[1]["decision_ms"] == 200
    assert agent[1]["first_voice_ms"] == 300
    assert agent[2]["first_voice_ms"] is None
    assert load_call(tmp_path, "../secret") is None
    assert load_call(tmp_path, "missing") is None


def test_a_saved_price_keeps_the_three_parts(tmp_path):
    from local_call.usage_note import (
        BULBUL_INR_PER_CHARACTER,
        STT_INR_PER_SECOND,
        priced,
    )

    voice = priced(867, BULBUL_INR_PER_CHARACTER)["inr_ex_gst"]
    speech = priced(24.833, STT_INR_PER_SECOND)["inr_ex_gst"]
    _write(
        tmp_path,
        "20261123T122935Z",
        usage={
            "inr_with_gst": 1.2624,
            "bulbul": {"characters": 867, "inr_with_gst": 1.0231},
            "speech_to_text": {"seconds": 24.833, "inr_with_gst": 0.2393},
            "translation": {"characters": 0, "inr_with_gst": 0.0},
            "language_model": {"inr_with_gst": 0.0},
        },
        details={"Project": "SOBHA Valley View", "Location": "Not discussed"},
    )

    opened = load_call(tmp_path, "20261123T122935Z", tmp_path / "missing.xlsx")

    assert opened["cost"] == round(voice + speech, 2)
    assert opened["price"]["voice"] == {"characters": 867, "inr": round(voice, 2)}
    assert opened["price"]["speech_to_text"]["seconds"] == 24.833
    assert opened["price"]["speech_to_text"]["inr"] == round(speech, 2)
    assert opened["price"]["translation"] == {"characters": 0, "inr": 0.0}
    assert "model" not in opened["price"]
    assert opened["project"] == "SOBHA Valley View"


def test_metrics_count_every_saved_call_and_the_three_visit_results(tmp_path):
    import wave

    from local_call.dashboard import dashboard_payload

    _write(
        tmp_path,
        "20261130T010000Z",
        details={
            "Customer name": "Written",
            "Site visit": "Not discussed",
            "Part of Bengaluru": "Not discussed",
        },
        turns=[{"customer": "I am Written.", "reply": "Okay Written.", "stt_seconds": 1.5}],
    )
    with wave.open(str(tmp_path / "20261130T020000Z.wav"), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(16000)
        audio.writeframes(b"\0\0" * 96000)
    _write(
        tmp_path,
        "20261130T020000Z",
        recording="20261130T020000Z.wav",
        details={
            "Customer name": "Asha",
            "Part of Bengaluru": "South",
            "Site visit": "Clear yes",
            "Visit day": "Saturday",
            "Visit time": "4:00 PM",
        },
        turns=[{"customer": "Yes, book it.", "reply": "Which day?", "stt_seconds": 4.0}],
    )
    _write(
        tmp_path,
        "20261130T030000Z",
        details={"Customer name": "Ravi", "Part of Bengaluru": "East", "Site visit": "Clear no"},
        turns=[{"customer": "No.", "reply": "Alright.", "stt_seconds": 2.0}],
    )
    _write(
        tmp_path,
        "20261130T040000Z",
        details={
            "Customer name": "Meera",
            "Part of Bengaluru": "North",
            "Site visit": "Will check and confirm later",
        },
        turns=[{"customer": "Later.", "reply": "Sure.", "stt_seconds": 3.0}],
    )
    _write(
        tmp_path,
        "20261130T050000Z",
        details={"Customer name": "Silent", "Part of Bengaluru": "South", "Site visit": "Not discussed"},
        turns=[{"customer": None, "reply": ""}],
    )

    payload = dashboard_payload(tmp_path, tmp_path / "missing.xlsx")
    metrics = payload["metrics"]

    assert [call["name"] for call in payload["calls"]] == ["Silent", "Meera", "Ravi", "Asha", "Written"]
    assert next(call["progressed"] for call in payload["calls"] if call["name"] == "Written") is False
    assert metrics["calls"] == 5
    assert metrics["listed"] == 4
    assert metrics["connected"] == 4
    assert metrics["spoke"] == 4
    assert metrics["agreed"] == 1
    assert metrics["declined"] == 1
    assert metrics["needs_time"] == 1
    assert metrics["rates"]["connected"] == 80
    assert metrics["rates"]["spoke"] == 100
    assert metrics["rates"]["agreed"] == 25
    assert metrics["rates"]["declined"] == 25
    assert metrics["rates"]["needs_time"] == 25
    assert metrics["spoken_seconds"] == 10.5
    assert metrics["agent_seconds"] == 2.0
    assert metrics["average_seconds"] == round((1.5 + 6.0 + 2.0 + 3.0) / 4, 1)
    assert metrics["cost"] == 1.76
    asha = next(call for call in payload["calls"] if call["name"] == "Asha")
    assert asha["duration_seconds"] == 6.0
    assert asha["visit_day"] == "Saturday"
    assert asha["visit_time"] == "4:00 PM"
    ravi = next(call for call in payload["calls"] if call["name"] == "Ravi")
    assert ravi["visit_day"] == "Not discussed"
    assert ravi["visit_time"] == "Not discussed"
    page = Path(__file__).resolve().parents[1].joinpath("local_call", "calls.html").read_text(encoding="utf-8")
    assert '["Visit Date", call.visit_day]' in page
    assert '["Visit Slot", call.visit_time]' in page
    assert 'let metricFilter = "spoke";' in page
    assert 'metricFilter === key ? "spoke" : key' in page
    assert "stay off the list" not in page
    assert asha["connected"] is True
    assert asha["spoke"] is True


def test_a_total_without_parts_has_no_breakdown(tmp_path):
    _write(tmp_path, "20261118T150000Z")

    opened = load_call(tmp_path, "20261118T150000Z", tmp_path / "missing.xlsx")

    assert opened["cost"] == 0.44
    assert opened["price"] is None
