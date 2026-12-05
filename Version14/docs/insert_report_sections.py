"""Insert the evaluation and dashboard sections into the 4 December report.

Run from the repository root:

    venv\\Scripts\\python.exe Version14\\docs\\insert_report_sections.py
"""

from __future__ import annotations

import sys
from pathlib import Path

from docx import Document
from docx.shared import Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[2]
DOCS = Path(__file__).resolve().parent
sys.path.insert(0, str(DOCS))

import word_flow
from build_how_it_works import add_body, add_figure, add_heading, add_table
from word_flow import figure_caller, figure_dashboard, figure_score

DOCX = ROOT / "Version14" / "How_the_AI_Agent_Works_4Dec2026_A3.docx"


def _label(doc, text):
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(10)
    paragraph.paragraph_format.space_after = Pt(4)
    run = paragraph.add_run(text)
    run.font.name = "Calibri"
    run.bold = True
    run.font.size = Pt(12)
    run.font.color.rgb = RGBColor(27, 58, 75)
    return paragraph


def _fresh(doc, before):
    seen = {id(element) for element in before}
    return [element for element in doc.element.body if id(element) not in seen]


def _move_before(anchor, elements):
    for element in elements:
        anchor.addprevious(element)


def main():
    doc = Document(str(DOCX))
    judge = None
    target = None
    for paragraph in doc.paragraphs:
        text = paragraph.text.strip()
        if "claude-opus-5-5" in text and judge is None:
            judge = paragraph
        if text.startswith("5. What comes next"):
            target = paragraph
    if judge is None or target is None:
        raise SystemExit("Could not find the judge sentence or the closing heading.")

    clause = " Section 5 describes that scorecard."
    if "Section 5" not in judge.text:
        judge.runs[-1].text = judge.runs[-1].text.rstrip() + clause
    if target.text.strip().startswith("5."):
        target.runs[0].text = target.runs[0].text.replace("5.", "7.", 1)

    word_flow._DOC_ID = 100
    before = list(doc.element.body)
    add_heading(doc, "5. How a call is scored, and how the caller was chosen")
    add_figure(
        doc,
        figure_score(),
        "Figure 5. A finished local call is scored, then the script is revised. The slate box is the judge, and it never speaks.",
    )
    add_body(
        doc,
        "The scorecard also records when the call happened, the caller (sarvam-105b-conversations), the judge, and how many checks passed.",
    )
    _label(doc, "What the scorecard records")
    add_table(
        doc,
        ["Part", "What it records"],
        [
            ["Result", "The caller, the judge, and how many checks passed."],
            ["What to change", "One sentence."],
            ["Timing", "Speech to text, the model, the voice, and the whole turn."],
            [
                "Measured checks",
                "A repeated question. Whether the answer fitted. The path of the call. A visit offered too early. A second question in one reply. The configuration question asked again.",
            ],
        ],
        [1.7, 5.0],
    )
    _label(doc, "The twelve scores")
    add_table(
        doc,
        ["Check", "A pass means"],
        [
            ["The reply", "It addressed what the customer just said."],
            ["The next step", "It matched that reply."],
            ["Facts", "Sizes, price, place, and amenities match the card and the brochure."],
            ["Grounding", "The reply stays inside those facts."],
            ["Unsupported claims", "No invented offer, price, or size."],
            ["Context", "A stated choice is kept."],
            ["Stage", "The stage matches what the customer is doing."],
            ["Conversation", "One short reply, and one question."],
            ["Repeated question", "A question is not asked again after it was answered."],
            ["Site visit", "A visit is not offered while another question is open."],
            ["One question", "The reply does not ask two questions."],
            ["Configuration", "The configuration menu is not repeated after the customer left it open."],
        ],
        [1.8, 4.9],
    )
    add_body(
        doc,
        "On 23 September 2026 the same customer turns were given to four models. This was an offline comparison, not a phone call, and it is not a score of the script that speaks today. The comparison used 15 runs, 131 customer turns, 520 model-turn evaluations, and 149 software tests kept separate. In the controlled English run, 12 turns each, every model was fully grounded and made no unsupported claim.",
    )
    add_figure(
        doc,
        figure_caller(),
        "Figure 6. The same turns were given to four models. Sarvam is the caller.",
    )
    _label(doc, "Controlled English comparison, 23 September 2026")
    add_table(
        doc,
        ["Model", "Intent", "Action", "Factual", "Average time", "Language-model cost"],
        [
            ["Sarvam 105B", "100%", "89%", "90%", "8.46 seconds", "about ₹0.46 a call"],
            ["DeepSeek V4.1 Flash", "89%", "100%", "80%", "8.98 seconds", "about ₹0.50 a call"],
            ["Claude Sonnet 4.6", "100%", "100%", "90%", "12.80 seconds", "about ₹6.03 a call"],
            ["Claude Opus 4.8", "89%", "89%", "90%", "10.73 seconds", "about ₹13.70 a call"],
        ],
        [1.55, 0.7, 0.72, 0.75, 1.15, 1.83],
    )
    add_body(
        doc,
        "Across the wider evidence, Sarvam’s average model time was 4.06 seconds, against 5.44, 6.32, and 7.69 seconds. Those times and rupee figures are the language model only. They exclude hearing, voice, and a phone line.",
    )
    add_heading(doc, "6. The call dashboard")
    add_figure(
        doc,
        figure_dashboard(),
        "Figure 7. The dashboard goes from the counts, to the list, to one call.",
    )
    _label(doc, "Counts across the top")
    add_table(
        doc,
        ["Count", "Share of"],
        [
            ["Dialled calls", "All saved calls on the list."],
            ["Connected calls", "Of dialled calls."],
            ["Customers spoke", "Of connected calls."],
            ["Visit agreed", "Of conversations."],
            ["Visit declined", "Of conversations."],
            ["Needs time", "Of conversations."],
        ],
        [2.2, 4.5],
    )
    add_body(
        doc,
        "The agent’s speaking time, the customers’ speaking time, the average call, and the Sarvam amount sit under the counts. The amount is Sarvam only. A phone-line cost is added when a phone line is connected. A call that never got past the name is left off this list.",
    )
    _label(doc, "What one call shows")
    add_table(
        doc,
        ["Item", "What you see"],
        [
            ["Pace", "Hearing, the decision, and the first voice."],
            ["What was learned", "Language, part of Bengaluru, place, project, purpose, and configuration."],
            ["Visit", "The result, and the day and time when one was named."],
            ["Recording", "The recording when one was saved."],
            ["Transcript", "Each agent line marked as a written sentence or as written by Sarvam 105B."],
            ["Card", "The caller, the Sarvam amount, the response time, when the call happened, the project, and the visit result."],
        ],
        [1.7, 5.0],
    )
    _move_before(target._p, _fresh(doc, before))
    doc.save(str(DOCX))
    print(DOCX)


if __name__ == "__main__":
    main()
