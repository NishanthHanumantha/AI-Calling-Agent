"""Insert the follow-up section into a copy of the 10 December report.

The A7 file is left as it is. This does not rebuild the report.

    venv\\Scripts\\python.exe Version14\\docs\\insert_followup_section.py
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt

ROOT = Path(__file__).resolve().parents[2]
DOCS = Path(__file__).resolve().parent
SOURCE = ROOT / "Version14" / "Sobha_AI_Calling_Agent_Report_10Dec2026_A7.docx"
TARGET = ROOT / "Version14" / "Sobha_AI_Calling_Agent_Report_10Dec2026_A8.docx"
sys.path.insert(0, str(DOCS))

import word_flow
from build_how_it_works import add_body, add_figure, add_heading, add_table, page_break
from word_flow import figure_followup, figure_rag

LATER_CALL = (
    "A later call loads the saved card before the greeting. A yes skips every step already stored. "
    "A project that was only offered is offered again. An open project continues. Section 6 describes "
    "the follow-up. A booked visit or a clear no does not continue. Not ready, Will check and confirm "
    "later, or a clear yes without a date returns to that point."
)
VISIT_LABEL = "Visit: Clear yes, Clear no, Not ready, or Will check and confirm later"
VISIT_USE = (
    "Section 6. A booked visit or a clear no does not continue. Not ready, or will check and confirm "
    "later, returns to the visit. A clear yes without a date returns to the date."
)


def _fresh(doc, before):
    seen = {id(element) for element in before}
    return [element for element in doc.element.body if id(element) not in seen]


def _move_before(anchor, elements):
    for element in elements:
        anchor.addprevious(element)


def _set_run(run, text):
    run.text = text


def _heading(doc, text):
    paragraph = doc.add_heading(text, level=2)
    paragraph.paragraph_format.space_before = Pt(10)
    paragraph.paragraph_format.space_after = Pt(6)
    for run in paragraph.runs:
        run.font.name = "Calibri"
        run._element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
        run.font.size = Pt(16)
        run.bold = True
    return paragraph


def _renumber(doc):
    for paragraph in doc.paragraphs:
        text = paragraph.text.strip()
        if text.startswith("8. What comes next") and paragraph.runs:
            paragraph.runs[0].text = paragraph.runs[0].text.replace("8.", "9.", 1)
        elif text.startswith("7. The call dashboard") and paragraph.runs:
            paragraph.runs[0].text = paragraph.runs[0].text.replace("7.", "8.", 1)
        elif text.startswith("6. Evaluation") and paragraph.runs:
            paragraph.runs[0].text = paragraph.runs[0].text.replace("6.", "7.", 1)


def _align_section_five(doc):
    for paragraph in doc.paragraphs:
        if "A booked visit or a clear no is said once" in paragraph.text and paragraph.runs:
            _set_run(paragraph.runs[0], LATER_CALL)
            for run in paragraph.runs[1:]:
                run.text = ""
            return
    raise SystemExit("Could not find the later-call sentence.")


def _align_visit_row(doc):
    for table in doc.tables:
        for row in table.rows:
            label = row.cells[0].text.strip()
            if not label.startswith("Visit: Clear yes"):
                continue
            left = row.cells[0].paragraphs[0].runs
            right = row.cells[1].paragraphs[0].runs
            if not left or not right:
                raise SystemExit("The visit row has no text run.")
            _set_run(left[0], VISIT_LABEL)
            _set_run(right[0], VISIT_USE)
            return
    raise SystemExit("Could not find the visit memory row.")


def _mark_update_fields(doc):
    settings = doc.settings.element
    existing = settings.find(qn("w:updateFields"))
    if existing is None:
        existing = OxmlElement("w:updateFields")
        settings.append(existing)
    existing.set(qn("w:val"), "true")


def _section_five(doc):
    for paragraph in doc.paragraphs:
        if paragraph.text.strip().startswith("5. How a project"):
            return paragraph
    raise SystemExit("Could not find the project-choice heading.")


def add_rag_section(doc):
    """The brochure retrieval subsection, placed before section 5."""
    if any(paragraph.text.strip() == "How a brochure answer is retrieved" for paragraph in doc.paragraphs):
        return
    before = list(doc.element.body)
    page_break(doc)
    add_heading(doc, "How a brochure answer is retrieved", level=2)
    add_body(
        doc,
        "Price, location, and size are spoken from the project card. Those turns do not search a brochure. "
        "A project question the card does not answer is retrieved first, then Sarvam may write from the retrieved "
        "passages and the card. This step is retrieval-augmented generation. The search runs on this machine. "
        "There is no separate search service and no trained embedding.",
    )
    add_figure(
        doc,
        figure_rag(),
        "Figure 9. A brochure answer is retrieved before the model may speak. Click any box to edit it.",
    )
    add_body(
        doc,
        "Only the brochures of the projects in focus are searched. Each brochure is split into overlapping passages "
        "of about 900 characters. The customer’s words are extended with the project names, or with the topic, before "
        "the search. A word match counts 0.55, shared words count 0.25, and the question’s topic counts 0.20. "
        "Passages under 0.08 are dropped. At most four passages are kept, and the text is capped at 2,200 characters. "
        "SOBHA Townpark amenities stay on the written line. For every other project in focus, an amenity is spoken "
        "only when a passage supports it. Otherwise the line is “The amenity details are not confirmed,” and the model "
        "is not called. A remark the script does not own does not receive the brochure. That remains the second door "
        "above. The script checks the line before it is spoken.",
    )
    add_table(
        doc,
        ["Step", "What happens"],
        [
            [
                "Card fact",
                "Price, location, or size is spoken from the card. The brochure is not searched.",
            ],
            [
                "Brochures in focus",
                "Only the projects now in focus are searched.",
            ],
            [
                "Overlapping passages",
                "About 900 characters, with a short overlap. The customer’s words are extended with the project names, or with the topic.",
            ],
            [
                "The three weights",
                "A word match counts 0.55, shared words count 0.25, and the topic counts 0.20.",
            ],
            [
                "Four-passage cap",
                "Passages under 0.08 are dropped. At most four are kept, capped at 2,200 characters.",
            ],
            [
                "Sarvam",
                "Temperature 0.1, and at most 180 tokens. It may speak only from the passages and the card.",
            ],
            [
                "Unsupported amenity",
                "“The amenity details are not confirmed.” The model is not called. Townpark amenities stay written.",
            ],
            [
                "A remark outside the script",
                "The brochure is not given. This is the second door.",
            ],
        ],
        [2.15, 4.5],
    )
    _move_before(_section_five(doc)._p, _fresh(doc, before))


def _evaluation_heading(doc):
    for paragraph in doc.paragraphs:
        if paragraph.text.strip().startswith("6. Evaluation"):
            return paragraph
    raise SystemExit("Could not find the evaluation heading.")


def main():
    shutil.copy2(SOURCE, TARGET)
    doc = Document(str(TARGET))
    evaluation = _evaluation_heading(doc)
    _align_section_five(doc)
    _align_visit_row(doc)
    _renumber(doc)

    word_flow._DOC_ID = 210
    before = list(doc.element.body)
    page_break(doc)
    _heading(doc, "6. How a follow-up call continues")
    add_body(
        doc,
        "The first page starts a fresh call, so the caller hears today’s greeting. When the customer has spoken, "
        "the card is saved in that browser. A silent call leaves the earlier card alone. The follow-up page reads "
        "that card. It lists the name, how many calls are saved, the last call, the language, the part of Bengaluru, "
        "the location, the configuration, the purpose, the budget, the projects, the site visit, and a callback time "
        "when one was given.",
    )
    add_figure(
        doc,
        figure_followup(),
        "Figure 8. A follow-up continues at the first step the last call did not finish. Click any box to edit it.",
    )
    add_body(
        doc,
        "The continue button is hidden when the visit is finished. A clear yes with a day and a time closes with the "
        "visit already noted. A clear no does not lead to another call. The close is “I will have our sales advisor "
        "get in touch with you. Have a good day.” When the visit is still open, the button reads “Continue Second "
        "call as” the customer’s name, and later Third, Fourth, and so on. The opening is “Hi, this is Sobha Limited "
        "calling again,” with the name when it is known. A yes then continues at the first step the last call did "
        "not finish.",
    )
    add_body(
        doc,
        "That step may be the greeting, qualification, the project questions, or the visit. If the last call stopped "
        "at the greeting, the next call asks whether now is a good time, then the first question that is still open. "
        "If qualification is unfinished, it asks the next open point: part of Bengaluru, configuration, purpose, or "
        "place. A stored answer is not asked again. If a project is in focus, it continues with that project. A "
        "project that was only offered is offered again. A clear yes without a date asks whether now is a good time "
        "to fix the date and time. Not ready says that last time the projects were discussed, and a yes offers the "
        "visit again. Will check and confirm later returns to the visit. A later call to the same phone number uses "
        "this same opening. The review path is the follow-up page.",
    )
    add_table(
        doc,
        ["What was saved", "Follow-up page", "What the next call says"],
        [
            [
                "Clear yes, with a day and a time",
                "The button is hidden. The saved details stay visible.",
                "The visit is already noted, and the call closes.",
            ],
            [
                "Clear no",
                "The button is hidden. There is no follow-up call.",
                "Our sales advisor will get in touch. Have a good day.",
            ],
            [
                "Stopped at the greeting",
                "The continue button is shown.",
                "Ask if now is a good time, then the first question that is still open.",
            ],
            [
                "Qualification still open",
                "The continue button is shown.",
                "Ask the next open point: part of Bengaluru, configuration, purpose, or place.",
            ],
            [
                "A project in focus, or only offered",
                "The continue button is shown.",
                "Continue with that project, or offer the pending project again.",
            ],
            [
                "Clear yes, no day yet",
                "Continue Second call as the customer’s name.",
                "Last time you agreed to visit the project. Is now a good time to fix the date and time?",
            ],
            [
                "Not ready",
                "The continue button is shown.",
                "Last time we had discussed the projects. Is now a good time to continue? A yes offers the visit again.",
            ],
            [
                "Will check and confirm later",
                "The continue button is shown.",
                "Last time you wanted to check and confirm a visit. Is now a good time to continue? A yes offers the visit.",
            ],
        ],
        [2.05, 2.15, 2.45],
    )
    _move_before(evaluation._p, _fresh(doc, before))
    word_flow._DOC_ID = 220
    add_rag_section(doc)
    _mark_update_fields(doc)
    doc.save(str(TARGET))
    print(TARGET)


def insert_into_current():
    """Add the retrieval subsection to the current A8 file. Does not rebuild from A7."""
    doc = Document(str(TARGET))
    ids = []
    for element in doc.element.body.iter(qn("wp:docPr")):
        ids.append(int(element.get("id")))
    word_flow._DOC_ID = max(ids or [220])
    add_rag_section(doc)
    _mark_update_fields(doc)
    doc.save(str(TARGET))
    print(TARGET)


if __name__ == "__main__":
    main()
