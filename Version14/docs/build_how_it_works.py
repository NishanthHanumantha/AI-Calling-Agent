"""Build the Version 14 stakeholder report and its four flowcharts.

Run from the repository root:

    venv\\Scripts\\python.exe Version14\\docs\\build_how_it_works.py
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
OUT_DIR = Path(__file__).resolve().parent
DOCX = ROOT / "Version14" / "How_the_AI_Agent_Works_3Dec2026.docx"
sys.path.insert(0, str(OUT_DIR))

from word_flow import figure_model, figure_project, figure_script, figure_turn

def _set_run_font(run, name="Calibri", size=11, bold=False, italic=False, color=None):
    run.font.name = name
    run._element.rPr.rFonts.set(qn("w:eastAsia"), name)
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic
    if color:
        run.font.color.rgb = RGBColor(*color)


def _shade(cell, hex_color):
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), hex_color)
    shd.set(qn("w:val"), "clear")
    tc_pr.append(shd)


def _set_cell_border(cell):
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_borders = OxmlElement("w:tcBorders")
    for edge in ("top", "left", "bottom", "right"):
        element = OxmlElement(f"w:{edge}")
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), "4")
        element.set(qn("w:color"), "D9D3C8")
        tc_borders.append(element)
    tc_pr.append(tc_borders)


def _cell(cell, text, header=False):
    cell.text = ""
    p = cell.paragraphs[0]
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(2)
    run = p.add_run(text)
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
    for i, header in enumerate(headers):
        _cell(table.rows[0].cells[i], header, header=True)
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            cell = table.rows[r + 1].cells[c]
            _cell(cell, value)
            if r % 2 == 1:
                _shade(cell, "F7F5F1")
    for row in table.rows:
        for i, width in enumerate(widths):
            row.cells[i].width = Inches(width)
    doc.add_paragraph()
    return table


def add_body(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(8)
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.MULTIPLE
    p.paragraph_format.line_spacing = 1.08
    run = p.add_run(text)
    _set_run_font(run, size=11.5, color=(32, 36, 40))
    return p


def add_heading(doc, text, level=1):
    p = doc.add_heading(text, level=level)
    p.paragraph_format.space_before = Pt(16 if level == 1 else 10)
    p.paragraph_format.space_after = Pt(6)
    color = (27, 58, 75) if level == 1 else (31, 111, 120)
    size = 16 if level == 1 else 13
    for run in p.runs:
        _set_run_font(run, size=size, bold=True, color=color)
    return p


def add_figure(doc, flow, caption):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(2)
    run = p.add_run()
    run._r.append(flow.drawing())
    cap = doc.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap.paragraph_format.space_after = Pt(8)
    r = cap.add_run(caption)
    _set_run_font(r, size=10, italic=True, color=(70, 78, 92))


def page_break(doc):
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.space_after = Pt(0)
    run = paragraph.add_run()
    break_ = OxmlElement("w:br")
    break_.set(qn("w:type"), "page")
    run._r.append(break_)


def _footer(section):
    footer = section.footer
    footer.is_linked_to_previous = False
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    r = p.add_run("SOBHA Bengaluru AI Calling Agent  ·  Version 14  ·  3 December 2026  ·  ")
    _set_run_font(r, size=9, color=(90, 96, 102))
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run = p.add_run()
    _set_run_font(run, size=9, color=(90, 96, 102))
    run._r.append(fld_begin)
    run2 = p.add_run()
    _set_run_font(run2, size=9, color=(90, 96, 102))
    run2._r.append(instr)
    run3 = p.add_run()
    _set_run_font(run3, size=9, color=(90, 96, 102))
    run3._r.append(fld_end)


def build_doc():
    doc = Document()
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.left_margin = Cm(1.7)
    section.right_margin = Cm(1.7)
    section.top_margin = Cm(1.6)
    section.bottom_margin = Cm(1.6)
    _footer(section)

    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11.5)
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")

    title = doc.add_paragraph()
    title.paragraph_format.space_after = Pt(2)
    r = title.add_run("How the SOBHA Bengaluru AI calling agent works")
    _set_run_font(r, size=22, bold=True, color=(27, 58, 75))
    sub = doc.add_paragraph()
    sub.paragraph_format.space_after = Pt(10)
    r = sub.add_run("Version 14  ·  For stakeholders  ·  3 December 2026")
    _set_run_font(r, size=12, color=(31, 111, 120))

    add_body(
        doc,
        "This note explains the agent that calls about SOBHA residential projects in Bengaluru. "
        "The written script chooses every spoken sentence. Sarvam’s language model, sarvam-105b-conversations, "
        "writes a sentence only when the script has no line for that turn. The review today is a browser call. "
        "The boxes in the figures are Word shapes: click one to change its words or its colour. "
        "The slides and the code explanation will be prepared from this note.",
    )

    add_heading(doc, "1. What this agent does")
    add_body(
        doc,
        "The agent is an outbound assistant. It asks whether now is a good time, takes the customer’s name, "
        "and learns which part of Bengaluru they are considering, which home they want, whether the home is for "
        "their own use or an investment, and which place they have in mind. It then offers a project from the "
        "approved list, answers from that project’s facts, and offers one site visit.",
    )
    add_body(
        doc,
        "The opening line is fixed: “Hi, this is Sobha Limited calling. I’m getting in touch about our residential "
        "projects in Bengaluru. Is now a good time for a quick call?” A clear no ends the call. A request to wait "
        "holds it. The language model does not decide the order of these steps, and this system is not a trained "
        "or fine-tuned model. The script is the product. The model fills a gap.",
    )

    page_break(doc)
    add_heading(doc, "2. How a turn works, without a phone line")
    add_figure(
        doc,
        figure_turn(),
        "Figure 1. The agent starts the call, speaks the greeting, then hears, decides, and speaks. Click any box to edit it.",
    )
    page_break(doc)
    add_heading(doc, "3. How the script chooses the sentence")
    add_figure(
        doc,
        figure_script(),
        "Figure 2. The script speaks first. Facts are fetched only when the script has no line. Click any box to edit it.",
    )
    add_heading(doc, "How a turn is spoken", level=2)
    add_body(
        doc,
        "Figure 1 is the path that is built today. The agent starts the outbound call and speaks the greeting. "
        "The customer answers on the microphone. A short gate of 0.45 seconds treats that sound as speech. "
        "Sarvam Saaras, model saaras:v4, recovers the words. While the agent is asking for the name, Saaras transcribes "
        "and the language is set to English (en-IN). On every other turn Saaras uses translate mode. Until the customer "
        "names a language, the language sent with that request is unknown.",
    )
    add_body(
        doc,
        "The script then speaks, or Sarvam sarvam-105b-conversations writes one sentence. If the customer has named "
        "Hindi, Kannada, Tamil, Telugu, or Malayalam, Sarvam Translate (sarvam-translate:v1, formal, female) prepares "
        "the line and Bulbul speaks it. An English line is not translated. The voice is Sarvam Bulbul, model "
        "bulbul:v4-flash, speaker ishita_enhi_customer, pace 1.0. If Bulbul returns no audio, Microsoft Edge "
        "Neerja (en-IN-NeerjaNeural) speaks the English line.",
    )
    add_table(
        doc,
        ["Service", "Provider", "What it does", "What it leaves alone"],
        [
            [
                "Speech to text",
                "Sarvam Saaras v4",
                "Turns the customer’s voice into words after 0.45 seconds of speech.",
                "It does not choose the reply.",
            ],
            [
                "The script",
                "Our Python script",
                "Speaks the prepared sentence whenever it has one.",
                "It does not invent a project fact.",
            ],
            [
                "Language model",
                "Sarvam sarvam-105b-conversations",
                "Writes one spoken answer only when the script has no line.",
                "It does not run the call, and it cannot book a visit.",
            ],
            [
                "Translation",
                "Sarvam Translate v1",
                "Translates the chosen line into Hindi, Kannada, Tamil, Telugu, or Malayalam.",
                "An English line is not sent for translation.",
            ],
            [
                "Voice",
                "Sarvam Bulbul v4 Flash, speaker Ishita",
                "Speaks the line at an even pace.",
                "It does not write the line.",
            ],
            [
                "Backup voice",
                "Microsoft Edge Neerja, en-IN",
                "Speaks the English line if Bulbul returns no audio.",
                "It is not the usual voice.",
            ],
        ],
        [1.25, 1.55, 2.15, 1.7],
    )
    add_body(
        doc,
        "After the call, a separate judge may score the saved conversation. That judge is Anthropic Claude Opus "
        "(claude-opus-5-5). It never speaks on the call, so it is not part of Figure 1.",
    )

    add_heading(doc, "Sentences the script already has", level=2)
    add_body(
        doc,
        "The call has a fixed order. After the greeting, the name question is “Thanks for taking the call. May I have "
        "your name, please?” The part of the city is “Which part of Bengaluru are you considering — North, East, or South?” "
        "The configuration is “May I know which configuration you are interested in?” The purpose is “Are you looking at "
        "this for your own use, or as an investment?” A place can be given at any of these steps. The script then offers "
        "one project, answers questions, and offers one site visit.",
    )
    add_body(
        doc,
        "Figure 2 is the rule that keeps the model in its place. If the script owns the turn, it speaks the written line. "
        "It owns the catalog questions, a yes or no to the offered project, the purpose, and the price, location, and size "
        "on the project card. A floor-plan question uses the stored size and then says “Our sales advisor can share the "
        "floor plans.” Maintenance, parking, RERA, possession, approval, and the builder are not stored. The line is "
        "“That detail is not confirmed. Our sales advisor can share it.” A short reply the script does not recognise is "
        "asked again. None of these turns call the model.",
    )
    add_body(
        doc,
        "When the script has no line, it fetches facts before the model speaks. Each approved project has a card loaded "
        "from Brochure/Sobha_Functional_Projects_data.xlsx. The card carries the theme, the place, the part of Bengaluru, "
        "the size, the configuration, and the starting price. Brochure passages come only from the PDFs of the projects "
        "in focus. They are ranked on this machine: a word-vector match counts 0.55, shared words count 0.25, and the "
        "question’s topic counts 0.20. Passages scoring under 0.08 are dropped. At most four passages are kept, and the "
        "text is capped at 2,200 characters. There is no separate search service.",
    )
    add_table(
        doc,
        ["The situation", "What is spoken"],
        [
            ["The script already has the sentence", "That sentence. The model is not called."],
            ["Price, location, or size is on the project card", "The card’s line for that point."],
            ["The customer asks for a floor plan", "The stored size, then the sales advisor can share the floor plans."],
            [
                "Maintenance, parking, RERA, possession, approval, or the builder",
                "“That detail is not confirmed. Our sales advisor can share it.”",
            ],
            ["Amenities the brochure passage does not support", "“The amenity details are not confirmed.”"],
            ["A short reply that was not understood", "The same question again."],
            ["A clear no", "The call closes."],
            ["A request to wait", "The agent waits."],
            ["A missing fact inside a model answer", "The answer says the fact is not confirmed."],
        ],
        [3.3, 3.35],
    )

    page_break(doc)
    add_heading(doc, "4. When the language model is called")
    add_body(
        doc,
        "The model has two doors, and both are closed when the script has a line. Figure 3 shows them. "
        "The first door is a project question the card does not answer. Amenities use this door only when a brochure "
        "passage supports them. If it does not, the spoken line is “The amenity details are not confirmed,” and the "
        "model is not called. The second door is a remark the script does not own, such as a comment that is not a "
        "yes, a no, or the next catalog answer.",
    )
    add_figure(
        doc,
        figure_model(),
        "Figure 3. The two doors into the language model, and the checks that follow the answer.",
    )
    add_body(
        doc,
        "Through the first door the model is told to answer only the point the customer raised, using the project card "
        "and the brochure excerpts. It is told the stage of the call, any preference already stated, and the question "
        "the agent has just asked. On a later call it also receives a short “Previous call” note, so it does not ask "
        "again for a preference already stored. The reply is kept short: temperature 0.1, and at most 180 tokens. "
        "If the customer has not yet accepted a project, the focus is SOBHA Townpark. A project that was only offered "
        "is not sent as the focus.",
    )
    add_body(
        doc,
        "Through the second door the model sees the customer’s words and, on a later call, the same previous-call note. "
        "It does not see the brochure. The reply that remains may not ask a question, may not name a price, and may not "
        "name a project the customer has not selected. If the customer asks how the number was obtained and the model "
        "does not say, the script adds that this is not available.",
    )
    add_body(
        doc,
        "After either door, the script reads the answer before it is spoken. A sentence that invents a discount, a "
        "percent, an amenity, a floor plan, or a size is dropped or replaced. An empty or unsafe answer becomes a "
        "written fallback. If the cleaned answer repeats the previous line, the script asks the next question instead.",
    )
    add_table(
        doc,
        ["Guardrail", "What it prevents"],
        [
            [
                "Answer only the point asked, from the card and the brochure excerpts.",
                "A tour of facts the customer did not ask for.",
            ],
            [
                "If the fact is not in the supplied information, say it is not confirmed.",
                "A guessed date, approval, price, or specification.",
            ],
            [
                "Do not invent discounts, launch offers, cashback, free parking, free registration, special prices, appreciation, or a comparison with another builder.",
                "A commercial claim that is not in the approved material.",
            ],
            [
                "Speak a percent only when that percent is written in the supplied facts.",
                "An invented rate.",
            ],
            [
                "Drop an amenity, a floor plan, or a size that is not in the supplied facts.",
                "A facility or a square footage the brochure does not state.",
            ],
            [
                "The agent cannot book a site visit, and must not say that a visit is booked.",
                "A false confirmation.",
            ],
            [
                "Reply with only the words to be spoken. Do not mention brochures, documents, or AI.",
                "A written note, a list, or a remark about the system.",
            ],
            [
                "A remark outside the script is not given the brochure, and may not ask a question, name a price, or name an unselected project.",
                "The model steering the call.",
            ],
            [
                "An empty or unsafe reply is replaced by a written line. A repeated line gives way to the next question.",
                "Silence, or the same sentence twice.",
            ],
        ],
        [3.5, 3.15],
    )

    page_break(doc)
    add_heading(doc, "5. How a project is chosen")
    add_body(
        doc,
        "A project is offered only from the approved list, and only when it fits what the customer has already said. "
        "The match uses the part of Bengaluru (North, East, or South), the place, the bedroom count, and a budget "
        "ceiling when one was given. West is not a part. A misspelled catalog place is corrected to the catalog place "
        "before that filter runs. A customer who asks for a plot is not asked the bedroom question. Figure 4 shows the choice.",
    )
    add_figure(
        doc,
        figure_project(),
        "Figure 4. Approved projects are filtered by the stored preferences, then one offer is made.",
    )
    add_body(
        doc,
        "More than two matches, and no place yet, leads to a question about which of those places is closer. Those "
        "projects stay pending. Two matches are both named, with both starting prices, and the customer is asked which "
        "one to hear, or both. One match is offered with “Would you be interested to know about the project?” A yes "
        "includes “interested to know about it” and “sounds good.” That project becomes the active project and its "
        "brochure is opened. The next line invites anything else about the project. A separate question, such as "
        "amenities, is not treated as a yes, so the offer stays pending. If nothing fits, the nearest project is "
        "mentioned and the sales advisor can look further.",
    )
    add_body(
        doc,
        "A later phone call loads the saved card before the greeting. A yes skips every step already stored. A project "
        "that was only offered is offered again. An open project continues with “Would you like to know anything else "
        "about the project?” “Will check and confirm later” returns to “Would you like to schedule a site visit…”. "
        "A booked visit or a clear no is said once, and qualification does not start again.",
    )
    add_table(
        doc,
        ["What is remembered", "How the next call uses it"],
        [
            ["Name", "The agent does not ask for the name again."],
            ["Part of Bengaluru: North, East, or South", "The search stays in that part."],
            ["Place", "The search stays at that place."],
            ["Bedrooms and configuration, such as 3 BHK", "Homes that do not fit are left out."],
            ["Purpose: own use, stored as live, or investment", "It is kept, and it is not asked again."],
            ["Active projects", "The call continues with that project."],
            ["Pending projects", "A project that was only offered is offered again."],
            [
                "Visit: Clear yes, Clear no, or Will check and confirm later",
                "A booked visit or a clear no is said once. A deferred visit returns to the visit question.",
            ],
            ["Callback time", "The agent can refer to when the customer asked to be called."],
        ],
        [3.15, 3.5],
    )

    add_heading(doc, "6. What comes next")
    add_body(
        doc,
        "The review call remains the browser. A phone line can be connected later to this same script, rather than "
        "to a second agent. A slide deck and a code explanation will be prepared from this document. "
        "Offline tests lock the rule that the script speaks first.",
    )

    core = doc.core_properties
    core.title = "How the SOBHA Bengaluru AI calling agent works"
    core.subject = "Version 14 stakeholder report, 3 December 2026"
    core.category = "Stakeholder report"
    doc.save(DOCX)
    return DOCX


def main():
    path = build_doc()
    print(path)


if __name__ == "__main__":
    main()
