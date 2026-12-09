"""Local microphone call for Version11.

Reuses app_v3.voice() and app_v3.handle_speech(). Twilio, Gather, and
Polly are not used. Bind is localhost only. Spoken replies use Sarvam
Bulbul, and fall back to Neerja if Bulbul does not return audio.
The page speaks the first clause before the later clauses are synthesized.
"""

import base64
import hashlib
import hmac
import io
import json
import os
import re
import struct
import sys
import threading
import time
import wave
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path

import edge_tts
from dotenv import load_dotenv
import requests
from fastapi import FastAPI, File, Form, Request, UploadFile, WebSocket
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response, StreamingResponse
from pydantic import BaseModel

VOICE = "en-IN-NeerjaNeural"
BULBUL_URL = "https://api.sarvam.ai/text-to-speech"
BULBUL_STREAM_URL = "https://api.sarvam.ai/text-to-speech/stream"
BULBUL_MODEL = "bulbul:v4-flash"
BULBUL_SPEAKER = "ishita_enhi_customer"
TRANSLATE_URL = "https://api.sarvam.ai/translate"

ROOT = Path(__file__).resolve().parents[1]
RUNS = Path(__file__).resolve().parent / "runs"
EXAMPLES = Path(__file__).resolve().parent / "examples"
load_dotenv(ROOT / ".env")
load_dotenv(ROOT.parent / ".env", override=False)
sys.path.insert(0, str(ROOT))

import app_v3  # noqa: E402
from local_call.call_record import CallLog  # noqa: E402
from local_call.evaluate import evaluate_saved_call  # noqa: E402
from local_call.usage_note import (  # noqa: E402
    BULBUL_INR_PER_CHARACTER,
    STT_INR_PER_SECOND,
    TRANSLATE_INR_PER_CHARACTER,
    current_model,
    priced,
    usage_from_body,
    wav_seconds,
)

local_app = FastAPI()
STAKEHOLDER_COOKIE = "stakeholder"


def stakeholder_passphrase() -> str:
    """The review passphrase. Empty means this PC stays open."""
    return (os.getenv("STAKEHOLDER_PASSPHRASE") or "").strip()


def _stakeholder_token(phrase: str) -> str:
    return hmac.new(phrase.encode(), b"version14-review", hashlib.sha256).hexdigest()


def stakeholder_allowed(request: Request) -> bool:
    phrase = stakeholder_passphrase()
    if not phrase:
        return True
    given = request.cookies.get(STAKEHOLDER_COOKIE) or ""
    return hmac.compare_digest(given, _stakeholder_token(phrase))


def _gate_page(next_path: str, rejected: bool = False) -> HTMLResponse:
    safe = next_path if next_path in {"/", "/calls", "/follow-up"} else "/"
    message = "That password is not the one for this review." if rejected else ""
    error = f'<p class="error">{message}</p>' if message else ""
    body = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Sobha AI Calling Agent</title>
  <style>
    body {{ margin: 0; min-height: 100vh; display: grid; place-items: center;
      font-family: "Segoe UI", sans-serif; color: #1c1915;
      background:
        radial-gradient(820px 380px at 50% -8%, #e4eee6 0%, rgba(244, 241, 234, 0) 68%),
        #f3efe6; }}
    form {{ width: min(440px, calc(100% - 2rem)); background: #fff; border: 1px solid #e8e1d4;
      border-radius: 24px; padding: 2.2rem 1.8rem 1.7rem;
      box-shadow: 0 24px 60px rgba(28, 25, 21, 0.08); }}
    .rule {{ display: block; width: 2.4rem; height: 2px; margin: 0 0 1.1rem; background: #b8956a; }}
    h1 {{ margin: 0 0 0.65rem; font-family: Georgia, "Times New Roman", serif; font-weight: 500;
      font-size: 2rem; letter-spacing: -0.03em; line-height: 1.15; }}
    p {{ margin: 0 0 1.25rem; color: #5c564e; line-height: 1.5; }}
    input {{ box-sizing: border-box; width: 100%; padding: 0.85rem 0.95rem; border: 1px solid #e4dccb;
      border-radius: 14px; font: inherit; background: #fbfaf7; }}
    input:focus {{ outline: 2px solid #1b4332; border-color: transparent; }}
    .show {{ display: flex; align-items: center; gap: 0.45rem; margin: 0.7rem 0 0;
      color: #5c564e; font-size: 0.92rem; }}
    .show input {{ width: auto; padding: 0; border: 0; background: transparent; }}
    button {{ width: 100%; margin-top: 0.95rem; background: #1b4332; color: #fff; border: 0;
      border-radius: 999px; padding: 0.8rem 1.25rem; font: inherit; font-weight: 600; cursor: pointer;
      box-shadow: 0 10px 22px rgba(27, 67, 50, 0.22); }}
    button:hover {{ background: #16382a; }}
    .error {{ margin: 0.9rem 0 0; color: #8c3a32; }}
  </style>
</head>
<body>
  <form method="post" action="/local/enter">
    <span class="rule"></span>
    <h1>Sobha AI Calling Agent</h1>
    <p>Enter the review password to talk to the agent.</p>
    <input type="hidden" name="next" value="{safe}">
    <input id="passphrase" type="password" name="passphrase" autocomplete="current-password" required>
    <label class="show"><input id="show-password" type="checkbox"> Show password</label>
    <button type="submit">Continue</button>
    {error}
  </form>
  <script>
    document.getElementById("show-password").addEventListener("change", function () {{
      document.getElementById("passphrase").type = this.checked ? "text" : "password";
    }});
  </script>
</body>
</html>"""
    return HTMLResponse(body, status_code=401 if rejected else 200)


@local_app.middleware("http")
async def stakeholder_gate(request: Request, call_next):
    if request.url.path == "/local/enter" or stakeholder_allowed(request):
        return await call_next(request)
    if request.url.path in {"/", "/calls", "/follow-up"}:
        return _gate_page(request.url.path)
    return Response(status_code=401)
PAGE = Path(__file__).with_name("index.html")
call_log = CallLog()


class _Request:
    def __init__(self, speech):
        self._form = {"SpeechResult": speech, "UnstableSpeechResult": ""}

    async def form(self):
        return self._form


class Turn(BaseModel):
    text: str = ""
    opening: bool = True
    position: int | None = None


class StartCall(BaseModel):
    """An optional number for a memory example. A browser id is the review caller."""
    number: str = ""
    browser: str = ""
    fresh: bool = False


def spoken_reply(xml):
    import re

    parts = re.findall(r"<Say[^>]*>(.*?)</Say>", xml, flags=re.S)
    text = " ".join(part.strip() for part in parts if part.strip())
    return (
        text.replace("&apos;", "'")
        .replace("&quot;", '"')
        .replace("&amp;", "&")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
    )


def payload_from(response):
    xml = response.body.decode() if isinstance(response.body, bytes) else response.body
    payload = {
        "reply": spoken_reply(xml),
        "ended": "<Hangup" in xml,
        "stage": app_v3.conversation_memory.get("stage", ""),
    }
    follow = (app_v3.conversation_memory.get("question_after_hold") or "").strip()
    if follow and "i will wait" in payload["reply"].lower():
        payload["wait_seconds"] = 45
        payload["follow_up"] = follow
    return payload


def project_facts(record=None):
    """Townpark facts, plus the card for every project named in this call."""
    turns = (record or {}).get("turns") or []
    blob = " ".join(
        f"{turn.get('customer') or ''} {turn.get('reply') or ''}" for turn in turns
    )
    return {
        "project": app_v3.PROJECT_KB,
        "sizes": app_v3.UNIT_SIZES,
        "sizes_apply_to": "SOBHA Townpark only",
        "catalog_cards": app_v3.catalog.cards_named_in(blob),
    }


@local_app.post("/local/enter")
async def enter_review(request: Request, passphrase: str = Form(""), next: str = Form("/")):
    """One passphrase opens the call page and the dashboard in this browser."""
    phrase = stakeholder_passphrase()
    given = (passphrase or "").strip()
    if not phrase or not hmac.compare_digest(given, phrase):
        return _gate_page(next, rejected=True)
    target = next if next in {"/", "/calls", "/follow-up"} else "/"
    response = RedirectResponse(target, status_code=303)
    response.set_cookie(
        STAKEHOLDER_COOKIE,
        _stakeholder_token(phrase),
        httponly=True,
        samesite="lax",
        max_age=12 * 60 * 60,
        secure=request.headers.get("x-forwarded-proto") == "https" or request.url.scheme == "https",
    )
    return response


@local_app.get("/")
def page():
    return FileResponse(PAGE, headers={"Cache-Control": "no-store"})


@local_app.get("/follow-up")
def follow_up_page():
    """The same review page. This address continues the browser's saved call."""
    return FileResponse(PAGE, headers={"Cache-Control": "no-store"})


@local_app.get("/local/browser")
def browser_card(browser: str = ""):
    """The continue button for this browser. No card means there is nothing to continue."""
    from local_call.customer_memory import continue_brief, load_browser

    card = load_browser(browser)
    if card is None:
        return {"ready": False}
    preferences = card.get("preferences") or {}

    def spoken_names(field):
        names = []
        for item in preferences.get(field) or []:
            project = app_v3.catalog.BY_ID.get(item)
            if project and project.get("spoken") and project["spoken"] not in names:
                names.append(project["spoken"])
        return names

    brief = continue_brief(card, spoken_names("active_project_ids"), spoken_names("pending_project_ids"))
    brief["ready"] = True
    return brief


@local_app.get("/memory")
def memory_page():
    """Local examples only. The review page at / does not link here."""
    return FileResponse(PAGE.with_name("memory.html"), headers={"Cache-Control": "no-store"})


@local_app.get("/calls")
def calls_page():
    return FileResponse(PAGE.with_name("calls.html"), headers={"Cache-Control": "no-store"})


@local_app.get("/local/calls")
def saved_calls():
    from local_call.dashboard import dashboard_payload

    return dashboard_payload(RUNS)


@local_app.get("/local/calls/{call_id}/recording")
def saved_recording(call_id: str):
    """The browser-call file for one saved call. The id cannot leave the runs folder."""
    safe = (call_id or "").strip()
    folder = RUNS.resolve()
    if not safe or Path(safe).name != safe or safe in {".", ".."}:
        return Response(status_code=404)
    path = (folder / f"{safe}.wav").resolve()
    note = folder / f"{safe}.json"
    if path.parent != folder or not path.is_file() or not note.is_file():
        return Response(status_code=404)
    try:
        record = json.loads(note.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return Response(status_code=404)
    if not isinstance(record, dict) or record.get("recording") != f"{safe}.wav":
        return Response(status_code=404)
    return FileResponse(path, media_type="audio/wav")


@local_app.get("/local/calls/{call_id}")
def saved_call(call_id: str):
    from local_call.dashboard import load_call

    found = load_call(RUNS, call_id)
    if found is None:
        return Response(status_code=404)
    return found


def _restore_example(number: str) -> None:
    """Put a memory example back before it is loaded. A saved demo does not replace it."""
    from local_call.customer_memory import CUSTOMERS, phone_key

    key = phone_key(number)
    source = EXAMPLES / f"{key}.json" if key else None
    if source is None or not source.is_file():
        return
    CUSTOMERS.mkdir(parents=True, exist_ok=True)
    (CUSTOMERS / f"{key}.json").write_text(source.read_text(encoding="utf-8"), encoding="utf-8")


@local_app.post("/local/start")
async def start_call(start: StartCall = StartCall()):
    """Start a call. No number is the review greeting. A number loads that card."""
    if call_log.turns and not call_log.saved:
        _save_and_score()
    call_log.begin()
    started = time.perf_counter()
    number = (start.number or "").strip()
    browser = (start.browser or "").strip()
    if browser and not number:
        payload = payload_from(await app_v3.voice_browser(browser, fresh=start.fresh))
    else:
        _restore_example(number)
        payload = payload_from(await app_v3.voice(number))
    decision_ms = int((time.perf_counter() - started) * 1000)
    call_log.add_reply(
        payload["reply"],
        payload["stage"],
        None,
        card=_take_card(),
        decision_ms=decision_ms,
    )
    prepare_upcoming(payload["reply"])
    payload["trace"] = trace_snapshot()
    return payload


@local_app.post("/local/resume")
def resume_after_hold():
    """Speak the saved question after a quiet hold. This does not call the model."""
    started = time.perf_counter()
    question = (app_v3.conversation_memory.get("question_after_hold") or "").strip()
    app_v3.conversation_memory["question_after_hold"] = ""
    if question:
        app_v3.remember_spoken(question)
    stage = app_v3.conversation_memory.get("stage", "")
    decision_ms = int((time.perf_counter() - started) * 1000)
    call_log.add_reply(question, stage, None, decision_ms=decision_ms)
    prepare_upcoming(question)
    return {"reply": question, "ended": False, "stage": stage, "trace": trace_snapshot()}


@local_app.post("/local/turn")
async def take_turn(turn: Turn):
    speech = (turn.text or "").strip()

    async def run():
        return await app_v3.handle_speech(_Request(speech), SpeechResult=speech)

    app_v3.conversation_memory.pop("reply_card", None)
    response, llm_ms, calls, decision_ms = await _timed_chat(run)
    payload = payload_from(response)
    call_log.add_model_calls(calls)
    call_log.add_reply(
        payload["reply"],
        payload["stage"],
        llm_ms,
        customer=speech,
        card=_take_card(),
        decision_ms=decision_ms,
    )
    prepare_upcoming(payload["reply"])
    payload["trace"] = trace_snapshot()
    return payload


def _take_card():
    return app_v3.conversation_memory.pop("reply_card", None)


def _chat_usage(response) -> dict:
    try:
        body = response.json()
    except Exception:
        body = None
    usage = usage_from_body(body)
    usage["function"] = current_model() or "chat"
    return usage


async def _timed_chat(action):
    """Time the whole decision, and time a chat request on its own."""
    captured = {"ms": None, "calls": []}
    original = app_v3.requests.post
    started = time.perf_counter()

    def wrapped(url, *args, **kwargs):
        target = url if isinstance(url, str) else ""
        if "chat/completions" not in target:
            return original(url, *args, **kwargs)
        chat_started = time.perf_counter()
        try:
            response = original(url, *args, **kwargs)
            captured["calls"].append(_chat_usage(response))
            return response
        finally:
            captured["ms"] = int((time.perf_counter() - chat_started) * 1000)

    app_v3.requests.post = wrapped
    try:
        result = await action()
        decision_ms = int((time.perf_counter() - started) * 1000)
        return result, captured["ms"], captured["calls"], decision_ms
    finally:
        app_v3.requests.post = original


def _average_ms(values: list[int]) -> int | None:
    if not values:
        return None
    return int(round(sum(values) / len(values)))


def _turn_tokens(turn: dict) -> dict:
    calls = turn.get("model_calls") or []
    if not calls:
        return {"prompt_tokens": None, "completion_tokens": None, "cached_tokens": None}

    def total(key):
        values = [call.get(key) for call in calls]
        if any(value is None for value in values):
            return None
        return sum(values)

    cached_values = [call.get("cached_tokens") for call in calls]
    cached = None if all(value is None for value in cached_values) else total("cached_tokens")
    return {
        "prompt_tokens": total("prompt_tokens"),
        "completion_tokens": total("completion_tokens"),
        "cached_tokens": cached,
    }


def _voice_amounts(turn: dict) -> dict:
    """Price this turn's speech, voice, and translation. A missing clip stays blank."""
    seconds = turn.get("stt_seconds")
    characters = turn.get("bulbul_characters") or 0
    translated = turn.get("translation_characters") or 0
    return {
        "speech_to_text": {"seconds": seconds, **priced(seconds, STT_INR_PER_SECOND)},
        "bulbul": {"characters": characters, **priced(characters, BULBUL_INR_PER_CHARACTER)},
        "translation": {
            "characters": translated,
            **priced(translated, TRANSLATE_INR_PER_CHARACTER),
        },
        "neerja": {"characters": turn.get("neerja_characters") or 0},
    }


def _trace_turn(turn: dict) -> dict:
    return {
        "turn_index": turn.get("turn_index"),
        "customer": turn.get("customer"),
        "reply": turn.get("reply"),
        "stage": turn.get("stage"),
        "source": turn.get("source"),
        "stt_ms": turn.get("stt_ms"),
        "decision_ms": turn.get("decision_ms"),
        "llm_ms": turn.get("llm_ms"),
        "tts_ms": turn.get("tts_ms"),
        **_turn_tokens(turn),
        **_voice_amounts(turn),
    }


def _pace(turns: list[dict]) -> dict:
    script = []
    model = []
    for turn in turns:
        decision = turn.get("decision_ms")
        if decision is None:
            continue
        if turn.get("model_calls"):
            model.append(decision)
        else:
            script.append(decision)
    return {"script_ms": _average_ms(script), "model_ms": _average_ms(model)}


def trace_snapshot() -> dict:
    """The latest turn and the running cost. The spoken reply is unchanged."""
    turns = list(call_log.turns)
    latest = turns[-1] if turns else None
    previous = turns[-2] if len(turns) > 1 else None
    usage = call_log.usage()
    return {
        "turn": _trace_turn(latest) if latest else None,
        "previous": _trace_turn(previous) if previous else None,
        "usage": {
            "rates_checked": usage["rates_checked"],
            "language_model": usage["language_model"],
            "speech_to_text": usage["speech_to_text"],
            "bulbul": usage["bulbul"],
            "translation": usage["translation"],
            "inr_ex_gst": usage["inr_ex_gst"],
            "inr_with_gst": usage["inr_with_gst"],
            "priced_complete": usage["priced_complete"],
        },
        "averages": _pace(turns),
    }


def _save_and_score():
    from local_call.customer_memory import save_browser, save_card
    from local_call.sales_sheet import record_finished_call

    call_log.callback_when = app_v3.conversation_memory.get("callback_when")
    save_card(
        app_v3.conversation_memory.get("dialed_number") or "",
        app_v3.conversation_memory,
        call_log.turns,
        call_log.call_id,
    )
    save_browser(
        app_v3.conversation_memory.get("browser_id") or "",
        app_v3.conversation_memory,
        call_log.turns,
        call_log.call_id,
        call_log.started_at,
    )
    path = call_log.save(RUNS)
    record = call_log.as_dict()
    record_finished_call(record["call_id"], record["started_at"])
    result = evaluate_saved_call(record, RUNS, project_facts(record))
    return {"saved": True, "call_id": record["call_id"], "scorecard": result["scorecard"], "path": path.name}


@local_app.post("/local/end")
def end_call():
    if not call_log.turns or call_log.saved:
        return {"saved": False, "scorecard": ""}
    result = _save_and_score()
    result["trace"] = trace_snapshot()
    return result


def for_speech(text):
    """Say the company name and square feet. The written reply stays as written."""
    spoken = re.sub(r"\bSOBHA\b", "Sobha", text or "")
    return re.sub(r"\bsq\.?\s*ft\.?", "square feet", spoken, flags=re.IGNORECASE)


GREETING = (
    "Hi, this is Sobha Limited calling. I'm getting in touch about our residential projects in Bengaluru. "
    "Is now a good time for a quick call?"
)
_greeting_ready = {}


def speech_clauses(text):
    """Split a finished reply into spoken clauses. 'sq.' stays in one clause."""
    raw = (text or "").strip()
    if not raw:
        return []
    protected = re.sub(r"\bsq\.", lambda match: match.group(0)[:-1] + "\u2024", raw, flags=re.IGNORECASE)
    protected = re.sub(
        r"\b([AaPp])\.(?=[Mm]\.)",
        lambda match: match.group(1) + "\u2024",
        protected,
    )
    clauses = []
    for part in re.split(r"(?<=[.?!])\s+|\s*;\s*", protected):
        restored = part.replace("\u2024", ".").strip()
        if restored:
            clauses.append(restored)
    return clauses


@local_app.post("/local/clauses")
def list_clauses(turn: Turn):
    """Return one piece per sentence. Joining them into one Bulbul request delays the first word."""
    raw = (turn.text or "").strip()
    clauses = speech_clauses(raw)
    return {"clauses": clauses, "positions": call_log.reserve_clips(len(clauses))}


def speaking_style(text):
    """One pace and warmth for every clause. The speaker stays Ishita."""
    return 1.0, 0.6


_translation_cache = {}
_translation_pending = {}
_translation_lock = threading.Lock()
_translation_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="translate")


def clear_translations():
    """Drop cached clauses. Used by tests so one call does not answer the next."""
    with _translation_lock:
        _translation_cache.clear()
        _translation_pending.clear()


def _request_translation(text, target):
    """Ask Sarvam for one clause. None when the call does not return text."""
    try:
        posted = text[:2000]
        response = _post(
            TRANSLATE_URL,
            headers={
                "api-subscription-key": app_v3.SARVAM_API_KEY,
                "Content-Type": "application/json",
            },
            json={
                "input": posted,
                "source_language_code": "en-IN",
                "target_language_code": target,
                "model": "sarvam-translate:v1",
                "mode": "formal",
                "speaker_gender": "Female",
                "numerals_format": "international",
            },
            timeout=2,
        )
    except requests.Timeout:
        print("LOCAL TRANSLATE STATUS: timeout")
        return None
    if response.status_code != 200:
        print("LOCAL TRANSLATE STATUS:", response.status_code)
        return None
    # Sarvam bills this post even when the customer is still speaking English.
    call_log.note_translate(len(posted))
    try:
        translated = (response.json().get("translated_text") or "").strip()
    except Exception:
        return None
    return translated or None


def _fetch_and_store(clause, language):
    translated = _request_translation(clause, language)
    if translated:
        with _translation_lock:
            _translation_cache[(language, clause)] = translated
    return translated


def _release_translation(key, future):
    with _translation_lock:
        if _translation_pending.get(key) is future:
            _translation_pending.pop(key, None)


def _enqueue(clause, language):
    """Start a translation if this clause is not already ready or in flight."""
    clause = (clause or "").strip()
    if (
        not clause
        or language not in app_v3.SPOKEN_LANGUAGES
        or not app_v3.SARVAM_API_KEY
    ):
        return
    key = (language, clause)
    with _translation_lock:
        if key in _translation_cache or key in _translation_pending:
            return
        future = _translation_pool.submit(_fetch_and_store, clause, language)
        _translation_pending[key] = future
    future.add_done_callback(lambda done, item=key: _release_translation(item, done))


def translate_text(text, target):
    """One English clause in the customer's language. A cached clause is not requested again."""
    clause = (text or "").strip()
    if target not in app_v3.SPOKEN_LANGUAGES or not app_v3.SARVAM_API_KEY or not clause:
        return None
    key = (target, clause)
    with _translation_lock:
        cached = _translation_cache.get(key)
        if cached:
            return cached
        future = _translation_pending.get(key)
        if future is None:
            future = _translation_pool.submit(_fetch_and_store, clause, target)
            _translation_pending[key] = future
            future.add_done_callback(lambda done, item=key: _release_translation(item, done))
    try:
        return future.result(timeout=2) or None
    except Exception:
        return None


def _predicted_offer():
    """The catalog line that follows a purpose answer. It does not change the call."""
    matches = app_v3._current_matches()
    if not matches:
        return ""
    ceiling = app_v3.conversation_memory.get("price_ceiling")
    strict = bool(app_v3.conversation_memory.get("price_strict"))
    gave_part = bool(
        app_v3.conversation_memory.get("customer_part")
        or app_v3.conversation_memory.get("customer_place")
    )
    listed = app_v3._apartment_shortlist(matches)
    if (
        len(listed) > 2
        and gave_part
        and not app_v3.conversation_memory.get("narrow_asked")
        and not app_v3.conversation_memory.get("customer_place")
    ):
        return app_v3.catalog.suggestion(listed, bedrooms=app_v3._stated_bedrooms()) or ""
    closest = len(matches) > 2
    return app_v3.catalog.suggestion(
        matches,
        ceiling=ceiling,
        strict=strict,
        closest=closest,
        bedrooms=app_v3._stated_bedrooms(),
    ) or ""


def _preview_overview(projects):
    """The overview a yes would speak, without marking the project as opened."""
    chosen = list(projects)[:2]
    if not chosen:
        return ""
    shared = (
        len(chosen) == 2
        and chosen[0].get("place")
        and chosen[0]["place"] == chosen[1].get("place")
    )
    parts = [
        app_v3._theme_sentence(project, include_place=not shared)
        for project in chosen
    ]
    if shared:
        parts.append(app_v3.catalog.location_line(chosen))
    if not app_v3._configuration_already_chosen():
        parts.extend(app_v3._home_line(project, include_size=True) for project in chosen)
    question = (
        app_v3.OPEN_PROJECTS_QUESTION if len(chosen) > 1 else app_v3.OPEN_PROJECT_QUESTION
    )
    parts.append(question)
    return " ".join(part for part in parts if part)


def _offered_overviews():
    pending = [
        app_v3.catalog.BY_ID[item]
        for item in (app_v3.conversation_memory.get("pending_project_ids") or [])
        if item in app_v3.catalog.BY_ID
    ]
    if not pending:
        return []
    lines = []
    if len(pending) >= 2:
        lines.append(_preview_overview(pending[:2]))
    for project in pending[:2]:
        lines.append(_preview_overview([project]))
    return lines


def _upcoming_lines(reply):
    """The next spoken line, now that the call is in one language."""
    low = (reply or "").lower()
    lines = []
    if "part of bengaluru" in low or "which part" in low:
        lines.append(app_v3.catalog.CONFIGURATION_QUESTION)
    if "which configuration" in low:
        lines.append(app_v3.catalog.PURPOSE_QUESTION)
    if ("own use" in low or "live in" in low) and "investment" in low:
        offer = _predicted_offer()
        if offer:
            lines.append("Got it. You're looking at this as an investment. " + offer)
            lines.append("Got it. You're looking at this for your own use. " + offer)
        else:
            lines.append("Got it. You're looking at this as an investment.")
            lines.append("Got it. You're looking at this for your own use.")
    if (
        "interested to know about the project" in low
        or "which one shall i tell you about" in low
        or "shall i cover both" in low
    ):
        lines.extend(_offered_overviews())
    return lines


def _enqueue_lines(lines, languages):
    for line in lines:
        for clause in speech_clauses(line):
            for language in languages:
                _enqueue(clause, language)


def prepare_upcoming(reply):
    """Translate the next line in the language the customer is actually speaking."""
    try:
        language = app_v3.customer_language()
        if language not in app_v3.SPOKEN_LANGUAGES:
            return
        lines = [reply] if (reply or "").strip() else []
        lines.extend(_upcoming_lines(reply))
        _enqueue_lines(lines, [language])
    except Exception as exc:
        print("LOCAL TRANSLATE PREPARE:", type(exc).__name__)


def _bulbul_body(text, language_code):
    return {
        "text": text[:2500],
        "language_code": language_code,
        "model": BULBUL_MODEL,
        "speaker": BULBUL_SPEAKER,
        "pace": 1.0,
        "speech_sample_rate": 22050,
        "output_audio_codec": "wav",
    }


# Keep this Session. A new connection on every Sarvam call added about a second
# to first voice and to hearing. Two Bulbul calls at once did the same again.
_http = requests.Session()
_http.mount(
    "https://",
    requests.adapters.HTTPAdapter(pool_connections=4, pool_maxsize=2, pool_block=True),
)
_bulbul_gate = threading.Lock()


def _live_requests():
    """True when this process is calling Sarvam. A test replacement is left alone."""
    return getattr(requests.post, "__module__", "") == "requests.api"


def _post(url, **kwargs):
    """One kept connection. A second voice request waits so the first word is not slowed."""
    if not _live_requests():
        return requests.post(url, **kwargs)
    streaming = bool(kwargs.get("stream"))
    _bulbul_gate.acquire()
    try:
        try:
            response = _http.post(url, **kwargs)
        except requests.ConnectionError:
            response = _http.post(url, **kwargs)
    except Exception:
        _bulbul_gate.release()
        raise
    if streaming:
        response._gate = True
        return response
    _bulbul_gate.release()
    return response


def _release_gate(response):
    """Let the next voice request start once the first audio bytes are in hand."""
    if getattr(response, "_gate", False):
        response._gate = False
        _bulbul_gate.release()


def _finish_bulbul(response):
    """Return the shared voice connection after this clip is done."""
    _release_gate(response)
    if response is not None and hasattr(response, "close"):
        try:
            response.close()
        except Exception:
            pass


def open_bulbul_stream(text, language_code="en-IN", bill=True):
    """Start a Bulbul stream. None when the first audio does not arrive within 4 seconds."""
    if not app_v3.SARVAM_API_KEY or not (text or "").strip():
        return None
    try:
        response = _post(
            BULBUL_STREAM_URL,
            headers={
                "api-subscription-key": app_v3.SARVAM_API_KEY,
                "Content-Type": "application/json",
            },
            json=_bulbul_body(text, language_code),
            stream=True,
            timeout=4,
        )
        if bill:
            call_log.note_bulbul(len((text or "")[:2500]))
    except requests.RequestException as exc:
        print("LOCAL TTS STATUS:", type(exc).__name__)
        return None
    if response.status_code != 200:
        message = ""
        try:
            message = (response.json().get("error") or {}).get("message") or ""
        except Exception:
            message = ""
        print("LOCAL TTS STATUS:", response.status_code, message)
        _finish_bulbul(response)
        return None
    return response


def first_audio_chunk(response):
    """The first bytes, and the same iterator still holding the rest of the stream."""
    if response is None:
        return None, None
    try:
        if hasattr(response, "iter_content"):
            pending = response.iter_content(chunk_size=4096)
            while True:
                try:
                    chunk = next(pending)
                except StopIteration:
                    _release_gate(response)
                    return None, None
                if chunk:
                    _release_gate(response)
                    return chunk, pending
        audios = response.json().get("audios") or []
    except requests.Timeout:
        print("LOCAL TTS STATUS: timeout")
        _release_gate(response)
        return None, None
    except Exception:
        _release_gate(response)
        return None, None
    if not audios:
        _release_gate(response)
        return None, None
    try:
        audio = base64.b64decode(audios[0]) or None
    except Exception:
        audio = None
    _release_gate(response)
    return audio, None


def _remaining_chunks(response, first, pending):
    try:
        yield first
        if pending is None:
            return
        for chunk in pending:
            if chunk:
                yield chunk
    finally:
        _finish_bulbul(response)


def joined_audio(response, first, pending) -> bytes:
    """The full WAV from the same stream the page plays clause by clause."""
    return b"".join(_remaining_chunks(response, first, pending))


def prepare_greeting():
    """Voice the greeting and the repeated script lines once. Later calls play these files."""
    if not app_v3.SARVAM_API_KEY:
        return
    ready = [
        GREETING,
        app_v3.NAME_QUESTION,
        app_v3.NAME_AGAIN,
        app_v3.catalog.AREA_QUESTION,
        app_v3.catalog.CONFIGURATION_QUESTION,
        app_v3.catalog.PURPOSE_QUESTION,
        "Okay, that's good. Are you looking closer to Electronic City, Bannerghatta, or Banashankari?",
        "Okay, that's good. Are you looking closer to Whitefield, Panathur, Sarjapur, Koramangala, or Bhoganahalli?",
        "Sure. What time should I call you back?",
        app_v3.ADVISOR_CLOSE,
        app_v3.DATE_CALLBACK_CLOSE,
    ]
    for clause in [part for line in ready for part in speech_clauses(line)]:
        if _greeting_ready.get(clause):
            continue
        try:
            stream = open_bulbul_stream(clause, "en-IN", bill=False)
            first, pending = first_audio_chunk(stream)
            if not first:
                _finish_bulbul(stream)
                continue
            audio = joined_audio(stream, first, pending)
        except Exception:
            _finish_bulbul(locals().get("stream"))
            continue
        if audio:
            _greeting_ready[clause] = tighten_internal_gaps(audio)
    print("GREETING READY:", len(_greeting_ready), flush=True)


async def clause_bytes(text: str):
    """One clause as WAV or MP3, on the same Bulbul then Neerja path as the page."""
    written = (text or "").strip()
    english = for_speech(written)
    if not english:
        return None
    started = time.perf_counter()
    language = app_v3.customer_language()
    spoken = english
    translated = None
    if language in app_v3.SPOKEN_LANGUAGES:
        translated = translate_text(written, language)
        if translated:
            spoken = translated
        else:
            language = "en-IN"
    app_v3.conversation_memory["speech_language"] = language
    stream = open_bulbul_stream(spoken, language)
    first, pending = first_audio_chunk(stream)
    if not first:
        _finish_bulbul(stream)
        audio = await neerja_audio(english)
        if not audio:
            return None
        call_log.note_tts(int((time.perf_counter() - started) * 1000))
        return audio, "audio/mpeg"
    audio = joined_audio(stream, first, pending)
    call_log.note_tts(int((time.perf_counter() - started) * 1000))
    return audio, "audio/wav"


def lone_yes(transcript):
    """True when the clip is only a one-word yes, the sound a noisy room often becomes."""
    raw = re.sub(r"[^a-z\s]", " ", (transcript or "").lower())
    raw = re.sub(r"\s+", " ", raw).strip()
    return raw in {"yeah", "yes", "ya", "ok", "okay", "yep"}


def _named_parts(text):
    """North, East, or South named as whole words."""
    raw = re.sub(r"[^a-z0-9\s]", " ", (text or "").lower())
    words = set(raw.split())
    return [part for part in ("north", "east", "south") if part in words]


def _one_offered_place(transcript, line):
    """One place chosen from a question that listed more than one."""
    offered = app_v3.catalog.places_mentioned(line or "")
    named = app_v3.catalog.places_mentioned(transcript or "")
    return len(offered) > 1 and len(named) == 1 and named[0] in offered


def _purpose_choice(transcript, line):
    """One side of the purpose question. The whole question still counts as an echo."""
    low_line = (line or "").lower()
    if ("own use" not in low_line and "live in" not in low_line) or "investment" not in low_line:
        return False
    low = (transcript or "").lower()
    live = re.search(r"\b(to live|live in|for living|own use|end use)\b", low) is not None
    invest = re.search(r"\binvestment\b", low) is not None
    return live != invest


def _heard_words(text):
    raw = re.sub(r"[^a-z0-9\s]", " ", (text or "").lower())
    return [word for word in raw.split() if len(word) > 1]


def _short_choice(said, agent):
    """A brief answer, not the line just spoken."""
    return 0 < len(said) <= 6 and said != agent


def _bedroom_choice(transcript, said, agent):
    """A bedroom count. The configuration question itself is still an echo."""
    if not _short_choice(said, agent):
        return False
    return re.search(
        r"\b([1-4]|one|two|three|four)\s*-?\s*(?:bhk|bedroom)s?\b",
        (transcript or "").lower(),
    ) is not None


def _both_choice(transcript, line, said, agent):
    """Accepting both offered projects. The offer sentence itself is still an echo."""
    if "both" not in (line or "").lower() or not _short_choice(said, agent):
        return False
    return re.search(r"\bboth\b", (transcript or "").lower()) is not None


def _consecutive_copy(said, agent):
    """True when the heard words are a consecutive run of the spoken line."""
    if len(said) < 2 or len(agent) < 2:
        return False
    span = len(said)
    for start in range(len(agent) - span + 1):
        if agent[start:start + span] == said:
            return True
    return False


def _follows_spoken_line(said, agent):
    """A long clip that tracks the spoken line, allowing a few extra words."""
    if len(said) <= 6 or len(agent) < 8:
        return False
    matched = 0
    pos = 0
    for word in said:
        found = pos
        while found < len(agent) and agent[found] != word:
            found += 1
        if found >= len(agent):
            continue
        matched += 1
        pos = found + 1
    return matched >= 8 and matched / len(said) >= 0.75


def mostly_echo(transcript, line):
    """True when the clip is a consecutive copy of the line just spoken."""
    if len(_named_parts(transcript)) == 1:
        return False
    if _one_offered_place(transcript, line):
        return False
    if _purpose_choice(transcript, line):
        return False
    said = _heard_words(transcript)
    agent = _heard_words(line)
    if _bedroom_choice(transcript, said, agent):
        return False
    if _both_choice(transcript, line, said, agent):
        return False
    if len(said) < 2 or not agent:
        return False
    if _follows_spoken_line(said, agent):
        return True
    if any(word not in agent for word in said):
        return False
    return _consecutive_copy(said, agent)


async def neerja_audio(text):
    call_log.note_neerja(len(text or ""))
    communicate = edge_tts.Communicate(text, VOICE)
    parts = []
    try:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                parts.append(chunk["data"])
    except Exception as exc:
        print("LOCAL FALLBACK VOICE FAILED:", type(exc).__name__)
        return None
    return b"".join(parts)


@local_app.post("/local/speak")
async def speak_reply(turn: Turn):
    """Speak one clause. Playback can start on the first Bulbul chunk."""
    written = (turn.text or "").strip()
    english = for_speech(written)
    if not english:
        return Response(status_code=400)
    started = time.perf_counter()
    language = app_v3.customer_language()
    spoken = english
    translated = None
    if language in app_v3.SPOKEN_LANGUAGES:
        translated = translate_text(written, language)
        if translated:
            spoken = translated
        else:
            language = "en-IN"
    app_v3.conversation_memory["speech_language"] = language
    kept = _greeting_ready.get(english) if language not in app_v3.SPOKEN_LANGUAGES else None
    if kept:
        audio = trimmed_clause(kept)
        call_log.note_clip(audio, turn.position)
        return Response(
            content=audio,
            media_type="audio/wav",
            headers=_voice_headers(
                started, "bulbul-ishita", {"X-Audio-Format": "wav"}, opening=turn.opening
            ),
        )
    stream = open_bulbul_stream(spoken, language)
    first, pending = first_audio_chunk(stream)
    if not first:
        _finish_bulbul(stream)
        audio = await neerja_audio(english)
        media = "audio/mpeg"
        voice = "neerja"
        if not audio:
            return Response(status_code=502)
        call_log.note_clip(audio, turn.position)
        return Response(content=audio, media_type=media, headers=_voice_headers(started, voice, opening=turn.opening))
    # Send the first chunk now. Waiting for the whole file is what pushed the
    # dashboard from about 500 ms to 1.5–3 s. note_tts records this moment.
    return StreamingResponse(
        _remembering_chunks(stream, first, pending, turn.position),
        media_type="audio/wav",
        headers=_voice_headers(started, "bulbul-ishita", {"X-Audio-Format": "wav"}, opening=turn.opening),
    )


def tighten_internal_gaps(audio: bytes) -> bytes:
    """Shorten a quiet hole between words. The start and the quiet tail stay."""
    from local_call.phone import samples_to_wav, wav_to_samples

    try:
        samples, rate = wav_to_samples(audio)
    except (ValueError, wave.Error):
        return audio
    count = len(samples)
    if count == 0 or rate <= 0:
        return audio
    window = max(1, int(rate * 0.02))
    keep = int(rate * 0.08)
    limit = int(rate * 0.16)
    fade = max(1, int(rate * 0.005))
    flags = []
    start = 0
    while start + window <= count:
        chunk = samples[start:start + window]
        energy = sum(sample * sample for sample in chunk) / window
        flags.append((energy ** 0.5) / 32768.0 >= 0.01)
        start += window
    if not flags:
        return audio
    runs = []
    index = 0
    while index < len(flags):
        flag = flags[index]
        end = index + 1
        while end < len(flags) and flags[end] == flag:
            end += 1
        runs.append((index * window, min(count, end * window), flag))
        index = end
    output = []
    changed = False
    fade_in = False
    for number, (begin, end, loud) in enumerate(runs):
        piece = samples[begin:end]
        if fade_in and piece:
            span = min(fade, len(piece))
            for step in range(span):
                piece[step] = int(piece[step] * (step + 1) / span)
            fade_in = False
        if loud or not (
            number > 0
            and runs[number - 1][2]
            and number + 1 < len(runs)
            and runs[number + 1][2]
            and (end - begin) > limit
        ):
            output.extend(piece)
            continue
        piece = piece[:keep]
        span = min(fade, len(piece))
        for step in range(span):
            at = len(piece) - span + step
            piece[at] = int(piece[at] * (span - step) / span)
        output.extend(piece)
        changed = True
        fade_in = True
    output.extend(samples[len(flags) * window:])
    if not changed:
        return audio
    return samples_to_wav(output, rate)


def trimmed_clause(audio: bytes) -> bytes:
    """Drop the quiet tail. The same 80 ms keep the call page uses."""
    from local_call.phone import samples_to_wav, wav_to_samples

    try:
        samples, rate = wav_to_samples(audio)
    except (ValueError, wave.Error):
        return audio
    count = len(samples)
    if count == 0 or rate <= 0:
        return audio
    window = max(1, int(rate * 0.02))
    keep = int(rate * 0.08)
    last_loud = 0
    start = 0
    while start + window <= count:
        chunk = samples[start:start + window]
        energy = sum(sample * sample for sample in chunk) / window
        if (energy ** 0.5) / 32768.0 >= 0.01:
            last_loud = start + window
        start += window
    if not last_loud:
        return audio
    seconds = min(count, last_loud + keep) / rate
    duration = count / rate
    if seconds < 0.12 or duration - seconds <= 0.02:
        return audio
    return samples_to_wav(samples[: min(count, last_loud + keep)], rate)


def _remembering_chunks(response, first, pending, position=None):
    """Play the clause and keep the same bytes for the call recording."""
    collected = bytearray()
    try:
        for chunk in _remaining_chunks(response, first, pending):
            if chunk:
                collected.extend(chunk)
            yield chunk
    finally:
        if collected:
            saved = trimmed_clause(tighten_internal_gaps(bytes(collected)))
            call_log.note_clip(saved, position)


def _voice_headers(started: float, voice: str, extra: dict | None = None, opening: bool = True) -> dict:
    """Name the voice, and the first-clause wait once."""
    headers = {"X-Voice": voice}
    if extra:
        headers.update(extra)
    elapsed = int((time.perf_counter() - started) * 1000)
    if opening and call_log.note_tts(elapsed):
        headers["X-Tts-Ms"] = str(elapsed)
    latest = call_log.turns[-1] if call_log.turns else None
    if latest is not None:
        headers["X-Turn-Cost"] = json.dumps(
            {"turn_index": latest.get("turn_index"), **_voice_amounts(latest)},
            separators=(",", ":"),
        )
    return headers


def clip_has_speech(audio: bytes, min_seconds: float = 0.25) -> bool:
    """True when a clip rises above the room for long enough to be the customer."""
    try:
        with wave.open(io.BytesIO(audio), "rb") as wav:
            channels = wav.getnchannels()
            width = wav.getsampwidth()
            rate = wav.getframerate()
            frames = wav.readframes(wav.getnframes())
    except (wave.Error, EOFError):
        return False
    if channels != 1 or width != 2 or rate <= 0 or not frames:
        return False
    count = len(frames) // 2
    samples = struct.unpack("<" + "h" * count, frames[: count * 2])
    frame_n = max(1, int(rate * 0.02))
    levels = []
    for start in range(0, count - frame_n + 1, frame_n):
        chunk = samples[start : start + frame_n]
        energy = sum(sample * sample for sample in chunk) / len(chunk)
        levels.append((energy ** 0.5) / 32768.0)
    if not levels:
        return False
    quiet = [level for level in levels if level < 0.02]
    if len(quiet) >= 3:
        ordered = sorted(quiet)
        floor = ordered[len(ordered) // 2]
        threshold = max(0.012, floor * 2)
    else:
        threshold = 0.012
    loud = sum(1 for level in levels if level > threshold)
    return (loud * frame_n / rate) >= min_seconds


def _offered_project_names():
    """The project just offered, without the SOBHA prefix."""
    memory = app_v3.conversation_memory
    ids = memory.get("pending_project_ids") or memory.get("active_project_ids") or []
    names = []
    for item in ids:
        project = app_v3.catalog.BY_ID.get(item)
        spoken = (project or {}).get("spoken") or ""
        short = re.sub(r"^SOBHA\s+", "", spoken, flags=re.I).strip()
        if short and short not in names:
            names.append(short)
    return names


def _yes_no_kind(question):
    """A question waiting for yes or no, not for a place."""
    low = (question or "").lower()
    if "interested to know about the project" in low:
        return "interest"
    if ("own use" in low or "live in" in low) and "investment" in low:
        return "purpose"
    if "site visit" in low:
        return "visit"
    return ""


def stt_keyterms():
    """Boost the words the open question is waiting for."""
    memory = app_v3.conversation_memory
    last = memory.get("last_agent_question") or ""
    low = last.lower()
    if "your name" in low:
        return "[]"
    if "date and time" in low and "visit" in low:
        return json.dumps([
            "today", "tomorrow", "Monday", "Tuesday", "Wednesday", "Thursday",
            "Friday", "Saturday", "Sunday", "morning", "evening",
        ])
    if memory.get("stage") == "greeting" and ("good time" in low or "quick call" in low):
        return "[]"
    kind = _yes_no_kind(last)
    if kind == "interest":
        terms = ["yes", "sure", "yeah", *_offered_project_names()]
    elif kind == "purpose":
        terms = ["own use", "live", "investment"]
    elif kind == "visit":
        terms = ["yes", "sure", "yeah", *_offered_project_names()]
    else:
        offered = app_v3.catalog.places_mentioned(last) if "closer to" in low else []
        terms = [] if offered else ["SOBHA", "BHK"]
        part_question = "part of bengaluru" in low or "which part" in low
        if offered:
            # The spoken place is matched from the transcript. Boosting the list pulls the last name.
            pass
        elif part_question:
            terms.extend(["Bengaluru", "Bangalore", "North", "East", "South", "West"])
        elif "cover both" in low or "which one shall i" in low:
            for item in (memory.get("pending_project_ids") or []):
                project = app_v3.catalog.BY_ID.get(item)
                if project and project.get("spoken"):
                    terms.append(project["spoken"])
            terms.append("both")
        elif _offered_project_names() and not _configuration_question_open():
            terms = [
                name for name in _offered_project_names()
                if "townpark" not in name.lower() or "townpark" in low
            ]
        elif "townpark" in low:
            terms.append("Townpark")
    seen = []
    for term in terms:
        if term not in seen:
            seen.append(term)
    return json.dumps(seen)


BOOSTED_KEYTERMS = (
    "electronic city",
    "hosur road",
    "whitefield",
    "townpark",
    "sobha",
    "bhk",
)


def _configuration_question_open():
    last = (app_v3.conversation_memory.get("last_agent_question") or "").lower()
    return re.search(r"which configuration|one, two, three|bhk homes", last) is not None


def _only_a_place_or_brand(raw):
    """True when nothing is left after the place names and SOBHA."""
    remaining = raw
    for place in app_v3.catalog.places_mentioned(raw):
        remaining = re.sub(rf"\b{re.escape(place.lower())}\b", " ", remaining)
    remaining = re.sub(r"\bsobha\b", " ", remaining)
    remaining = re.sub(r"\s+", " ", remaining).strip()
    named = bool(app_v3.catalog.places_mentioned(raw)) or "sobha" in raw
    return named and re.search(r"[a-z0-9]", remaining) is None


def transcript_is_only_keyterms(text):
    """A clip that comes back as only a boosted word was not an answer."""
    raw = re.sub(r"[^a-z0-9\s]", " ", (text or "").lower())
    raw = re.sub(r"\s+", " ", raw).strip()
    if not raw:
        return False
    if _yes_no_kind(app_v3.conversation_memory.get("last_agent_question")) and _only_a_place_or_brand(raw):
        return True
    remaining = raw
    for term in BOOSTED_KEYTERMS:
        remaining = re.sub(rf"\b{re.escape(term)}\b", " ", remaining)
    if re.search(r"[a-z0-9]", remaining):
        return False
    return not (raw == "bhk" and _configuration_question_open())


def unanswered_greeting(text):
    """Noise at the greeting is not a turn. A yes, a no, or a question still is."""
    if app_v3.conversation_memory.get("stage") != "greeting":
        return False
    if re.search(r"\b(?:who|why|what|how)\b|\?", text or "", re.I):
        return False
    if app_v3._asks_to_change_language(text):
        return False
    if app_v3.wants_a_callback(text) or app_v3.asks_to_call_later(text):
        return False
    if (
        app_v3.is_positive(text)
        or app_v3.available_to_talk(text)
        or app_v3.agrees_to_talk_now(text)
    ):
        return False
    if app_v3.is_a_hold(text) or app_v3.is_clear_negative(text) or app_v3.greeting_starts_with_no(text):
        return False
    if app_v3.catalog.project_named_in(text):
        return False
    if app_v3.conversation_memory.get("awaiting_callback_time"):
        return False
    if app_v3.callback_time_named(text):
        return False
    return True


def transcribe_clip(audio: bytes, heard: str = "1") -> dict:
    """Saaras on one clip. The browser speech service is not used."""
    if len(audio) < 800 or not clip_has_speech(audio):
        return {"text": ""}
    if not app_v3.SARVAM_API_KEY:
        return {"text": "", "error": "Speech transcription is not configured."}
    call_log.note_audio(wav_seconds(audio))
    started = time.perf_counter()
    hearing_name = "your name" in (app_v3.conversation_memory.get("last_agent_question") or "").lower()
    response = _post(
        "https://api.sarvam.ai/speech-to-text",
        headers={"api-subscription-key": app_v3.SARVAM_API_KEY},
        files={"file": ("speech.wav", audio, "audio/wav")},
        data={
            "model": "saaras:v4",
            "mode": "transcribe" if hearing_name else "translate",
            "language_code": "en-IN" if hearing_name else app_v3.stt_language_code(),
            "keyterms": stt_keyterms(),
        },
        timeout=30,
    )
    if response.status_code != 200:
        detail = ""
        try:
            err = response.json().get("error") or {}
            detail = f"{err.get('code', '')} {(err.get('message') or '')[:160]}".strip()
        except Exception:
            detail = "unreadable"
        print("LOCAL STT STATUS:", response.status_code, detail)
        return {"text": "", "error": "Could not transcribe that. Please say it again."}
    body = response.json()
    transcript = (body.get("transcript") or "").strip()
    if transcript_is_only_keyterms(transcript):
        return {"text": ""}
    if mostly_echo(transcript, app_v3.conversation_memory.get("last_spoken_reply")):
        print("DROPPED ECHO:", transcript, flush=True)
        return {"text": ""}
    if unanswered_greeting(transcript):
        print("DROPPED GREETING:", transcript, flush=True)
        return {"text": ""}
    if str(heard) == "0" and lone_yes(transcript):
        return {"text": ""}
    if transcript:
        app_v3.note_detected_language(body.get("language_code"), transcript)
        call_log.note_stt(transcript, int((time.perf_counter() - started) * 1000))
        call_log.note_clip(audio)
    return {"text": transcript}


@local_app.post("/local/listen")
async def listen(file: UploadFile = File(...), heard: str = Form("1")):
    """Transcribe one microphone clip. The browser speech service is not used."""
    return transcribe_clip(await file.read(), heard)


@local_app.websocket("/exotel/media")
async def exotel_media(socket: WebSocket):
    """Exotel voice socket. The script and the voice stay the ones on this page."""
    from local_call.phone import phone_socket

    await phone_socket(socket)


@asynccontextmanager
async def _keep_the_greeting_ready(_app):
    prepare_greeting()
    yield


local_app.router.lifespan_context = _keep_the_greeting_ready


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(local_app, host="127.0.0.1", port=8021)
