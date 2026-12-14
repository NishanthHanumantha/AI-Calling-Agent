"""Append the code page to a copy of the 11 December report.

The A9 files and the HTML page are left unchanged. Run from the repository root:

    venv\\Scripts\\python.exe Version14\\docs\\append_code_to_report.py
"""

from __future__ import annotations

import shutil
import sys
from html.parser import HTMLParser
from pathlib import Path

from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[2]
DOCS = Path(__file__).resolve().parent
sys.path.insert(0, str(DOCS))

import word_flow
from build_how_it_works import add_body, add_figure, add_heading, page_break, _set_run_font
from docx import Document
from word_flow import Flow

SOURCE = ROOT / "Version14" / "Sobha_AI_Calling_Agent_Report_11Dec2026_A9.docx"
HTML = ROOT / "Version14" / "SOBHA_AI_Calling_Agent_Code_File.html"
DOCX = ROOT / "Version14" / "Sobha_AI_Calling_Agent_Report_14Dec2026_A10.docx"
PDF = ROOT / "Version14" / "Sobha_AI_Calling_Agent_Report_14Dec2026_A10.pdf"

PART_NUMBERS = {
    "how-the-call-works": "10. How the call works",
    "inside-the-file": "11. How the agent is built",
}
LEADS = {
    "how-the-call-works": (
        "The note and the code for each step follow. "
        "The first call and the follow-up both reach the same turn."
    ),
    "inside-the-file": (
        "The note and the code for each step follow. "
        "The call itself, from the first greeting through the dashboard, is in How the call works."
    ),
}


class _CodePage(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.guides = []
        self.guide = None
        self.panel = None
        self.capture = None
        self.buf = []

    def handle_starttag(self, tag, attrs):
        classes = set(dict(attrs).get("class", "").split())
        if tag == "section" and "guide" in classes:
            guide_id = dict(attrs).get("id", "")
            self.guide = {"id": guide_id, "panels": []}
            self.guides.append(self.guide)
            self.panel = None
            return
        if tag == "section" and "panel" in classes and self.guide is not None:
            self.panel = {"blocks": []}
            self.guide["panels"].append(self.panel)
            return
        if self.panel is not None and tag in {"h2", "li", "pre"}:
            self.capture = tag
            self.buf = []
            return
        if self.panel is not None and tag == "p" and classes & {"where", "file", "code-note"}:
            self.capture = next(iter(classes & {"where", "file", "code-note"}))
            self.buf = []

    def handle_endtag(self, tag):
        if self.capture is None:
            return
        closing = tag in {"h2", "li", "pre", "p"}
        if not closing:
            return
        text = "".join(self.buf)
        kind = self.capture
        self.capture = None
        self.buf = []
        if self.panel is None:
            return
        if kind == "pre":
            text = _dedent(text)
        else:
            text = " ".join(text.split())
        if text:
            self.panel["blocks"].append((kind, text))

    def handle_data(self, data):
        if self.capture is not None:
            self.buf.append(data)


def _dedent(text: str) -> str:
    lines = text.replace("\r\n", "\n").strip("\n").split("\n")
    indents = [len(line) - len(line.lstrip(" ")) for line in lines if line.strip()]
    trim = min(indents) if indents else 0
    return "\n".join((line[trim:] if len(line) >= trim else line).rstrip() for line in lines).strip("\n")


def _shade(paragraph, fill: str):
    props = paragraph._p.get_or_add_pPr()
    shade = OxmlElement("w:shd")
    shade.set(qn("w:val"), "clear")
    shade.set(qn("w:fill"), fill)
    props.append(shade)


def _note(doc, text: str, *, italic=False, before=8, after=2, size=10.5):
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(before)
    paragraph.paragraph_format.space_after = Pt(after)
    paragraph.paragraph_format.line_spacing = 1.08
    run = paragraph.add_run(text)
    _set_run_font(run, size=size, italic=italic, color=(70, 78, 92) if italic else (32, 36, 40))
    return paragraph


def _code(doc, text: str):
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(2)
    paragraph.paragraph_format.space_after = Pt(8)
    paragraph.paragraph_format.line_spacing = 1.0
    paragraph.paragraph_format.left_indent = Cm(0.25)
    paragraph.paragraph_format.right_indent = Cm(0.1)
    _shade(paragraph, "F7F5F1")
    lines = text.split("\n")
    for index, line in enumerate(lines):
        run = paragraph.add_run(line if line else " ")
        _set_run_font(run, name="Consolas", size=9, color=(28, 25, 21))
        run.font.color.rgb = RGBColor(28, 25, 21)
        if index != len(lines) - 1:
            run._r.append(OxmlElement("w:br"))
    return paragraph


def _roman(number: int) -> str:
    glyphs = []
    for value, glyph in ((10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")):
        while number >= value:
            glyphs.append(glyph)
            number -= value
    return "".join(glyphs)


def _step_heading(doc, text: str):
    paragraph = add_heading(doc, text, level=3)
    for run in paragraph.runs:
        run.font.size = Pt(12)
    return paragraph


def _column(flow: Flow, names: list[str], first="navy", middle="teal", last="navy"):
    for index, name in enumerate(names):
        if index == 0:
            kind = first
        elif index == len(names) - 1:
            kind = last
        else:
            kind = middle
        flow.full(kind, name, bold=True)
        if index != len(names) - 1:
            flow.down(0.1)


def figure_call() -> Flow:
    """Figure 10. First call and follow-up meet, then the turn runs to the dashboard and the score."""
    flow = Flow("Figure 10")
    flow.fork([("navy", "First call", ""), ("navy", "Follow-up", "")], stem=False)
    flow.join()
    _column(
        flow,
        [
            "Customer speaks",
            "Hearing",
            "One turn",
            "Greeting",
            "Qualification",
            "Project choice",
            "Script or model",
            "Site visit",
            "Agent speaks",
            "Save the call",
        ],
        first="teal",
        last="teal",
    )
    flow.down(0.1)
    flow.fork([("navy", "Dashboard", ""), ("navy", "Score", "")])
    return flow


def figure_agent() -> Flow:
    """Figure 11. The parts of the agent, from the file through the close."""
    flow = Flow("Figure 11")
    _column(
        flow,
        [
            "The file",
            "Tools",
            "Fixed settings",
            "Projects",
            "Memory",
            "Cleaning speech",
            "Language",
            "Question type",
            "A short reply",
            "Dates and times",
            "Brochure",
            "The model",
            "Project match",
            "Closing",
        ],
    )
    return flow


FIGURES = {
    "how-the-call-works": (
        figure_call,
        "Figure 10. The call runs from the first greeting to the dashboard and the score. Click any box to edit it.",
    ),
    "inside-the-file": (
        figure_agent,
        "Figure 11. The agent is built from the file through the close. Click any box to edit it.",
    ),
}


def append_code(doc: Document, guides: list[dict]) -> None:
    word_flow._DOC_ID = 200
    page_break(doc)
    for guide in guides:
        add_heading(doc, PART_NUMBERS[guide["id"]], level=2)
        add_body(doc, LEADS[guide["id"]])
        draw, caption = FIGURES[guide["id"]]
        add_figure(doc, draw(), caption)
        step_no = 0
        for panel in guide["panels"]:
            for kind, text in panel["blocks"]:
                if kind == "h2":
                    step_no += 1
                    _step_heading(doc, f"{_roman(step_no)}. {text}")
                elif kind == "where":
                    _note(doc, text, italic=True, before=0, after=4, size=10)
                elif kind == "li":
                    bullet = add_body(doc, "•  " + text)
                    bullet.paragraph_format.space_after = Pt(2)
                    bullet.paragraph_format.left_indent = Cm(0.35)
                elif kind == "file":
                    _note(doc, text, italic=True, before=8, after=1, size=10)
                elif kind == "code-note":
                    _note(doc, text, before=2, after=2, size=11)
                elif kind == "pre":
                    _code(doc, text)


def build() -> Path:
    parser = _CodePage()
    parser.feed(HTML.read_text(encoding="utf-8"))
    if [guide["id"] for guide in parser.guides] != ["how-the-call-works", "inside-the-file"]:
        raise SystemExit("The code page sections were not read in order.")
    counts = [len(guide["panels"]) for guide in parser.guides]
    if counts != [14, 14]:
        raise SystemExit(f"Expected 14 steps in each part, found {counts}.")
    shutil.copyfile(SOURCE, DOCX)
    doc = Document(DOCX)
    append_code(doc, parser.guides)
    core = doc.core_properties
    core.subject = "Stakeholder report with the code explanation, 14 December 2026"
    doc.save(DOCX)
    print(f"steps {counts[0]} + {counts[1]}")
    return DOCX


def export_pdf() -> None:
    """Update the contents field and write the PDF. Word is installed; pywin32 is not."""
    import subprocess

    script = f"""
$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
$doc = $null
try {{
  $doc = $word.Documents.Open('{DOCX}')
  if ($doc.TablesOfContents.Count -ge 1) {{ $doc.TablesOfContents.Item(1).Update() }}
  $doc.Fields.Update() | Out-Null
  $doc.Save()
  $doc.ExportAsFixedFormat('{PDF}', 17)
  try {{ $doc.Close(0) }} catch {{ }}
  $doc = $null
}} finally {{
  if ($doc -ne $null) {{
    try {{ $doc.Close(0) }} catch {{ }}
  }}
  try {{ $word.Quit() }} catch {{ }}
}}
"""
    subprocess.run(
        ["powershell", "-NoProfile", "-Command", script],
        check=True,
    )
    print(PDF)


if __name__ == "__main__":
    build()
    export_pdf()
