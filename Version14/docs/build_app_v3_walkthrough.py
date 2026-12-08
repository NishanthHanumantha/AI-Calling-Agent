"""Build the 8 December walkthrough of Version14/app_v3.py.

Run from the repository root:

    venv\\Scripts\\python.exe Version14\\docs\\build_app_v3_walkthrough.py

The 5 December report, the concept guide, and the file guide are left unchanged.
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
DOCX = ROOT / "Version14" / "SOBHA_AI_Calling_Agent_app_v3_Walkthrough_8Dec2026.docx"
sys.path.insert(0, str(DOCS))

from build_code_guide import add_body, add_code, add_heading, add_table, _set_run_font


def _footer(section):
    footer = section.footer
    footer.is_linked_to_previous = False
    paragraph = footer.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
    lead = paragraph.add_run(
        "SOBHA Bengaluru AI Calling Agent  ·  app_v3.py walkthrough  ·  8 December 2026  ·  "
    )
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


def build():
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
    subtitle_run = subtitle.add_run("app_v3.py walkthrough  ·  8 December 2026")
    _set_run_font(subtitle_run, size=14, color=(31, 111, 120))

    add_heading(document, "1. What this report is")
    add_body(
        document,
        "Version14/app_v3.py is the brain of one call. The first part loads tools and facts. "
        "The rest decides what the agent says. This report starts at the top of the file and then names the later sections.",
    )

    add_heading(document, "2. Lines 1–20. The tools")
    add_body(
        document,
        "These lines bring in the libraries the file uses. app = FastAPI() is the small web app. "
        "The review page does not talk to it directly. The local server calls voice() and handle_speech() inside this file.",
    )
    add_code(
        document,
        """
import os
import re
import math
import html
import traceback
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import fitz
import requests
from dotenv import load_dotenv
from collections import Counter
from fastapi import FastAPI, Form, Request
from fastapi.responses import Response
from local_call import projects as catalog
""",
    )
    add_table(
        document,
        ["Lines", "What they are for"],
        [
            ["os", "Read the Sarvam key from the environment and find the brochure file."],
            ["re", "Match customer words such as yes, 3 BHK, Friday, and Banashankari."],
            ["math and Counter", "Score which brochure paragraph best matches a question."],
            ["html", "Make speech hints safe to put inside the call markup."],
            ["traceback", "Print an error instead of killing the call."],
            ["datetime and ZoneInfo", "Turn “this Friday” into a real date in India."],
            ["fitz", "Open the Townpark brochure PDF."],
            ["requests", "Call the Sarvam language model."],
            ["load_dotenv()", "Load .env before the key is read."],
            ["FastAPI", "The web app that receives the start of a call and each customer reply."],
            ["catalog", "The Bengaluru project list in local_call/projects.py."],
        ],
        [1.7, 5.0],
    )

    add_heading(document, "3. Lines 22–54. CONFIG")
    add_body(document, "These are the fixed settings for the call.")
    add_body(
        document,
        "Sarvam. SARVAM_API_KEY comes from .env. SARVAM_URL is the chat address. "
        "MODEL is sarvam-105b-conversations. This is the language model the agent uses.",
    )
    add_body(
        document,
        "Brochure. BROCHURE_FILE and BROCHURE_PATH point at the Townpark PDF, one folder above Version14.",
    )
    add_body(
        document,
        "How long a project chat may run. MAX_FAQ_TURNS = 8 means that after eight project answers the agent moves toward a site visit.",
    )
    add_body(
        document,
        "When the brochure search is weak. LOW_RETRIEVAL_SCORE = 0.12. Below that, the written Townpark facts are trusted more than a poor brochure match.",
    )
    add_body(
        document,
        "Voice name in the markup. TWILIO_SAY_VOICE is Polly Aditi. Every reply is wrapped as <Say voice=\"Polly.Aditi\">...</Say>. "
        "The review page reads the words inside that tag and Bulbul speaks them.",
    )
    add_body(
        document,
        "Listening. GATHER_TIMEOUT = \"30\" is how long a phone gather waits. "
        "MAX_EMPTY_RETRIES = 3 means three times of hearing nothing, then a polite close.",
    )
    add_body(
        document,
        "Old visit times. VISIT_SLOTS_SPOKEN and BOOKABLE_SLOTS are 10:00 AM, 11:30 AM, 4:00 PM, and 6:00 PM. "
        "The current visit question asks for any date and time. These names stay because a test checks that they are still in the file.",
    )
    add_body(
        document,
        "Speech hints. SPEECH_HINTS lists words a phone recognizer should expect: amenities, pricing, yes, no, and the visit times.",
    )

    add_heading(document, "4. Lines 56–82. Written Townpark facts")
    add_body(
        document,
        "PROJECT_KB is the short card used when the brochure does not answer clearly: name, Bengaluru, Electronic City, "
        "price from 1.65 crore, 1 to 4 BHK, amenities, and ask sales for possession and payment.",
    )
    add_body(
        document,
        "UNIT_SIZES is one size line per bedroom count. A 3 BHK answer uses the 3 BHK line, so it cannot borrow a 2 BHK size.",
    )

    add_heading(document, "5. Lines 84–157. Memory of this call")
    add_body(
        document,
        "conversation_memory is one dictionary for the call that is happening now. It is cleared at the start of each call. "
        "Remember it in five groups.",
    )
    add_body(document, "Where the call is. stage starts at greeting, then moves through qualify, project answers, the visit, and closed.")
    add_body(document, "Who the customer is. Name, language, part of Bengaluru, place, 3 BHK, own use or investment, and the project they are discussing.")
    add_body(document, "What the agent already said. Last question, last reply, and whether price, theme, or the visit was already spoken, so it is not asked again.")
    add_body(document, "The visit and a callback. Outcome, day, time, and when to call back.")
    add_body(document, "A later call. dialed_number, returning, and previous_turns. A number with a saved card fills these before the greeting.")

    add_heading(document, "6. Lines 159–215. How a question is recognised")
    add_body(document, "STOPWORDS are small words ignored during brochure search, such as the, what, and please.")
    add_body(document, "INTENT_KEYWORDS sorts a question into amenities, pricing, location, or floor plan.")
    add_body(document, "INTENT_QUERY_EXPANSION adds extra search words. A price question also searches starting price and per square feet.")
    add_body(document, "CANONICAL_NO_INFO is the sentence used when the detail is not known: sales can share the latest information.")
    add_body(document, "STT_MISHEAR_MAP repairs a few common mishearings, such as “a menities” to “amenities”.")

    add_heading(document, "7. The rest of the file")
    add_body(document, "The long middle is the written script. Most turns never call the model.")
    add_table(
        document,
        ["Section", "Starts", "What it does"],
        [
            ["PDF cleaning and chunking", "Line 217", "Reads the brochure and splits it into searchable pieces."],
            ["Brochure preparation", "Line 340", "Loads that PDF when the process starts. A missing PDF does not stop the server."],
            ["Speech corrections", "Line 360", "Cleans what was heard before the decision."],
            ["Project answers", "Line 684", "Written Townpark lines, then generate_response, the first language-model call."],
            ["Intent and retrieval", "Line 802", "Picks the topic and the brochure paragraphs to send with that call."],
            ["The script", "After that", "Written lines for name, place, configuration, purpose, price, and the visit."],
            ["Bengaluru catalog", "Line 4210", "Matches South, Banashankari, 3 BHK, and a budget to a project such as SOBHA Valley View."],
            ["Start call", "Line 5462", "FIRST_GREETING for a new caller. opening_line for a known number. voice() speaks the greeting."],
            ["Handle speech", "Line 5797", "handle_speech chooses the next line. unmatched_model_answer is the second language-model call."],
            ["Root", "Line 6133", "A health check. It is not part of the conversation."],
        ],
        [1.8, 0.9, 4.0],
    )
    add_body(
        document,
        "The two calls to the language model are the parts worth remembering inside the long middle. "
        "generate_response answers a project question from the brochure and the Townpark card. "
        "unmatched_model_answer answers a sentence the script does not already have a line for. "
        "Everything else is a written line chosen from conversation_memory.",
    )

    DOCX.parent.mkdir(parents=True, exist_ok=True)
    document.save(DOCX)
    return DOCX


if __name__ == "__main__":
    print(build())
