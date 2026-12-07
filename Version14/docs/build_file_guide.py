"""Build the 7 December file-by-file code guide.

Run from the repository root:

    venv\\Scripts\\python.exe Version14\\docs\\build_file_guide.py

The 5 December and 7 December concept guides are left unchanged.
"""

from __future__ import annotations

import sys
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[2]
DOCS = Path(__file__).resolve().parent
DOCX = ROOT / "Version14" / "SOBHA_AI_Calling_Agent_Files_7Dec2026.docx"
sys.path.insert(0, str(DOCS))

import word_flow
from build_code_guide import add_body, add_code, add_figure, add_heading, add_table, _set_run_font
from word_flow import Flow


def _footer(section):
    footer = section.footer
    footer.is_linked_to_previous = False
    paragraph = footer.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
    lead = paragraph.add_run("SOBHA Bengaluru AI Calling Agent  ·  File guide  ·  7 December 2026  ·  ")
    _set_run_font(lead, size=9, color=(90, 96, 102))
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instruction = OxmlElement("w:instrText")
    instruction.set(qn("xml:space"), "preserve")
    instruction.text = " PAGE "
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    for piece in (begin, instruction, end):
        run = paragraph.add_run()
        _set_run_font(run, size=9, color=(90, 96, 102))
        run._r.append(piece)


def figure_turn():
    flow = Flow("Figure 1", width=6.7)
    flow.full("blue", "The browser sends one clip.", pt=12, bold=True)
    flow.down(0.14)
    flow.full("blue", "transcribe_clip sends the clip to Saaras.", pt=12, bold=True)
    flow.down(0.14)
    flow.full("teal", "handle_speech chooses the sentence.", pt=12, bold=True)
    flow.down(0.14)
    flow.full("slate", "Bulbul speaks it. Neerja only if there is no audio.", pt=12, bold=True)
    return flow


def figure_model():
    flow = Flow("Figure 2", width=6.7)
    flow.full("cream", "Does the script already have this line?", pt=12, bold=True)
    flow.down(0.12)
    flow.fork(
        [
            ("green", "Speak that line. The model is not called.", "Yes"),
            ("rose", "generate_response, or unmatched_model_answer.", "No line"),
        ]
    )
    return flow


def build():
    word_flow._DOC_ID = 1
    document = Document()
    section = document.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.left_margin = Cm(1.7)
    section.right_margin = Cm(1.7)
    section.top_margin = Cm(1.6)
    section.bottom_margin = Cm(1.6)
    _footer(section)

    normal = document.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11.5)
    normal.font.color.rgb = RGBColor(32, 36, 40)
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")

    title = document.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_after = Pt(2)
    title_run = title.add_run("Sobha AI calling agent")
    _set_run_font(title_run, size=26, bold=True, color=(27, 58, 75))
    subtitle = document.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.paragraph_format.space_after = Pt(12)
    subtitle_run = subtitle.add_run("File guide  ·  7 December 2026")
    _set_run_font(subtitle_run, size=14, color=(31, 111, 120))

    add_heading(document, "1. What this report is")
    add_body(
        document,
        "The other guide explains the call. This one opens each file and shows the code that does the work. "
        "A shortened block keeps the order of the checks. A line of dots stands for a repeated tail, and the sentence under the block says what was left out.",
    )

    add_heading(document, "2. Version14/app_v3.py")
    add_body(
        document,
        "This file owns the stages, the written lines, and the two calls to the language model. "
        "handle_speech receives every customer reply and returns the next sentence.",
    )
    add_heading(document, "What every turn does first", level=2)
    add_body(
        document,
        "The turn corrects hearing slips, then answers two cases before the stage is considered.",
    )
    add_code(
        document,
        """
user_text = correct_stt(raw_text, stage=stage)
note_requested_language(user_text)
if unstored_detail_named(user_text):
    _keep_unstored_topic(user_text)
    return Response(content=qualification_twiml(unstored_detail_line()), ...)
if conversation_memory.get("visit_offered") and defers_the_visit(user_text):
    _remember_visit(user_text, "Will check and confirm later")
    return advisor_followup_twiml()
""",
    )
    add_body(
        document,
        "correct_stt repairs common hearing slips. An unstored detail, such as maintenance, parking, RERA, possession, approval, or the builder, is answered at once. Once a visit has been offered, “I will let you know later” is stored and the call closes. No date is asked. The dots replace the repeated media_type tail.",
    )

    add_heading(document, "The greeting branch", level=2)
    add_body(document, "The greeting checks run in this order. The first match is the one that is spoken.")
    add_code(
        document,
        """
if stage == "greeting":
    if wants_a_callback(user_text):
        return ask_or_confirm_callback(user_text)
    if (
        is_positive(user_text)
        or available_to_talk(user_text)
        or agrees_to_talk_now(user_text)
        or is_script_acknowledgement(user_text)
        or catalog.project_named_in(user_text)
    ):
        conversation_memory["stage"] = "qualify"
        if conversation_memory.get("returning"):
            line = _resume_line()
            ...
        return Response(content=qualification_twiml(NAME_QUESTION), ...)
    if is_a_hold(user_text):
        return hold_twiml()
    if is_clear_negative(user_text) or greeting_starts_with_no(user_text):
        if declines_the_project(user_text):
            return advisor_followup_twiml()
        return Response(content=polite_exit_twiml(
            "Alright, thanks for letting me know. Have a lovely day."), ...)
""",
    )
    add_body(
        document,
        "A callback confirms a time and closes. A yes moves the stage to qualify and asks for the name. A hold waits. A short no closes with a polite goodbye. “Not interested” uses the sales-advisor line. The dots are the returning caller: that yes speaks _resume_line instead of the name question.",
    )

    add_heading(document, "The visit", level=2)
    add_body(document, "The visit question is spoken once. A no on that stage is handled before a yes.")
    add_code(
        document,
        """
def offer_the_visit_once():
    if conversation_memory.get("visit_offered"):
        return advisor_followup_twiml()
    conversation_memory["visit_offered"] = True
    conversation_memory["stage"] = "propose_slot"
    return Response(content=propose_slot_twiml(), ...)

def polite_stop(user_text):
    ...
    if on_visit and (
        defers_the_visit(user_text)
        or has_not_finalized(user_text)
        or finished_this_topic(user_text)
        or is_clear_negative(user_text)
    ):
        if defers_the_visit(user_text):
            _remember_visit(user_text, "Will check and confirm later")
        elif is_clear_negative(user_text):
            _remember_visit(user_text, "Clear no")
        return advisor_followup_twiml()
""",
    )
    add_body(
        document,
        "offer_the_visit_once sets the stage to propose_slot. polite_stop stores a later answer or a clear no and closes. A clear yes, checked after this stop, stores Clear yes and asks VISIT_WHEN_QUESTION. The agent does not book the visit. The dots are the callback and project-decline checks that run before the visit test.",
    )

    add_heading(document, "The catalog questions", level=2)
    add_body(document, "One catalog question is asked at a time. A plot does not hear the bedroom question.")
    add_code(
        document,
        """
def _ask_configuration():
    if conversation_memory.get("customer_bedrooms") is not None:
        return False
    if conversation_memory.get("configuration_skipped") or conversation_memory.get("config_prompted"):
        return False
    if conversation_memory.get("wants_plot"):
        return False
    matches = _current_matches()
    if catalog.only_plots(matches):
        return False
    ...
    return True

def _next_catalog_question():
    if not conversation_memory.get("customer_part") and not conversation_memory.get("customer_place"):
        ...
        return catalog.AREA_QUESTION
    if _ask_configuration():
        return catalog.CONFIGURATION_QUESTION
    if not conversation_memory.get("customer_purpose"):
        return catalog.PURPOSE_QUESTION
    return None
""",
    )
    add_body(
        document,
        "_next_catalog_question asks the part of Bengaluru, then the configuration, then the purpose. _ask_configuration returns no question when bedrooms are already known, when the question was already asked, or when the customer wants a plot. The dots in _ask_configuration are the strict price-ceiling test. The dots in _next_catalog_question are the flags that skip a question already asked.",
    )

    add_heading(document, "When the language model is called", level=2)
    add_body(
        document,
        "Two functions post to SARVAM_URL, https://api.sarvam.ai/v1/chat/completions, with MODEL set to sarvam-105b-conversations. "
        "Saaras writes the words the customer spoke. Bulbul speaks the sentence. Neither of those is this call. "
        "The judge in the later section scores a saved call and does not speak on it.",
    )
    add_figure(
        document,
        figure_model(),
        "Figure 2. A written line is spoken as it stands. The model is used only when the script has no line.",
    )
    add_body(
        document,
        "_script_owns keeps a yes, a no, a callback, a part, a place, a project, a plot, West, a configuration, a purpose, or a budget on the script.",
    )
    add_code(
        document,
        """
def _script_owns(user_text):
    if (
        is_positive(user_text)
        or is_clear_negative(user_text)
        or available_to_talk(user_text)
        or asks_to_call_later(user_text)
    ):
        return True
    if (
        catalog.part_of_city(user_text)
        or catalog.place_named(user_text)
        or catalog.project_named_in(user_text)
        or catalog.wants_a_plot(user_text)
        or _names_west_bengaluru(user_text)
    ):
        return True
    if extract_configuration(user_text) or is_bare_configuration_word(user_text):
        return True
    if is_purpose_statement(user_text) or _skips_catalog_question(user_text):
        return True
    return catalog.budget_ceiling(user_text)[0] is not None
""",
    )
    add_body(
        document,
        "An outside project name and an undecided reply are also owned by the script, in the same project test. A true result here means the model is not called.",
    )
    add_code(
        document,
        """
def _catalog_or_model(user_text):
    reply = catalog_reply(user_text)
    if (
        reply is None
        and conversation_memory.get("awaiting_suggestion")
        and not _script_owns(user_text)
    ):
        question = (conversation_memory.get("last_agent_question") or "").strip()
        return answer_then_ask(user_text, question or catalog.AREA_QUESTION)
    if _repeats_the_open_question(reply) and not _script_owns(user_text):
        question = conversation_memory.get("last_agent_question") or ""
        return answer_then_ask(user_text, question)
    return route_known(reply)

# At the end of the greeting branch:
return answer_then_ask(user_text, "Is now a good time for a quick call?")
""",
    )
    add_body(
        document,
        "_catalog_or_model calls answer_then_ask only when the catalog has no line and the script does not own the sentence, or when the catalog would only repeat the open question. The greeting reaches that same unmatched door when none of its written checks match.",
    )
    add_code(
        document,
        """
def grounded_reply(user_text):
    if is_script_acknowledgement(user_text):
        return _spoken_acknowledgement()
    card = reply_from_active_cards(user_text)
    if card:
        return card
    repeated = unclear_prompt(user_text)
    if repeated:
        return repeated
    ...
    kind = _strict_fact_question(user_text)
    if kind and intent != "amenities":
        answer = _answer_strict_fact(user_text, kind)
        ...
        return answer
    brochure_context, top_score = retrieve_context(intent, turn_query(user_text))
    if intent == "amenities" and _amenities_come_from_brochure():
        return _brochure_amenity_answer(user_text, brochure_context, top_score)
    answer = generate_response(user_text, intent, brochure_context, top_score)
    ...
    return answer

def _brochure_amenity_answer(user_text, brochure_context, top_score):
    if not passage_supports_intent("amenities", brochure_context):
        answer = AMENITY_NOT_CONFIRMED
    else:
        answer = generate_response(user_text, "amenities", brochure_context, top_score)
""",
    )
    add_body(
        document,
        "grounded_reply is the only path to generate_response. An acknowledgement, a fact already on the card, an unclear prompt, and a strict area, place, time, or date return a written line first. An amenity whose brochure passage supports it is the first generate_response call. Any other remaining project question is the second. The dots are the stored-preference note and the repeated-answer check.",
    )
    add_code(
        document,
        """
def answer_faq_and_prompt(user_text, nudge_visit=False):
    answer = grounded_reply(user_text)

# On propose_slot, after the written visit checks:
return answer_in_place(user_text)

# A yes to a brochure amenity:
answer = (grounded_reply(user_text) or "").strip()
""",
    )
    add_body(
        document,
        "answer_faq_and_prompt uses grounded_reply for a project question. answer_in_place uses it when a visit-stage turn is still a project question. reply_for_accepted_topic uses it when the customer accepts an amenity that comes from the brochure.",
    )

    add_heading(document, "The project-question door", level=2)
    add_body(
        document,
        "generate_response builds one request. The system words tell Sarvam to answer only the customer’s point, to ask at most one question, and not to book a visit. The user words carry the customer’s sentence, the detected topic, the stage, the known preferences, the last question, the previous call, card(), and the brochure excerpts.",
    )
    add_code(
        document,
        """
user_prompt = (
    f"Customer said: {user_query}\\n"
    f"Detected topic: {intent}\\n"
    f"Current stage: {stage}\\n"
    f"{known_line}\\n"
    f"{continuation}\\n\\n"
    f"{_previous_call_block()}"
    f"{card_block}"
    f"{combined_context}\\n\\n"
    "Speak only the reply to this customer."
)
payload = {
    "model": MODEL,
    "messages": [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ],
    "temperature": 0.1,
    "max_tokens": 180,
}
tag_model("generate_response")
response = requests.post(SARVAM_URL, headers=headers, json=payload, timeout=20)
cleaned_answer = clean_response(raw_answer)
if (
    not cleaned_answer
    or finish_reason == "length"
    or contains_invented_commercial_claim(cleaned_answer, combined_context)
):
    return safe_spoken_fallback(user_query, intent)
...
if intent == "amenities" and _amenities_come_from_brochure():
    spoken = drop_unsupported_amenity_claims(spoken, f"{brochure_context}\\n{cards}")
    spoken = _amenity_facts_only(spoken) or AMENITY_NOT_CONFIRMED
spoken = limit_to_one_question(spoken) if spoken else ""
spoken = fit_spoken_length(spoken) if spoken else ""
return spoken or move_on_line()
""",
    )
    add_body(
        document,
        "MODEL is sarvam-105b-conversations. Temperature is 0.1, the reply may use 180 tokens, and the request waits 20 seconds. tag_model records this call. An empty reply, a reply cut off for length, or an invented price falls back to a written line. An amenity is kept only when the brochure states it. The last two lines leave one question and fit the line to a spoken length. The dots are the other drops, in the order the function runs them.",
    )

    add_heading(document, "The unmatched door", level=2)
    add_body(
        document,
        "unmatched_model_answer is the second post. answer_then_ask calls it for a remark the script does not recognise, then asks the open script question again.",
    )
    add_code(
        document,
        """
system_prompt = (
    "Answer only the customer's latest point in one or two short spoken sentences. "
    "Do not ask a question. "
    "Do not name a price. "
    f"Do not name a project. Projects already selected: {allowed}. "
)
payload = {
    "model": MODEL,
    "messages": [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": f"{_previous_call_block()}Customer said: {user_text}"},
    ],
    "temperature": 0.1,
    "max_tokens": 120,
}
tag_model("unmatched_model_answer")
response = requests.post(SARVAM_URL, headers=headers, json=payload, timeout=20)
return _limit_unmatched_answer(user_text, clean_response(raw) or "")
""",
    )
    add_body(
        document,
        "Temperature is 0.1, the reply may use 120 tokens, and the request waits 20 seconds. tag_model records this call. The system words forbid a question, a price, and a project that is not already selected. _limit_unmatched_answer drops a sentence that breaks those rules.",
    )

    add_heading(document, "A later call", level=2)
    add_body(document, "opening_line is the first sentence when the same number calls again.")
    add_code(
        document,
        """
if outcome == "Clear yes":
    return (
        f"{lead} Your visit to {target} is already noted{_noted_when()}. "
        "Is now a good time to continue?"
    )
if outcome == "Clear no":
    return f"{lead} Last time you preferred not to go ahead. Is now a good time to continue?"
if outcome == "Will check and confirm later":
    return (
        f"{lead} Last time you wanted to check and confirm a visit to {target}. "
        "Is now a good time to continue?"
    )
""",
    )
    add_body(
        document,
        "A stored clear yes says the visit is already noted. A stored clear no leaves the earlier decision. A deferred visit says the customer wanted to confirm it. _resume_line, after a yes to continue, does not ask a step that is already known.",
    )

    add_heading(document, "3. local_call/index.html")
    add_body(
        document,
        "The page is the microphone. It decides when a clip is long enough to send. It does not choose the sentence.",
    )
    add_code(
        document,
        """
const frameSeconds = 4096 / context.sampleRate;
capture = {
  speechNeeded: Math.max(3, Math.round(0.45 / frameSeconds)),
  customerNeeded: Math.max(3, Math.round(0.25 / frameSeconds)),
  quietNeeded: Math.max(12, Math.round(1.6 / frameSeconds)),
};
""",
    )
    add_body(
        document,
        "speechNeeded waits 0.45 seconds during the greeting and when the customer speaks over the agent. customerNeeded waits 0.25 seconds on an ordinary turn. quietNeeded waits about 1.6 seconds of quiet, and then the page sends one clip.",
    )

    add_heading(document, "4. local_call/server.py")
    add_body(
        document,
        "This file serves the review page on port 8021. It hears the clip, asks app_v3.py for the sentence, and speaks that sentence.",
    )
    add_figure(
        document,
        figure_turn(),
        "Figure 1. One browser turn. The script chooses the sentence. The voice only speaks it.",
    )
    add_heading(document, "Start and one turn", level=2)
    add_code(
        document,
        """
async def start_call():
    payload = payload_from(await app_v3.voice())
    ...
    return payload

async def take_turn(turn: Turn):
    speech = (turn.text or "").strip()
    async def run():
        return await app_v3.handle_speech(_Request(speech), SpeechResult=speech)
""",
    )
    add_body(
        document,
        "start_call asks app_v3.voice for the greeting. take_turn sends the customer’s words to handle_speech. The dots in start_call record the reply and prepare the voice.",
    )
    add_heading(document, "Saaras", level=2)
    add_code(
        document,
        """
hearing_name = "your name" in (app_v3.conversation_memory.get("last_agent_question") or "").lower()
response = requests.post(
    "https://api.sarvam.ai/speech-to-text",
    ...
    data={
        "model": "saaras:v4",
        "mode": "transcribe" if hearing_name else "translate",
        "language_code": "en-IN" if hearing_name else app_v3.stt_language_code(),
    },
)
""",
    )
    add_body(
        document,
        "transcribe_clip sends one clip to Saaras. While the agent is asking for the name, the mode is transcribe and the language is en-IN. On every other turn the mode is translate. The dots are the request headers and the audio file.",
    )
    add_heading(document, "Bulbul, then Neerja", level=2)
    add_code(
        document,
        """
BULBUL_MODEL = "bulbul:v4-flash"
BULBUL_SPEAKER = "ishita_enhi_customer"
VOICE = "en-IN-NeerjaNeural"

stream = open_bulbul_stream(spoken, language)
first, pending = first_audio_chunk(stream)
if not first:
    audio = await neerja_audio(english)
""",
    )
    add_body(
        document,
        "Bulbul speaks the line in Ishita’s voice. neerja_audio speaks only when Bulbul returns no audio.",
    )

    add_heading(document, "5. local_call/projects.py")
    add_body(
        document,
        "This file loads the approved projects and keeps the ones that fit what the customer has said. One offer is spoken from that list.",
    )
    add_code(
        document,
        """
def matching_projects(part=None, bedrooms=None, ceiling=None, strict=False, place=None, plots_only=False):
    chosen = []
    for project in PROJECTS:
        if part and project["part"] != part:
            continue
        if place and project["place"] != place:
            continue
        if plots_only and project["home_type"] != "plot":
            continue
        if bedrooms is not None and not _fits_bedrooms(project, bedrooms):
            continue
        if ceiling is not None:
            ...
        chosen.append(project)
    return chosen

def only_plots(projects):
    return bool(projects) and all(project["home_type"] == "plot" for project in projects)
""",
    )
    add_body(
        document,
        "matching_projects filters by part, place, bedrooms, and budget. only_plots tells the catalog to skip the bedroom question when every match is a plot. The dots are the strict and ordinary price comparisons. West is refused in app_v3.py by _names_west_bengaluru. It is not a part in this filter.",
    )
    add_code(
        document,
        """
def suggestion(projects, ceiling=None, strict=False, closest=False, bedrooms=None):
    if len(projects) == 1 and not closest:
        return _one_project_offer(projects[0], bedrooms)
    if len(projects) == 2 and not closest:
        return f"{_pair_price(first, second)} Which one shall I tell you about, or shall I cover both?"
    ...

def card(project):
    return (
        f"Project: {project['spoken']}. Theme: {project['theme']}. "
        f"Location: {project['location']}. Part: {project['part']} Bengaluru. "
        f"Size: {project['size_band']}. Configuration: {configuration}. "
        f"Starting price: {price}."
    )
""",
    )
    add_body(
        document,
        "suggestion speaks one offer, or asks which of two projects to open. card() is the fact string the caller may use and the scorecard may check. The dots keep the two lowest prices when the list is longer, or ask which place is closer.",
    )

    add_heading(document, "6. local_call/customer_memory.py")
    add_body(document, "One card is kept for each phone number. A later call continues from that card.")
    add_code(
        document,
        """
def phone_key(number: str) -> str:
    digits = re.sub(r"\\D", "", number or "")
    if len(digits) < 10:
        return ""
    return digits[-10:]

PREFERENCE_FIELDS = (
    "customer_name",
    "customer_part",
    "customer_place",
    "customer_purpose",
    "customer_bedrooms",
    "wants_plot",
    "active_project_ids",
    "visit_outcome",
    "visit_day",
    "selected_slot",
    "callback_when",
)
""",
    )
    add_body(
        document,
        "phone_key keeps the last 10 digits, so 098, +91, and 91 are the same customer. PREFERENCE_FIELDS are the values opening_line reads on the next call. Language and the price ceiling are stored in the same tuple.",
    )
    add_code(
        document,
        """
def save_card(number, memory, turns, call_id="", folder=None):
    if path is None or not customer_spoke(turns):
        return None
    card = {
        "phone": phone_key(number),
        "calls": int(previous.get("calls") or 0) + 1,
        "spoke": True,
        "preferences": {field: memory.get(field) for field in PREFERENCE_FIELDS},
        "turns": spoken[-8:],
    }
    path.write_text(json.dumps(card, indent=2), encoding="utf-8")
""",
    )
    add_body(
        document,
        "save_card writes the card only when the customer spoke. A silent call leaves the file alone. Only the last eight spoken turns are kept.",
    )

    add_heading(document, "7. local_call/evaluate.py")
    add_body(document, "evaluate_saved_call runs after the call is saved. It does not speak.")
    add_code(
        document,
        """
def evaluate_saved_call(record, runs_dir, facts, poster=None):
    measured = score_measured(record)
    judged = judge_call(record, facts, poster=poster)
    path = write_scorecard(record, measured, judged, runs_dir)
    return {"measured": measured, "judged": judged, "scorecard": path.name}
""",
    )
    add_body(
        document,
        "The measured checks always run. The judge runs when it is configured. write_scorecard records both, and one change, in one file.",
    )

    add_heading(document, "8. local_call/measured.py")
    add_body(document, "score_measured reads the saved turns. These checks do not call a language model.")
    add_code(
        document,
        """
def score_measured(record):
    turns = record.get("turns") or []
    return {
        "latency": latency_summary(turns),
        "repeated_questions": repeated_questions(turns),
        "last_answer_fit": last_answer_fit(turns),
        "stage_path": stage_path(turns),
        "premature_site_visits": premature_site_visits(turns),
        "missed_closes": missed_closes(turns),
        "missed_shares": missed_shares(turns),
        "extra_questions": extra_questions(turns),
        "repeated_configuration_prompts": repeated_configuration_prompts(turns),
    }
""",
    )
    add_table(
        document,
        ["Check", "What it records"],
        [
            ["latency", "Speech-to-text, the model, the voice, and the whole turn."],
            ["repeated_questions", "The same question asked again."],
            ["last_answer_fit", "Whether the reply stayed on the customer’s last point."],
            ["stage_path", "The stages the call passed through."],
            ["premature_site_visits", "A visit offered before the script allows it. One visit after a no to the previous topic is allowed, so this list is empty."],
            ["missed_closes", "A project no, a deferred visit, or a refusal of details still got another question."],
            ["missed_shares", "The customer agreed to the details, and the reply asked something else."],
            ["extra_questions", "A reply that contains more than one question mark."],
            ["repeated_configuration_prompts", "The configuration question asked again after the customer did not name a configuration."],
        ],
        [2.3, 4.4],
    )

    add_heading(document, "9. local_call/judge.py")
    add_body(document, "The judge scores a finished call. It is not on the speaking path.")
    add_code(
        document,
        """
JUDGE_MODEL = "claude-opus-5-5"

def judge_call(record, facts, poster=None):
    key, model = judge_credentials()
    if model == record.get("caller_model"):
        return {"status": "unavailable", "reason": "The judge model is the same as the caller."}
    if not key:
        return {"status": "unavailable", "reason": "The judge is not configured."}
    payload = {"model": model, "system": SYSTEM_PROMPT, "messages": [...]}
""",
    )
    add_body(
        document,
        "judge_call refuses to run when the judge is the same model as the caller, or when no key is configured. The payload sends the saved call and the project facts. The dots are the message body.",
    )

    add_heading(document, "10. local_call/scorecard.py")
    add_body(document, "write_scorecard writes one file for that call. A person revises the written script. The model weights are not changed.")
    add_code(
        document,
        """
def write_scorecard(record, measured, judged, runs_dir):
    path = runs_dir / f"{record.get('call_id')}_scorecard.md"
    path.write_text(render_scorecard(record, measured, judged), encoding="utf-8")
    return path
""",
    )
    add_body(
        document,
        "render_scorecard includes the measured result, the judge result, and one recommended change. The change comes from recommended_change, or from the judge when the measured checks name none.",
    )

    add_heading(document, "11. local_call/dashboard.py")
    add_body(document, "The dashboard counts every saved call, then opens one call.")
    add_code(
        document,
        """
def _metrics(records, sheet, folder, listed):
    for record in records:
        if _connected(record):
            connected += 1
        if _spoke(record):
            spoke += 1
        visit = _visit(record, row)
        if visit == "Clear yes":
            agreed += 1
        elif visit == "Clear no":
            declined += 1
        elif visit == "Will check and confirm later":
            later += 1
    return {
        "calls": total,
        "connected": connected,
        "spoke": spoke,
        "agreed": agreed,
        "declined": declined,
        "needs_time": later,
    }
""",
    )
    add_body(
        document,
        "_metrics counts dialled calls, connected calls, calls where the customer spoke, a clear yes, a clear no, and will check and confirm later. The visit rates use the calls where the customer spoke.",
    )
    add_code(
        document,
        """
def _reached_a_question(record, sheet_row):
    row = _merged_details(record, sheet_row)
    return any(_filled(row.get(field)) for field in _PROGRESSED)

def _sarvam_price(usage):
    voice_amount = _part_amount(...)
    speech_amount = _part_amount(...)
    translation_amount = _part_amount(...)
    model_amount = _model_amount(usage.get("language_model"))
    return price, round(sum(amounts), 2)

def load_call(runs_dir, call_id, sheet_path=None):
    path = (folder / f"{safe}.json").resolve()
    if path.parent != folder or not path.is_file():
        return None
""",
    )
    add_body(
        document,
        "_reached_a_question leaves a name-only call off the list. _sarvam_price adds Bulbul, Saaras, translation, and the language model. The price is Sarvam only. load_call opens one saved call and refuses an id that leaves the runs folder. The dots in _sarvam_price are the stored quantity and the rate for that part.",
    )

    add_heading(document, "12. local_call/calls.html")
    add_body(document, "This page draws the six counts and opens one call. The price note on the page is Sarvam only.")
    add_code(
        document,
        """
const TILES = [
  ["calls", "Dialled Calls", ""],
  ["connected", "Connected Calls", "of Dialled calls"],
  ["spoke", "Customers spoke", "of Connected Calls"],
  ["agreed", "Visit agreed", "of conversations"],
  ["declined", "Visit declined", "of conversations"],
  ["needs_time", "Needs time", "of conversations"]
];
note.textContent = "This price is for Sarvam only. Telephony cost will be added when the telephony company is connected.";
""",
    )
    add_body(
        document,
        "Each tile filters the list. A name-only call stays off that list because the dashboard marks it as not progressed. Selecting a row opens that call.",
    )

    add_heading(document, "13. local_call/phone.py")
    add_body(
        document,
        "PhoneSession is the Exotel door. It calls the same script. It is not the review call, and it is not a second agent.",
    )
    add_code(
        document,
        """
class PhoneSession:
    async def _start(self, message):
        import app_v3
        response = await app_v3.voice(self.dialed_number)
        if self.dialed_number:
            app_v3.conversation_memory["dialed_number"] = self.dialed_number
""",
    )
    add_body(
        document,
        "_start asks app_v3.voice for the greeting on the phone socket, using the number that was dialled. Later audio is turned into words and sent through the same handle_speech path.",
    )

    document.save(str(DOCX))
    print(DOCX)


if __name__ == "__main__":
    build()
