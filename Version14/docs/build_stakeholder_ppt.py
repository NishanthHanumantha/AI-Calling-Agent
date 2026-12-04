"""Build the stakeholder PowerPoint from the 4 December report.

Run from the repository root:

    venv\\Scripts\\python.exe Version14\\docs\\build_stakeholder_ppt.py

Slide chrome uses the navy from the October deck. Flowchart boxes use the
report legend. Box wording follows the 4 December PDF, not the older Word builder.
"""

from __future__ import annotations

from pathlib import Path

import sys

from PIL import ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))

from pptx_min import (  # noqa: E402
    MSO_ANCHOR,
    MSO_SHAPE,
    PP_ALIGN,
    Presentation,
    Pt,
    RGBColor,
    Inches,
    qn,
)

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "Version14" / "Sobha_AICallingAgent_4Dec2026.pptx"
FONT_PATH = Path(r"C:\Windows\Fonts\calibri.ttf")
BOLD_PATH = Path(r"C:\Windows\Fonts\calibrib.ttf")

# October deck chrome.
NAVY = "17365D"
NAVY_MID = "365F91"
PALE = "D3E2EF"
PAGE = "F7FBFE"
INK = "1F2A33"
MUTED = "5C6B7A"
WHITE = "FFFFFF"
LINE = "B7CBE0"

# Report flowchart legend.
KIND = {
    "navy": ("1B3A4B", "153044", "FFFFFF"),
    "indigo": ("3E4C8A", "2E3A6E", "FFFFFF"),
    "teal": ("1F7A72", "186860", "FFFFFF"),
    "cream": ("F6E7C1", "C4A15A", "1B3A4B"),
    "green": ("1E7A46", "16643A", "FFFFFF"),
    "rose": ("B85C6A", "9A4A58", "FFFFFF"),
    "blue": ("3A5F8A", "2E4C70", "FFFFFF"),
    "violet": ("6E5A9A", "5A4880", "FFFFFF"),
    "slate": ("4E5968", "3E4754", "FFFFFF"),
}
ARROW = "4E5968"

# Flowchart roles. Colour means one thing: the question, the path to remember, or the model.
ROLE = {
    "step": (WHITE, NAVY, NAVY),
    "decision": ("F6E7C1", "C4A15A", NAVY),
    "remember": (NAVY, NAVY, WHITE),
    "exception": (PALE, NAVY, NAVY),
}


def paints(kind):
    return ROLE[kind] if kind in ROLE else KIND[kind]

SLIDE_W = 12192000 / 914400
SLIDE_H = 7.5
CONTENT_TOP = 0.70
CONTENT_BOTTOM = 7.08
CONTENT_LEFT = 0.36
CONTENT_RIGHT = 12.97


def rgb(value):
    return RGBColor.from_string(value)


def _face(pt, bold=False):
    return ImageFont.truetype(str(BOLD_PATH if bold else FONT_PATH), pt)


def wrap(text, width_in, pt, bold=False):
    face = _face(pt, bold)
    limit = max(40, width_in * 72 - 18)
    lines, cur = [], ""
    for word in text.split():
        trial = word if not cur else f"{cur} {word}"
        if face.getlength(trial) <= limit:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines or [""]


def text_height(text, width_in, pt, bold=False, label=None):
    count = len(wrap(text, width_in, pt, bold))
    if label:
        count += len(wrap(label, width_in, pt, True))
    return max(0.40, (10 + count * pt * 1.16) / 72)


def _style_run(run, pt, bold, color):
    run.font.name = "Calibri"
    run.font.size = Pt(pt)
    run.font.bold = bold
    run.font.color.rgb = rgb(color)
    rpr = run._r.get_or_add_rPr()
    latin = rpr.find(qn("a:latin"))
    if latin is None:
        latin = rpr.makeelement(qn("a:latin"), {})
        rpr.append(latin)
    latin.set("typeface", "Calibri")


def _fill_line(shape, fill, line, width_pt=1.25):
    shape.fill.solid()
    shape.fill.fore_color.rgb = rgb(fill)
    if line:
        shape.line.color.rgb = rgb(line)
        shape.line.width = Pt(width_pt)
    else:
        shape.line.fill.background()


def add_round(slide, x, y, w, h, fill, line, text="", font="FFFFFF", pt=14, bold=False, label=None, label_pt=None, radius=0.12, nowrap=False):
    shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    try:
        shape.adjustments[0] = radius
    except Exception:
        pass
    _fill_line(shape, fill, line)
    tf = shape.text_frame
    tf.word_wrap = True
    tf.auto_size = None
    tf.margin_left = Inches(0.08)
    tf.margin_right = Inches(0.08)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    body = tf._txBody.find(qn("a:bodyPr"))
    body.set("anchor", "ctr")
    if nowrap:
        body.set("wrap", "none")
    paragraph = tf.paragraphs[0]
    paragraph.alignment = PP_ALIGN.CENTER
    paragraph.space_before = Pt(0)
    paragraph.space_after = Pt(0)
    if label:
        run = paragraph.add_run()
        run.text = label
        _style_run(run, label_pt or pt, True, font)
        paragraph = tf.add_paragraph()
        paragraph.alignment = PP_ALIGN.CENTER
        paragraph.space_before = Pt(1)
        paragraph.space_after = Pt(0)
        run = paragraph.add_run()
        run.text = text
        _style_run(run, pt, bold, font)
    elif text:
        run = paragraph.add_run()
        run.text = text
        _style_run(run, pt, bold, font)
    return shape


def add_arrow(slide, cx, y, h=0.12):
    width = 0.15
    shape = slide.shapes.add_shape(
        MSO_SHAPE.DOWN_ARROW, Inches(cx - width / 2), Inches(y), Inches(width), Inches(h)
    )
    _fill_line(shape, ARROW, None)
    return h


def add_right(slide, x, cy, w=0.22, h=0.13):
    shape = slide.shapes.add_shape(
        MSO_SHAPE.RIGHT_ARROW, Inches(x), Inches(cy - h / 2), Inches(w), Inches(h)
    )
    _fill_line(shape, ARROW, None)
    return w


def add_bar(slide, x1, x2, y, thickness=0.035):
    left, right = min(x1, x2), max(x1, x2)
    shape = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(left), Inches(y), Inches(max(0.04, right - left)), Inches(thickness)
    )
    _fill_line(shape, ARROW, None)
    return thickness


def paint_slide(slide):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = rgb(PAGE)


def add_title_bar(slide, title):
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, Inches(SLIDE_W), Inches(0.58))
    _fill_line(bar, NAVY, None)
    tf = bar.text_frame
    tf.word_wrap = False
    tf.margin_left = Inches(0.40)
    tf.auto_size = None
    body = tf._txBody.find(qn("a:bodyPr"))
    body.set("anchor", "ctr")
    run = tf.paragraphs[0].add_run()
    run.text = title
    _style_run(run, 22, True, WHITE)


def add_footer(slide, number, total):
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, Inches(7.18), Inches(SLIDE_W), Inches(0.32))
    _fill_line(bar, NAVY, None)
    tf = bar.text_frame
    tf.word_wrap = False
    tf.margin_left = Inches(0.40)
    tf.auto_size = None
    body = tf._txBody.find(qn("a:bodyPr"))
    body.set("anchor", "ctr")
    run = tf.paragraphs[0].add_run()
    run.text = "SOBHA AI Calling Agent   ·   4 December 2026"
    _style_run(run, 12, False, WHITE)
    box = slide.shapes.add_textbox(Inches(11.4), Inches(7.20), Inches(1.6), Inches(0.28))
    paragraph = box.text_frame.paragraphs[0]
    paragraph.alignment = PP_ALIGN.RIGHT
    run = paragraph.add_run()
    run.text = f"{number}  /  {total}"
    _style_run(run, 12, False, WHITE)


def content_slide(prs, title):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    paint_slide(slide)
    add_title_bar(slide, title)
    return slide


class Flow:
    """One landscape flowchart. Boxes are real PowerPoint shapes."""

    def __init__(self, slide, pt=14):
        self.slide = slide
        self.pt = pt
        self.y = CONTENT_TOP
        self.left = CONTENT_LEFT
        self.right = CONTENT_RIGHT
        self.w = self.right - self.left
        self.cx = (self.left + self.right) / 2
        self.gap = 0.11

    def box(self, kind, text, label=None, width=None, x=None, bold=False, height=None, nowrap=False, pt=None):
        fill, line, font = paints(kind)
        width = self.w if width is None else width
        x = self.cx - width / 2 if x is None else x
        pt = self.pt if pt is None else pt
        if height is None:
            height = text_height(text, width, pt, bold, label)
        add_round(
            self.slide, x, self.y, width, height, fill, line, text, font, pt, bold, label,
            radius=0.08, nowrap=nowrap,
        )
        self.y += height
        return x, height

    def across(self, items, height=0.72, gap=0.28):
        """items: (role, text, bold) or (role, text, bold, pt). Left to right, one line each."""
        width = (self.w - gap * (len(items) - 1)) / len(items)
        x = self.left
        placed = []
        for i, item in enumerate(items):
            role, text, bold = item[:3]
            pt = item[3] if len(item) > 3 else self.pt
            fill, line, font = paints(role)
            add_round(
                self.slide, x, self.y, width, height, fill, line, text, font, pt, bold,
                radius=0.08, nowrap=True,
            )
            placed.append((x, width, x + width / 2))
            if i < len(items) - 1:
                add_right(self.slide, x + width + 0.03, self.y + height / 2, gap - 0.06, 0.13)
            x += width + gap
        self.y += height
        return placed

    def down(self, gap=None):
        gap = self.gap if gap is None else gap
        add_arrow(self.slide, self.cx, self.y, gap)
        self.y += gap

    def fork(self, pairs, height=None, gap=0.22, nowrap=False, pt=None):
        """pairs: (kind, text, label)."""
        pt = self.pt if pt is None else pt
        col = (self.w - gap * (len(pairs) - 1)) / len(pairs)
        if height is None:
            height = max(text_height(text, col, pt, False, label) for _k, text, label in pairs)
        rail = self.y + 0.06
        top = self.y + 0.20
        centers = []
        for i, (kind, text, label) in enumerate(pairs):
            fill, line, font = paints(kind)
            x = self.left + i * (col + gap)
            centers.append(x + col / 2)
            add_round(
                self.slide, x, top, col, height, fill, line, text, font, pt, False, label,
                radius=0.08, nowrap=nowrap,
            )
        add_bar(self.slide, centers[0], centers[-1], rail)
        for cx in centers:
            add_arrow(self.slide, cx, rail, top - rail)
        self.y = top + height
        self._centers = centers
        self._col = col
        return centers

    def chips(self, rows, kind="teal", radius=0.5):
        fill, line, font = paints(kind)
        face = _face(13, True)
        for row in rows:
            widths = [face.getlength(chip) / 72 + 0.32 for chip in row]
            span = sum(widths) + 0.10 * (len(row) - 1)
            x = self.left + (self.w - span) / 2
            h = 0.36
            for chip, width in zip(row, widths):
                add_round(self.slide, x, self.y, width, h, fill, line, chip, font, 13, True, radius=radius, nowrap=True)
                x += width + 0.10
            self.y += h + 0.08


def new_deck():
    prs = Presentation()
    prs.slide_width = Inches(SLIDE_W)
    prs.slide_height = Inches(SLIDE_H)
    prs.core_properties.title = "Sobha AI calling agent"
    prs.core_properties.subject = "How the agent works, 4 December 2026"
    prs.core_properties.category = "Stakeholder presentation"
    return prs


def slide_title(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    paint_slide(slide)
    band = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, Inches(SLIDE_W), Inches(4.15))
    _fill_line(band, NAVY, None)
    accent = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, Inches(4.15), Inches(SLIDE_W), Inches(0.08))
    _fill_line(accent, "4F81BD", None)
    kicker = slide.shapes.add_textbox(Inches(0.70), Inches(1.15), Inches(11), Inches(0.40))
    run = kicker.text_frame.paragraphs[0].add_run()
    run.text = "SOBHA LIMITED"
    _style_run(run, 14, True, PALE)
    title = slide.shapes.add_textbox(Inches(0.70), Inches(1.65), Inches(11.5), Inches(1.1))
    run = title.text_frame.paragraphs[0].add_run()
    run.text = "Sobha AI calling agent"
    _style_run(run, 40, True, WHITE)
    sub = slide.shapes.add_textbox(Inches(0.70), Inches(2.85), Inches(11), Inches(0.70))
    sub.text_frame.word_wrap = True
    run = sub.text_frame.paragraphs[0].add_run()
    run.text = "An outbound calling assistant for Sobha Limited."
    _style_run(run, 22, False, WHITE)
    date = slide.shapes.add_textbox(Inches(0.70), Inches(4.55), Inches(8), Inches(0.40))
    run = date.text_frame.paragraphs[0].add_run()
    run.text = "4 December 2026"
    _style_run(run, 18, False, NAVY)
    note = slide.shapes.add_textbox(Inches(0.70), Inches(5.15), Inches(11.5), Inches(1.2))
    note.text_frame.word_wrap = True
    run = note.text_frame.paragraphs[0].add_run()
    run.text = "How one turn works, how the script chooses the sentence, when the language model is called, and how a project is chosen."
    _style_run(run, 16, False, INK)
    return slide


def slide_what(prs):
    slide = content_slide(prs, "What the agent does")
    flow = Flow(slide, 14)
    flow.y = 0.85
    flow.box(
        "navy",
        "The Sobha AI calling agent qualifies a customer, offers one approved project, answers from that project, and can offer one site visit.",
    )
    flow.y += 0.22
    flow.box("cream", "A call moves in this order.", bold=True)
    flow.y += 0.16
    flow.chips(
        [
            ["Greeting", "Name", "Part of Bengaluru", "Configuration", "Purpose"],
            ["Place", "One project", "Questions", "One site visit"],
        ]
    )
    flow.y += 0.10
    flow.box(
        "teal",
        "West is not a part. There is no active project in the west for now. A place can be named at any step. A customer who asks for a plot is not asked the bedroom question.",
    )
    return slide


def slide_turn(prs):
    slide = content_slide(prs, "The script speaks, unless it has no line.")
    flow = Flow(slide, 14)
    flow.y = 1.20
    placed = flow.across(
        [
            ("step", "Customer speaks", False),
            ("step", "Saaras writes the words", False),
            ("decision", "Does the script have this line?", True, 16),
        ],
        height=0.74,
    )
    yes_x, box_w, yes_cx = placed[1]
    _no_x, _no_w, no_cx = placed[2]
    rail = flow.y + 0.10
    card_top = flow.y + 0.30
    card_h = 0.86
    link = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(no_cx - 0.017), Inches(flow.y), Inches(0.034), Inches(rail - flow.y)
    )
    _fill_line(link, ARROW, None)
    add_bar(slide, yes_cx, no_cx, rail)
    add_arrow(slide, yes_cx, rail, card_top - rail)
    add_arrow(slide, no_cx, rail, card_top - rail)
    add_round(
        slide, yes_x, card_top, box_w, card_h, *ROLE["remember"][:2],
        "Script speaks. Model is not called.", ROLE["remember"][2], 14, False, "Yes", radius=0.08, nowrap=True,
    )
    add_round(
        slide, placed[2][0], card_top, box_w, card_h, *ROLE["exception"][:2],
        "Model writes one sentence.", ROLE["exception"][2], 14, False, "No", radius=0.08, nowrap=True,
    )
    flow.y = card_top + card_h
    add_arrow(slide, (yes_cx + no_cx) / 2, flow.y, 0.28)
    flow.y += 0.34
    flow.box("decision", "English, or another language?", width=5.80, bold=True, height=0.62, nowrap=True, pt=16)
    q_bottom = flow.y
    add_arrow(slide, flow.cx, q_bottom, 0.18)
    flow.y = q_bottom + 0.12
    flow.fork(
        [
            ("step", "Bulbul speaks. The voice is Ishita.", "English"),
            ("step", "Translate, then Bulbul.", "Other language"),
        ],
        height=0.86,
        nowrap=True,
    )
    add_arrow(slide, flow.cx, flow.y, 0.22)
    flow.y += 0.22
    flow.box("remember", "The customer hears one line.", bold=True, height=0.62, nowrap=True, width=7.40)
    return slide, flow.y


def _table(slide, left, top, width, height, rows, header, body_size=13):
    table_shape = slide.shapes.add_table(len(rows), len(rows[0]), Inches(left), Inches(top), Inches(width), Inches(height))
    table = table_shape.table
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            cell = table.cell(r, c)
            cell.text = ""
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.text_frame.word_wrap = True
            cell.text_frame.margin_left = Inches(0.08)
            cell.text_frame.margin_right = Inches(0.08)
            paragraph = cell.text_frame.paragraphs[0]
            paragraph.alignment = PP_ALIGN.LEFT
            run = paragraph.add_run()
            run.text = value
            if r == 0:
                _style_run(run, 13, True, WHITE)
                cell.fill.solid()
                cell.fill.fore_color.rgb = rgb(NAVY)
            else:
                _style_run(run, body_size, c == 0 and header, INK)
                cell.fill.solid()
                cell.fill.fore_color.rgb = rgb(WHITE if r % 2 else PALE)
    return table


def slide_spoken(prs):
    slide = content_slide(prs, "How a turn is spoken")
    box = slide.shapes.add_textbox(Inches(0.40), Inches(0.72), Inches(12.5), Inches(0.85))
    box.text_frame.word_wrap = True
    run = box.text_frame.paragraphs[0].add_run()
    run.text = (
        "A gate of 0.45 seconds treats the sound as speech. While the agent is asking for the name, "
        "Saaras transcribes and the language is English (en-IN). On every other turn Saaras uses translate mode. "
        "Until the customer names a language, the language sent with that request is unknown."
    )
    _style_run(run, 14, False, INK)
    _table(
        slide,
        0.40,
        1.65,
        12.5,
        3.55,
        [
            ["Service", "Provider", "What it does"],
            ["Speech to text", "Sarvam Saaras v4", "Turns the customer’s voice into words after 0.45 seconds of speech."],
            ["Voice", "Sarvam Bulbul v4-flash, speaker Ishita", "Speaks the line at an even pace (1.0)."],
            ["The script", "Our Python script", "Speaks the prepared sentence whenever it has one."],
            ["Language model", "Sarvam sarvam-105b-conversations", "Writes one sentence only when the script has no line."],
            ["Translation", "Sarvam Translate v1", "Prepares Hindi, Kannada, Tamil, Telugu, or Malayalam. English is not translated."],
        ],
        header=True,
        body_size=13,
    )
    note = slide.shapes.add_textbox(Inches(0.40), Inches(5.35), Inches(12.5), Inches(1.55))
    note.text_frame.word_wrap = True
    paragraph = note.text_frame.paragraphs[0]
    run = paragraph.add_run()
    run.text = "If Bulbul returns no audio, Microsoft Edge Neerja (en-IN-NeerjaNeural) speaks the English line."
    _style_run(run, 14, False, INK)
    paragraph = note.text_frame.add_paragraph()
    run = paragraph.add_run()
    run.text = "After the call, Claude Opus (claude-opus-5-5) may score the saved conversation. It never speaks on the call."
    _style_run(run, 14, False, INK)
    return slide


def slide_script(prs):
    slide = content_slide(prs, "The script keeps its place in the call.")
    flow = Flow(slide, 14)
    flow.y = 1.15
    lead = slide.shapes.add_textbox(Inches(flow.left), Inches(flow.y), Inches(flow.w), Inches(0.32))
    lead.text_frame.paragraphs[0].alignment = PP_ALIGN.CENTER
    run = lead.text_frame.paragraphs[0].add_run()
    run.text = "The call moves in this order."
    _style_run(run, 14, False, MUTED)
    flow.y += 0.40
    flow.chips(
        [["Greeting", "Name", "Part of Bengaluru", "Configuration", "Purpose / Place", "Project offer", "Questions", "Site visit"]],
        kind="step",
        radius=0.10,
    )
    flow.y += 0.32
    flow.box("decision", "Does the script own this turn?", width=6.60, bold=True, height=0.62, nowrap=True, pt=16)
    q_bottom = flow.y
    add_arrow(slide, flow.cx, q_bottom, 0.18)
    flow.y = q_bottom + 0.12
    flow.fork(
        [
            ("remember", "The script speaks the written line.", "Yes"),
            ("exception", "The model answers from the project card.", "No"),
        ],
        height=0.92,
        nowrap=True,
    )
    flow.y += 0.42
    notes = (
        "A clear no closes the call.",
        "A request to wait holds it.",
        "A later call skips what is stored.",
    )
    gap = 0.18
    note_w = (flow.w - gap * 2) / 3
    note_h = 0.68
    for i, text in enumerate(notes):
        add_round(
            slide, flow.left + i * (note_w + gap), flow.y, note_w, note_h,
            *ROLE["step"][:2], text, ROLE["step"][2], 14, False, radius=0.08, nowrap=True,
        )
    return slide, flow.y + note_h


def slide_sentences(prs):
    slide = content_slide(prs, "Sentences the script already has")
    intro = slide.shapes.add_textbox(Inches(0.40), Inches(0.70), Inches(12.5), Inches(0.55))
    intro.text_frame.word_wrap = True
    run = intro.text_frame.paragraphs[0].add_run()
    run.text = "After the greeting, these questions are written. A place can be given at any of these steps. None of these turns call the model."
    _style_run(run, 14, False, INK)
    quotes = [
        ("Name", "Thanks for taking the call. May I have your name, please?"),
        ("Part of Bengaluru", "Which part of Bengaluru are you considering — North, East, or South?"),
        ("Configuration", "May I know which configuration you are interested in?"),
        ("Purpose", "Are you looking at this for your own use, or as an investment?"),
    ]
    card_w, card_h, gap = 6.15, 0.78, 0.16
    for i, (label, line) in enumerate(quotes):
        col, row = i % 2, i // 2
        x = 0.40 + col * (card_w + gap)
        y = 1.32 + row * (card_h + 0.10)
        add_round(slide, x, y, card_w, card_h, PALE, "4F81BD", line, NAVY, 14, False, label, radius=0.08)
    _table(
        slide,
        0.40,
        3.15,
        12.5,
        3.85,
        [
            ["The situation", "What is spoken"],
            ["The script already has the sentence", "That sentence. The model is not called."],
            ["The customer asks for a floor plan", "The stored size, then the sales advisor can share the floor plans."],
            ["Maintenance, parking, RERA, possession, approval, or the builder", "“That detail is not confirmed. Our sales advisor can share it.”"],
            ["Amenities the brochure passage does not support", "“The amenity details are not confirmed.”"],
            ["A clear no", "The call closes."],
            ["A request to wait", "The agent waits."],
            ["A short reply that was not understood", "The same question again."],
        ],
        header=True,
        body_size=12,
    )
    return slide


def slide_model(prs):
    slide = content_slide(prs, "The model speaks only after the script checks the line.")
    left = CONTENT_LEFT
    width = CONTENT_RIGHT - CONTENT_LEFT
    gap = 0.28
    col = (width - gap) / 2
    right = left + col + gap
    y = 1.05
    door_h = 0.68
    add_round(slide, left, y, col, door_h, *ROLE["step"][:2], "Project question", ROLE["step"][2], 16, True, radius=0.08, nowrap=True)
    add_round(slide, right, y, col, door_h, *ROLE["step"][:2], "Other remark. No brochure.", ROLE["step"][2], 16, True, radius=0.08, nowrap=True)
    left_cx = left + col / 2
    right_cx = right + col / 2
    add_arrow(slide, left_cx, y + door_h, 0.20)
    q_y = y + door_h + 0.20
    q_h = 0.58
    add_round(slide, left, q_y, col, q_h, *ROLE["decision"][:2], "Amenities in the brochure?", ROLE["decision"][2], 16, True, radius=0.08, nowrap=True)
    stop_w = col * 0.72
    stop_h = 0.82
    rail_y = q_y + q_h + 0.08
    stop_y = rail_y + 0.22
    stop_cx = left + stop_w / 2
    add_bar(slide, stop_cx, right_cx, rail_y)
    add_arrow(slide, stop_cx, rail_y, stop_y - rail_y)
    add_round(
        slide, left, stop_y, stop_w, stop_h, *ROLE["remember"][:2],
        "The written line is spoken.", ROLE["remember"][2], 14, False, "Not supported", radius=0.08, nowrap=True,
    )
    model_h = 0.64
    model_y = stop_y + stop_h + 0.34
    shaft = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE,
        Inches(right_cx - 0.017),
        Inches(y + door_h),
        Inches(0.034),
        Inches(model_y - (y + door_h)),
    )
    _fill_line(shaft, ARROW, None)
    label = slide.shapes.add_textbox(Inches(right_cx - 1.70), Inches(rail_y - 0.30), Inches(1.50), Inches(0.28))
    label.text_frame.paragraphs[0].alignment = PP_ALIGN.RIGHT
    run = label.text_frame.paragraphs[0].add_run()
    run.text = "Supported"
    _style_run(run, 13, True, NAVY)
    add_round(
        slide, left, model_y, width, model_h, *ROLE["exception"][:2],
        "Model writes one sentence.", ROLE["exception"][2], 16, True, radius=0.08, nowrap=True,
    )
    add_arrow(slide, left + width / 2, model_y + model_h, 0.18)
    check_y = model_y + model_h + 0.18
    add_round(
        slide, left, check_y, width, model_h, *ROLE["remember"][:2],
        "Script checks it. One line is spoken.", ROLE["remember"][2], 16, True, radius=0.08, nowrap=True,
    )
    return slide, check_y + model_h


def slide_guardrails(prs):
    slide = content_slide(prs, "Guardrails")
    intro = slide.shapes.add_textbox(Inches(0.40), Inches(0.68), Inches(12.5), Inches(0.40))
    run = intro.text_frame.paragraphs[0].add_run()
    run.text = "The script reads the model’s answer before it is spoken."
    _style_run(run, 15, False, INK)
    _table(
        slide,
        0.40,
        1.15,
        12.5,
        5.75,
        [
            ["Guardrail", "What it prevents"],
            [
                "Answer only the point asked, from the card and the brochure.",
                "A tour of facts the customer did not ask for.",
            ],
            [
                "If the fact is not in the supplied information, say it is not confirmed. Do not invent discounts, offers, cashback, free parking, free registration, special prices, appreciation, or a comparison with another builder.",
                "A guessed date, price, or a commercial claim that is not in the approved material.",
            ],
            [
                "Drop an amenity, a floor plan, or a size that is not in the supplied facts. Speak a percent only when that percent is written there.",
                "A facility, a square footage, or a rate the brochure does not state.",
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
                "A remark outside the script is not given the brochure, and may not ask a question, name a price, or name an unselected project. An empty or unsafe reply is replaced by a written line. A repeated line gives way to the next question.",
                "The model steering the call, or the same sentence twice.",
            ],
        ],
        header=True,
        body_size=13,
    )
    return slide


def slide_project(prs):
    slide = content_slide(prs, "One accepted project becomes the call.")
    flow = Flow(slide, 14)
    flow.y = 1.20
    items = [
        ("More than two", "Ask which place they prefer."),
        ("Two", "Say both prices. Ask which, or both."),
        ("One", "Offer that project. Wait for a yes."),
        ("None", "Mention the nearest project."),
    ]
    gap = 0.18
    col = (flow.w - gap * 3) / 4
    card_h = 1.42
    for i, (title, body) in enumerate(items):
        add_round(
            slide, flow.left + i * (col + gap), flow.y, col, card_h,
            *ROLE["step"][:2], body, ROLE["step"][2], 14, False, title, label_pt=16, radius=0.08, nowrap=True,
        )
    flow.y += card_h + 0.12
    add_arrow(slide, flow.cx, flow.y, 0.22)
    flow.y += 0.22
    flow.box("decision", "Did the customer accept one?", width=6.40, bold=True, height=0.62, nowrap=True, pt=16)
    q_bottom = flow.y
    add_arrow(slide, flow.cx, q_bottom, 0.18)
    flow.y = q_bottom + 0.12
    flow.fork(
        [
            ("remember", "The project becomes active and its brochure opens.", "Yes"),
            ("step", "It stays pending.", "Not a yes"),
        ],
        height=0.90,
        nowrap=True,
    )
    flow.y += 0.36
    note = slide.shapes.add_textbox(Inches(flow.left), Inches(flow.y), Inches(flow.w), Inches(0.36))
    note.text_frame.paragraphs[0].alignment = PP_ALIGN.CENTER
    run = note.text_frame.paragraphs[0].add_run()
    run.text = "A later call continues an accepted project and offers a pending one again."
    _style_run(run, 14, False, MUTED)
    return slide, flow.y + 0.36


def slide_memory(prs):
    slide = content_slide(prs, "What the next call remembers")
    intro = slide.shapes.add_textbox(Inches(0.40), Inches(0.68), Inches(12.5), Inches(0.48))
    intro.text_frame.word_wrap = True
    run = intro.text_frame.paragraphs[0].add_run()
    run.text = "A later call loads the saved card before the greeting and skips every step already stored. A yes includes “interested to know about it” and “sounds good.”"
    _style_run(run, 14, False, INK)
    _table(
        slide,
        0.40,
        1.25,
        12.5,
        5.70,
        [
            ["What is remembered", "How the next call uses it"],
            ["Name", "The agent does not ask for the name again."],
            ["Part of Bengaluru: North, East, or South", "The search stays in that part."],
            ["Place", "The search stays at that place."],
            ["Bedrooms and configuration, such as 3 BHK", "Homes that do not fit are left out."],
            ["Purpose: own use, stored as live, or investment", "It is kept, and it is not asked again."],
            ["Active projects", "The call continues with that project."],
            ["Pending projects", "A project that was only offered is offered again."],
            ["Visit: Clear yes, Clear no, or Will check and confirm later", "A booked visit or a clear no is said once. A deferred visit returns to the visit question."],
            ["Callback time", "The agent can refer to when the customer asked to be called."],
        ],
        header=True,
        body_size=13,
    )
    return slide


def slide_not_trained(prs):
    slide = content_slide(prs, "This is not a trained model")
    add_round(
        slide,
        0.40,
        0.85,
        12.53,
        1.15,
        NAVY,
        NAVY,
        "The work so far has improved the application. The model weights were not fine-tuned.",
        WHITE,
        20,
        True,
        radius=0.06,
    )
    cards = [
        ("Written script", "The Python script chooses every prepared sentence. The language model is called only when that sentence does not exist."),
        ("Conversation state", "The call keeps its place: name, part of the city, purpose, the project, and the visit."),
        ("Speech settings", "Saaras, Bulbul with Ishita, and translation were set for this call. The language model was not retrained."),
        ("Review pages", "The browser call and the call list are how the agent is reviewed today."),
    ]
    w, h, gap = 6.15, 1.70, 0.18
    for i, (title, body) in enumerate(cards):
        col, row = i % 2, i // 2
        x = 0.40 + col * (w + gap)
        y = 2.25 + row * (h + 0.16)
        add_round(slide, x, y, w, h, WHITE, "4F81BD", body, INK, 15, False, title, radius=0.08)
    return slide


def slide_september(prs):
    slide = content_slide(prs, "What September measured")
    intro = slide.shapes.add_textbox(Inches(0.40), Inches(0.72), Inches(12.5), Inches(0.55))
    intro.text_frame.word_wrap = True
    run = intro.text_frame.paragraphs[0].add_run()
    run.text = "The last controlled model comparison was 23 September 2026. These figures are not a score of the current written script."
    _style_run(run, 16, False, INK)
    metrics = [
        ("15", "Unique model-evaluation runs"),
        ("131", "Customer turns"),
        ("520", "Model-turn evaluations"),
        ("149", "Software tests, kept separate"),
    ]
    w, gap = 2.95, 0.16
    for i, (number, label) in enumerate(metrics):
        x = 0.40 + i * (w + gap)
        add_round(slide, x, 1.50, w, 2.15, NAVY, NAVY, label, WHITE, 14, False, number, label_pt=36, radius=0.08)
    add_round(
        slide,
        0.40,
        3.90,
        12.53,
        1.35,
        PALE,
        "4F81BD",
        "Of the 520 evaluations, 412 were labelled and 108 were unlabelled. The English benchmark compared four models on the same customer sequence. All four were grounded in that September test only.",
        NAVY,
        16,
        False,
        radius=0.08,
    )
    add_round(
        slide,
        0.40,
        5.45,
        12.53,
        1.40,
        WHITE,
        LINE,
        "The same comparison is not a measurement of the script that speaks first today. Do not read these counts as the result of the current agent.",
        INK,
        16,
        True,
        radius=0.08,
    )
    return slide


def slide_next(prs):
    slide = content_slide(prs, "What comes next")
    cards = [
        ("The review call", "The review call remains the browser. The customer answers on the microphone."),
        ("A phone line, later", "A phone line can be connected later to this same script, rather than to a second agent."),
        ("Tests", "Offline tests lock the rule that the script speaks first."),
    ]
    w = 3.95
    gap = 0.18
    for i, (title, body) in enumerate(cards):
        x = 0.40 + i * (w + gap)
        add_round(slide, x, 1.70, w, 3.60, WHITE, "4F81BD", body, INK, 18, False, title, radius=0.08)
    return slide


def build():
    prs = new_deck()
    slides = [
        slide_title(prs),
        slide_what(prs),
    ]
    turn, turn_bottom = slide_turn(prs)
    slides.append(turn)
    slides.append(slide_spoken(prs))
    script, script_bottom = slide_script(prs)
    slides.append(script)
    slides.append(slide_sentences(prs))
    model, model_bottom = slide_model(prs)
    slides.append(model)
    slides.append(slide_guardrails(prs))
    project, project_bottom = slide_project(prs)
    slides.append(project)
    slides.append(slide_memory(prs))
    slides.append(slide_not_trained(prs))
    slides.append(slide_september(prs))
    slides.append(slide_next(prs))
    total = len(prs.slides)
    for number, slide in enumerate(prs.slides, start=1):
        if number == 1:
            add_footer(slide, number, total)
            continue
        add_footer(slide, number, total)
    prs.save(OUT)
    print(OUT)
    print(f"slides {total}")
    print(f"figure bottoms  turn {turn_bottom:.2f}  script {script_bottom:.2f}  model {model_bottom:.2f}  project {project_bottom:.2f}")
    limit = 7.12
    for name, bottom in (("turn", turn_bottom), ("script", script_bottom), ("model", model_bottom), ("project", project_bottom)):
        if bottom > limit:
            print(f"OVERFLOW {name} {bottom:.2f}")


if __name__ == "__main__":
    build()
