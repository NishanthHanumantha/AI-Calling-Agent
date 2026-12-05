"""Build the 5 December code guide for the Version 14 calling agent.

Run from the repository root:

    venv\\Scripts\\python.exe Version14\\docs\\build_code_guide.py
"""

from __future__ import annotations

import sys
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[2]
DOCS = Path(__file__).resolve().parent
DOCX = ROOT / "Version14" / "SOBHA_AI_Calling_Agent_Code_Guide_5Dec2026.docx"
sys.path.insert(0, str(DOCS))

import word_flow
from word_flow import Flow, inches


def _set_run_font(run, name="Calibri", size=11, bold=False, italic=False, color=None):
    run.font.name = name
    run._element.rPr.rFonts.set(qn("w:eastAsia"), name)
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic
    if color:
        run.font.color.rgb = RGBColor(*color)


def _shade(cell, hex_color):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), hex_color)
    shd.set(qn("w:val"), "clear")
    tc_pr.append(shd)


def _set_cell_border(cell):
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = OxmlElement("w:tcBorders")
    for edge in ("top", "left", "bottom", "right"):
        element = OxmlElement(f"w:{edge}")
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), "4")
        element.set(qn("w:color"), "D9D3C8")
        borders.append(element)
    tc_pr.append(borders)


def _cell(cell, text, header=False):
    cell.text = ""
    paragraph = cell.paragraphs[0]
    paragraph.paragraph_format.space_before = Pt(2)
    paragraph.paragraph_format.space_after = Pt(2)
    run = paragraph.add_run(text)
    if header:
        _set_run_font(run, size=10.5, bold=True, color=(255, 255, 255))
        _shade(cell, "1B3A4B")
    else:
        _set_run_font(run, size=10.5, color=(32, 36, 40))
    _set_cell_border(cell)
    cell.vertical_alignment = 1


def add_table(doc, headers, rows, widths):
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.autofit = False
    table.allow_autofit = False
    for index, header in enumerate(headers):
        _cell(table.rows[0].cells[index], header, header=True)
    for row_index, row in enumerate(rows):
        for column, value in enumerate(row):
            cell = table.rows[row_index + 1].cells[column]
            _cell(cell, value)
            if row_index % 2 == 1:
                _shade(cell, "F7F5F1")
    for row in table.rows:
        for index, width in enumerate(widths):
            row.cells[index].width = Inches(width)
    doc.add_paragraph()
    return table


def add_body(doc, text):
    paragraph = doc.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    paragraph.paragraph_format.space_after = Pt(8)
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.line_spacing_rule = WD_LINE_SPACING.MULTIPLE
    paragraph.paragraph_format.line_spacing = 1.08
    run = paragraph.add_run(text)
    _set_run_font(run, size=11.5, color=(32, 36, 40))
    return paragraph


def add_heading(doc, text, level=1):
    paragraph = doc.add_heading(text, level=level)
    paragraph.paragraph_format.space_before = Pt(16 if level == 1 else 10)
    paragraph.paragraph_format.space_after = Pt(6)
    color = (27, 58, 75) if level == 1 else (31, 111, 120)
    size = 16 if level == 1 else 13
    for run in paragraph.runs:
        _set_run_font(run, size=size, bold=True, color=color)
    return paragraph


def add_code(doc, text):
    """A short block from app_v3.py. Left aligned, so the lines stay readable."""
    for line in text.strip("\n").splitlines():
        paragraph = doc.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
        paragraph.paragraph_format.space_before = Pt(0)
        paragraph.paragraph_format.space_after = Pt(0)
        paragraph.paragraph_format.line_spacing = 1.0
        run = paragraph.add_run(line if line else " ")
        _set_run_font(run, name="Consolas", size=9, color=(32, 36, 40))
        props = paragraph._p.get_or_add_pPr()
        shade = OxmlElement("w:shd")
        shade.set(qn("w:val"), "clear")
        shade.set(qn("w:fill"), "F4F1EA")
        props.append(shade)
    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_before = Pt(2)
    spacer.paragraph_format.space_after = Pt(6)


def add_figure(doc, flow, caption):
    paragraph = doc.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.space_before = Pt(4)
    paragraph.paragraph_format.space_after = Pt(2)
    run = paragraph.add_run()
    run._r.append(flow.drawing())
    caption_paragraph = doc.add_paragraph()
    caption_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption_paragraph.paragraph_format.space_after = Pt(8)
    caption_run = caption_paragraph.add_run(caption)
    _set_run_font(caption_run, size=10, italic=True, color=(70, 78, 92))


def _footer(section):
    footer = section.footer
    footer.is_linked_to_previous = False
    paragraph = footer.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
    lead = paragraph.add_run("SOBHA Bengaluru AI Calling Agent  ·  Code guide  ·  5 December 2026  ·  ")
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


def _elbow(flow, source_x):
    top = flow.y
    bend = top + inches(0.22)
    flow.line(source_x, top, source_x, bend, arrow=False)
    flow.line(source_x, bend, flow.w // 2, bend, arrow=False)
    flow.y = bend


def figure_stages():
    flow = Flow("Figure 1", width=6.7)
    flow.full("navy", "Greeting. Is now a good time for a quick call?", pt=12, bold=True)
    flow.down(0.12)
    greeting = flow.fork(
        [
            ("green", "The name is asked. qualify", "Yes"),
            ("cream", "Sure, I will wait", "Hold"),
            ("navy", "A time is confirmed", "Call back"),
            ("navy", "The call closes", "No"),
        ]
    )
    _elbow(flow, greeting[0])
    flow.full("teal", "qualify. Area, configuration, purpose, and place, then a shortlist.", pt=12, bold=True)
    flow.down(0.16)
    flow.full("teal", "answer_faq. Facts about the projects now in focus.", pt=12, bold=True)
    flow.down(0.12)
    after = flow.fork(
        [
            ("navy", "Not interested, or needs time. closed. No visit.", "No visit"),
            ("cream", "propose_slot. The visit is offered once.", "Offer"),
        ]
    )
    _elbow(flow, after[1])
    visit = flow.fork(
        [
            ("green", "visit_when. What date and time would suit you?", "Yes"),
            ("navy", "Clear no. No date is asked.", "No"),
            ("cream", "Will check and confirm later.", "Later"),
            ("teal", "Back to answer_faq.", "A question"),
        ]
    )
    top = flow.y
    join = top + inches(0.22)
    for center in visit[:3]:
        flow.line(center, top, center, join, arrow=False)
    flow.line(visit[0], join, visit[2], join, arrow=False)
    middle = (visit[0] + visit[2]) // 2
    drop = join + inches(0.18)
    flow.line(middle, join, middle, drop, arrow=False)
    flow.line(middle, drop, flow.w // 2, drop, arrow=False)
    flow.line(flow.w // 2, drop, flow.w // 2, drop + inches(0.16))
    flow.y = drop + inches(0.16)
    flow.full("navy", "closed. The sales advisor follows up. The visit is not booked.", pt=12, bold=True)
    return flow


def figure_turn():
    flow = Flow("Figure 2", width=6.7)
    flow.full("navy", "The browser keeps one clip after the speech has lasted long enough.", pt=12, bold=True)
    flow.down(0.16)
    flow.full("blue", "transcribe_clip sends the clip to Saaras.", pt=12, bold=True)
    flow.down(0.16)
    flow.full("teal", "handle_speech chooses the sentence.", pt=12, bold=True)
    flow.down(0.16)
    flow.full("slate", "Bulbul speaks it. Neerja speaks only when Bulbul returns no audio.", pt=12, bold=True)
    return flow


def figure_sentence():
    flow = Flow("Figure 3", width=6.7)
    flow.full("cream", "Does the script already have a written line for this turn?", pt=12)
    flow.down(0.12)
    flow.fork(
        [
            ("green", "Speak that line. The model is not called.", "Yes"),
            ("rose", "generate_response, or unmatched_model_answer.", "No line"),
        ]
    )
    return flow


def figure_project():
    flow = Flow("Figure 4", width=6.7)
    flow.full("blue", "The part, place, configuration, purpose, and budget are stored.", pt=12, bold=True)
    flow.down(0.16)
    flow.full("teal", "matching_projects keeps the approved projects that fit.", pt=12, bold=True)
    flow.down(0.16)
    flow.full("navy", "One offer is spoken. card() is the fact string that may be spoken.", pt=12, bold=True)
    return flow


def figure_score():
    flow = Flow("Figure 5", width=6.7)
    flow.across(
        [
            ("navy", "The finished call is saved."),
            ("blue", "score_measured always runs."),
            ("slate", "judge_call runs only when a judge is configured."),
            ("cream", "write_scorecard names one change."),
            ("navy", "A person revises the script. The weights stay as they are."),
        ],
        pt=10,
    )
    return flow


def figure_dashboard():
    flow = Flow("Figure 6", width=6.7)
    flow.across(
        [
            ("navy", "Six counts. _metrics"),
            ("cream", "The list. Name-only calls stay off it."),
            ("navy", "One call. load_call"),
        ],
        pt=12,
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
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")

    title = document.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_after = Pt(2)
    title_run = title.add_run("Sobha AI calling agent")
    _set_run_font(title_run, size=26, bold=True, color=(27, 58, 75))
    subtitle = document.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.paragraph_format.space_after = Pt(12)
    subtitle_run = subtitle.add_run("Code guide  ·  5 December 2026")
    _set_run_font(subtitle_run, size=14, color=(31, 111, 120))

    add_heading(document, "1. What this guide explains")
    add_body(
        document,
        "This guide names the file and the function behind each important idea in the 5 December report. "
        "The report says what the agent does. This guide says where that behaviour lives in Version 14.",
    )
    add_body(
        document,
        "Version 14 is the development copy. It listens on 127.0.0.1 port 8021. Versions 3 through 13 stay frozen. "
        "The review call is the browser page. A phone line can be connected later to this same script. "
        "The blocks below are the parts of app_v3.py that decide what is spoken. Each block is the real code, shortened only where a later check repeats the same idea.",
    )

    add_heading(document, "2. The files")
    add_body(
        document,
        "A call crosses a few files. The conversation itself is in one place. Hearing, speech, memory, scoring, "
        "and the dashboard sit beside it.",
    )
    add_table(
        document,
        ["File", "What it carries"],
        [
            ["Version14/app_v3.py", "The stages, the written lines, and the two calls to the language model."],
            ["local_call/index.html", "The microphone. It decides when a clip is long enough to send."],
            ["local_call/server.py", "The page on port 8021. Saaras, Bulbul, and the backup voice."],
            ["local_call/projects.py", "The approved projects, the match, and the fact card."],
            ["local_call/customer_memory.py", "The card kept for the same number on a later call."],
            ["local_call/evaluate.py", "One saved call: the measured checks, then the judge, then the scorecard."],
            ["local_call/measured.py", "The checks that always run, with no language model."],
            ["local_call/judge.py", "The judge. It scores a finished call and never speaks."],
            ["local_call/scorecard.py", "The written scorecard for that call."],
            ["local_call/dashboard.py", "The six counts, the list, and one open call."],
            ["local_call/calls.html", "The page that shows those counts."],
            ["local_call/phone.py", "The phone door. It is not the review call."],
        ],
        [2.5, 4.2],
    )

    add_heading(document, "3. The stages, in code")
    add_body(
        document,
        "handle_speech is the router. The stage names in the boxes are the values stored on the call. "
        "A yes at the greeting asks for the name and moves to qualify. A hold says it will wait, then continues "
        "the same question. A callback confirms a time and closes. A clear no at the greeting closes with a polite goodbye.",
    )
    add_figure(
        document,
        figure_stages(),
        "Figure 1. The report’s path, with the code stage on the step that owns it. A question during the visit returns to answer_faq.",
    )
    add_body(
        document,
        "Not interested, or a need for time, closes the call and does not offer a visit. The visit is offered once. "
        "A yes asks one question, VISIT_WHEN_QUESTION, and the day and time are kept. A no is stored as Clear no. "
        "“I will let you know later” is stored as Will check and confirm later. Neither of those asks for a date. "
        "A yes, a no, and a later all end on ADVISOR_CLOSE. The agent does not book the visit.",
    )
    add_table(
        document,
        ["Report step", "Code stage", "Function"],
        [
            ["Greeting", "greeting", "begin_call and opening_line"],
            ["Yes, then the name", "qualify", "The name question, then _next_catalog_question"],
            ["Hold", "The same stage", "hold_twiml"],
            ["Call back", "closed", "ask_or_confirm_callback"],
            ["A short no at the greeting", "closed", "A polite goodbye. “Not interested” uses the advisor line"],
            ["Not interested, or needs time", "closed", "advisor_followup_twiml or time_to_decide_twiml"],
            ["The visit, offered once", "propose_slot", "offer_the_visit_once"],
            ["Yes to the visit", "visit_when", "ask_for_the_visit_time"],
            ["No, or later", "closed", "_remember_visit, then advisor_followup_twiml"],
            ["Another project question", "answer_faq", "answer_faq_and_prompt"],
            ["The sales advisor", "closed", "ADVISOR_CLOSE, or visit_close_line after a yes"],
        ],
        [2.15, 1.35, 3.2],
    )
    add_heading(document, "What every turn does first", level=2)
    add_body(
        document,
        "handle_speech reads the customer’s words, corrects common hearing slips, and records a named language. "
        "Two replies are settled before the stage is considered. A fact the card does not store is answered at once. "
        "Once a visit has been offered, “I will let you know later” is stored and the call closes. No date is asked.",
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
    add_heading(document, "The greeting branch", level=2)
    add_body(
        document,
        "The greeting checks run in this order. A callback is confirmed and the call closes. A yes, or a named project, "
        "moves the stage to qualify and asks for the name. A hold waits. A short no closes with a polite goodbye. "
        "“Not interested” is treated as declining the project, so that reply uses the sales-advisor line instead.",
    )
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
    add_heading(document, "The visit branch", level=2)
    add_body(
        document,
        "offer_the_visit_once speaks the visit question a single time and sets the stage to propose_slot. "
        "On that stage, polite_stop runs first. A clear no stores Clear no and closes. A later answer was already "
        "closed by the check at the start of the turn. A clear yes then stores Clear yes and asks VISIT_WHEN_QUESTION. "
        "The day and time are kept, and visit_close_line names the project for the sales advisor. The agent does not book the visit.",
    )
    add_code(
        document,
        """
def offer_the_visit_once():
    if conversation_memory.get("visit_offered"):
        return advisor_followup_twiml()
    conversation_memory["visit_offered"] = True
    conversation_memory["stage"] = "propose_slot"
    return Response(content=propose_slot_twiml(), ...)

# Inside propose_slot, after polite_stop:
if accepts_the_offered_visit(user_text) or (
    is_positive(user_text) and last_question_is_visit()
):
    _remember_visit(user_text, "Clear yes")
    return ask_for_the_visit_time()
""",
    )
    add_body(
        document,
        "polite_stop is what a no reaches. On a visit stage it stores the outcome and closes. A later answer is stored again here if it was not already caught at the start of the turn.",
    )
    add_code(
        document,
        """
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

    add_heading(document, "4. One turn")
    add_body(
        document,
        "The browser does not turn the voice into words. It waits until the speech is long enough, then sends one clip. "
        "On the greeting, and when the customer speaks over the agent, that wait is 0.45 seconds. On an ordinary turn it is 0.25 seconds. "
        "About 1.6 seconds of quiet ends the clip. transcribe_clip sends that clip to Sarvam Saaras, model saaras:v4.",
    )
    add_figure(
        document,
        figure_turn(),
        "Figure 2. One browser turn. The script chooses the sentence. The voice only speaks it.",
    )
    add_body(
        document,
        "While the agent is asking for the name, Saaras transcribes and the language is en-IN. On every other turn Saaras translates. "
        "Until the customer names a language, stt_language_code sends unknown. A named language stays for the rest of the call. "
        "Bulbul is bulbul:v4-flash, and the speaker is Ishita. neerja_audio uses en-IN-NeerjaNeural only when Bulbul returns no audio.",
    )
    add_table(
        document,
        ["Service", "Provider", "Function"],
        [
            ["Hearing", "The browser page", "The speech gate in index.html"],
            ["Transcription", "Sarvam Saaras, saaras:v4", "transcribe_clip"],
            ["The sentence", "The written script", "handle_speech"],
            ["Voice", "Bulbul, then Neerja if needed", "open_bulbul_stream, then neerja_audio"],
        ],
        [1.5, 2.5, 2.7],
    )

    add_heading(document, "5. How a sentence is chosen")
    add_body(
        document,
        "Every stage asks the same question first. If a written line already fits what the customer said, that line is spoken "
        "and the model is not called. The catalog questions, a hold, a callback, a purpose, and the one visit offer are written lines.",
    )
    add_figure(
        document,
        figure_sentence(),
        "Figure 3. A written line is spoken as it stands. The model is used only when the script has no line.",
    )
    add_table(
        document,
        ["The situation", "Function", "What is spoken"],
        [
            ["The part, configuration, or purpose is still open", "_next_catalog_question", "The next catalog question"],
            ["The customer asks the agent to wait", "hold_twiml", "Sure, I will wait."],
            ["The customer asks for a callback", "ask_or_confirm_callback", "The time is confirmed, and the call closes"],
            ["The questions are finished", "offer_the_visit_once", "The visit question, once"],
            ["No written line fits", "generate_response or unmatched_model_answer", "One sentence from Sarvam"],
        ],
        [2.5, 2.15, 2.05],
    )
    add_heading(document, "The catalog questions", level=2)
    add_body(
        document,
        "_next_catalog_question asks at most one question, in this order: the part of Bengaluru, then the configuration, then the purpose. "
        "A place already named, or a project already in focus, skips the part question. _ask_configuration is the whole bedroom rule. "
        "A plot, or a list that contains only plots, skips that question.",
    )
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
    ceiling = conversation_memory.get("price_ceiling")
    if ceiling is not None and conversation_memory.get("price_strict") and ceiling <= 1:
        return False
    return True
""",
    )

    add_heading(document, "6. The two model doors")
    add_body(
        document,
        "Both doors use sarvam-105b-conversations, at temperature 0.1. generate_response answers a project question the card "
        "does not already answer, and it may use up to 180 tokens. unmatched_model_answer covers a turn the script does not recognise, "
        "and it may use up to 120 tokens. The script reads the answer before it is spoken.",
    )
    add_table(
        document,
        ["Check", "Function", "What it prevents"],
        [
            ["One question", "limit_to_one_question", "A reply that asks two questions"],
            ["No invented offer", "contains_invented_commercial_claim", "A discount, a price, or a possession date that was not supplied"],
            ["A short reply", "fit_spoken_length", "A reply that is too long to speak"],
            ["A card gap", "unstored_detail_line", "Maintenance, parking, RERA, possession, approval, or the builder"],
            ["An amenity not in the passage", "drop_unsupported_amenity_claims", "A facility the brochure passage does not state"],
        ],
        [1.7, 2.55, 2.45],
    )
    add_heading(document, "What generate_response sends", level=2)
    add_body(
        document,
        "generate_response builds one request. The system words tell Sarvam to answer only the customer’s point, to ask at most one question, "
        "and not to book a visit. The user words carry the stage, the known preferences, the last question, the project card, and the brochure excerpts. "
        "MODEL is sarvam-105b-conversations.",
    )
    add_code(
        document,
        """
payload = {
    "model": MODEL,
    "messages": [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ],
    "temperature": 0.1,
    "max_tokens": 180,
}
response = requests.post(SARVAM_URL, headers=headers, json=payload, timeout=20)
""",
    )
    add_heading(document, "What happens to the answer", level=2)
    add_body(
        document,
        "The reply is cleaned before it is spoken. An empty reply, a reply cut off for length, or an invented discount falls back to a written line. "
        "An amenity answer is kept only when it is in the brochure passage or on the card. The last two checks leave one question and fit the line to a spoken length.",
    )
    add_code(
        document,
        """
cleaned_answer = clean_response(raw_answer)
if (
    not cleaned_answer
    or finish_reason == "length"
    or contains_invented_commercial_claim(cleaned_answer, combined_context)
):
    return safe_spoken_fallback(user_query, intent)

if intent == "amenities" and _amenities_come_from_brochure():
    spoken = drop_unsupported_amenity_claims(spoken, f"{brochure_context}\\n{cards}")
    spoken = _amenity_facts_only(spoken) or AMENITY_NOT_CONFIRMED
spoken = limit_to_one_question(spoken) if spoken else ""
spoken = fit_spoken_length(spoken) if spoken else ""
return spoken or move_on_line()
""",
    )
    add_heading(document, "The unmatched door", level=2)
    add_body(
        document,
        "unmatched_model_answer is the second door. It may use 120 tokens. It is told not to ask a question, not to name a price, and not to name a project "
        "that is not already selected. _limit_unmatched_answer drops any sentence that breaks those rules.",
    )
    add_code(
        document,
        """
payload = {
    "model": MODEL,
    "messages": [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": f"{_previous_call_block()}Customer said: {user_text}"},
    ],
    "temperature": 0.1,
    "max_tokens": 120,
}
# Then each sentence is dropped when it asks a question, names a price,
# or names a project that is not already selected.
""",
    )

    add_heading(document, "7. How a project is chosen")
    add_body(
        document,
        "A project is offered only from the approved list, and only when it fits what the customer has already said. "
        "matching_projects filters by part, place, bedrooms, and budget. suggestion speaks one offer. card() is the fact string "
        "the caller may use and the scorecard may check.",
    )
    add_figure(
        document,
        figure_project(),
        "Figure 4. Stored preferences narrow the approved list. One offer is made, and card() holds the facts.",
    )
    add_body(
        document,
        "West is not a part of the city. _names_west_bengaluru leads to the spoken line that there is no West Bengaluru project. "
        "A plot skips the bedroom question: _ask_configuration returns no question when wants_a_plot is set, or when the only matches are plots.",
    )
    add_body(
        document,
        "The same phone number brings the card back on a later call. opening_line uses what was stored, and _resume_line does not ask a step that is already known.",
    )
    add_table(
        document,
        ["What is saved", "How the next call uses it"],
        [
            ["Name, part, place, purpose, configuration", "opening_line continues from those facts and does not ask them again"],
            ["The project in focus", "_resume_line continues with that project"],
            ["Clear yes", "The visit is already noted, and the call can close"],
            ["Clear no", "The earlier no is respected, and the call can close"],
            ["Will check and confirm later", "The visit question is offered again"],
        ],
        [2.7, 4.0],
    )
    add_heading(document, "A later call", level=2)
    add_body(
        document,
        "opening_line is the first sentence of a returning call. A stored visit decides it. A clear yes says the visit is already noted. "
        "A clear no leaves the earlier decision. A deferred visit says that the customer wanted to confirm it. _resume_line, after a yes to continue, "
        "closes a call that already has a clear yes or a clear no, and offers the visit question again when the stored outcome is will check and confirm later.",
    )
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

    add_heading(document, "8. How a call is scored")
    add_body(
        document,
        "evaluate_saved_call runs after the call is saved. score_measured always runs. judge_call runs only when a judge is configured. "
        "The judge is claude-opus-5-5. It scores the saved call and never speaks on it. write_scorecard records the result and one change. "
        "A person revises the written script. The model weights are not fine-tuned.",
    )
    add_figure(
        document,
        figure_score(),
        "Figure 5. A finished call is measured, then judged when a judge is configured. The slate box never speaks.",
    )
    add_body(
        document,
        "The choice of caller is a different fact. On 23 September 2026 the same turns were given to four models, and Sarvam was kept "
        "because the response was the shortest and the language-model cost was the lowest. That comparison is not a function that runs on today’s call. "
        "The report holds the comparison table.",
    )

    add_heading(document, "9. The dashboard")
    add_body(
        document,
        "_metrics counts every saved call. The six counts are the calls, the connected calls, the calls where the customer spoke, "
        "a clear yes, a clear no, and will check and confirm later. The visit counts are taken from the calls where the customer spoke. "
        "_reached_a_question leaves a name-only call off the list. _sarvam_price is the Sarvam cost only.",
    )
    add_figure(
        document,
        figure_dashboard(),
        "Figure 6. The counts, then the list, then one call.",
    )
    add_table(
        document,
        ["Count", "Function"],
        [
            ["Dialled calls", "_metrics, from the saved records"],
            ["Connected calls", "_connected"],
            ["Customers spoke", "_spoke"],
            ["Visit agreed", "A stored visit of Clear yes"],
            ["Visit declined", "A stored visit of Clear no"],
            ["Needs time", "A stored visit of Will check and confirm later"],
            ["One open call", "load_call"],
        ],
        [2.3, 4.4],
    )

    add_heading(document, "10. The tests, and telephony")
    add_body(
        document,
        "The tests live in Version14/tests. They run from the Version 14 folder with the repository virtual environment. "
        "They mock the caller, Saaras, and Bulbul, and they check the sentence the script chooses.",
    )
    add_table(
        document,
        ["Test file", "What it locks"],
        [
            ["test_human_like_v1.py", "Whole dialogues, including a brochure amenity and Townpark staying on its written fact"],
            ["test_alternate_customer_paths.py", "A callback, a visit no, West Bengaluru, and a plot"],
            ["test_customer_memory.py", "The same number continues from the saved card"],
            ["test_model_gate.py", "A catalog line stays written. Anything else may call the model"],
            ["test_call_dashboard.py", "The six counts, and a name-only call left off the list"],
            ["test_local_call_evaluator.py", "The measured checks, the judge, and the scorecard"],
        ],
        [2.45, 4.25],
    )
    add_body(
        document,
        "The review call remains the browser. phone.py can carry this same script later. It is not a second agent, and it is not the path in the report’s main figures.",
    )

    document.save(str(DOCX))
    print(DOCX)


if __name__ == "__main__":
    build()
