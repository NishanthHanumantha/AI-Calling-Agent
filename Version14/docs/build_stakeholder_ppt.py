"""Build the clickable stakeholder PowerPoint for 11 December 2026.

Run from the repository root:

    venv\\Scripts\\python.exe Version14\\docs\\build_stakeholder_ppt.py

Slide chrome uses the navy from the October deck. Flowchart boxes, figures,
and tables are editable PowerPoint shapes. A shape can open another slide.
"""

from __future__ import annotations

from pathlib import Path

import sys

from lxml import etree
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
OUT = ROOT / "Version14" / "Sobha_AICallingAgent_11Dec2026_A6.pptx"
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


def add_vline(slide, cx, y0, y1, thickness=0.035):
    top, bottom = min(y0, y1), max(y0, y1)
    shape = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE,
        Inches(cx - thickness / 2),
        Inches(top),
        Inches(thickness),
        Inches(max(0.04, bottom - top)),
    )
    _fill_line(shape, ARROW, None)
    return thickness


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
    run.text = "SOBHA AI Calling Agent   ·   11 December 2026"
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

    def across(self, items, height=0.72, gap=0.28, nowrap=True):
        """items: (role, text, bold) or (role, text, bold, pt). Left to right."""
        width = (self.w - gap * (len(items) - 1)) / len(items)
        x = self.left
        placed = []
        for i, item in enumerate(items):
            role, text, bold = item[:3]
            pt = item[3] if len(item) > 3 else self.pt
            fill, line, font = paints(role)
            add_round(
                self.slide, x, self.y, width, height, fill, line, text, font, pt, bold,
                radius=0.08, nowrap=nowrap,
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
    prs.core_properties.subject = "How the hybrid voice agent works, 11 December 2026"
    prs.core_properties.category = "Stakeholder presentation"
    return prs



def _note(slide, text, y):
    box = slide.shapes.add_textbox(Inches(0.40), Inches(y), Inches(12.5), Inches(0.40))
    box.text_frame.word_wrap = True
    paragraph = box.text_frame.paragraphs[0]
    paragraph.alignment = PP_ALIGN.CENTER
    run = paragraph.add_run()
    run.text = text
    _style_run(run, 15, False, MUTED)


def link(slide, shape, number):
    """Clicking this shape opens that slide. The number is the slide position, starting at 1."""
    slide._clicks.append((shape._element, number))


def _lead(slide, text, y=0.68):
    box = slide.shapes.add_textbox(Inches(0.40), Inches(y), Inches(12.5), Inches(0.38))
    box.text_frame.word_wrap = True
    run = box.text_frame.paragraphs[0].add_run()
    run.text = text
    _style_run(run, 15, False, INK)
    return box


def _back(slide, number, text="Back to the call"):
    shape = add_round(
        slide, 0.40, 6.62, 2.35, 0.42, NAVY, NAVY, text, WHITE, 13, True, radius=0.2, nowrap=True,
    )
    link(slide, shape, number)
    return shape


def _cell_border(cell):
    for edge in ("a:lnL", "a:lnR", "a:lnT", "a:lnB"):
        line = etree.SubElement(cell._pr, qn(edge))
        line.set("w", "6350")
        color = etree.SubElement(etree.SubElement(line, qn("a:solidFill")), qn("a:srgbClr"))
        color.set("val", LINE)


def _cell(cell, text, header=False):
    cell.vertical_anchor = MSO_ANCHOR.MIDDLE
    cell.fill.solid()
    cell.fill.fore_color.rgb = rgb(NAVY if header else WHITE)
    _cell_border(cell)
    frame = cell.text_frame
    frame.word_wrap = True
    frame.margin_left = Inches(0.08)
    frame.margin_right = Inches(0.06)
    paragraph = frame.paragraphs[0]
    paragraph.alignment = PP_ALIGN.LEFT
    run = paragraph.add_run()
    run.text = text
    _style_run(run, 13, header, WHITE if header else INK)


def add_grid(slide, x, y, w, h, headers, rows):
    table = slide.shapes.add_table(1 + len(rows), len(headers), Inches(x), Inches(y), Inches(w), Inches(h))
    for column, header in enumerate(headers):
        _cell(table.cell(0, column), header, header=True)
    for row_index, row in enumerate(rows):
        for column, value in enumerate(row):
            _cell(table.cell(row_index + 1, column), value)
    return table


def slide_home(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    paint_slide(slide)
    band = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, Inches(SLIDE_W), Inches(2.05))
    _fill_line(band, NAVY, None)
    title = slide.shapes.add_textbox(Inches(0.48), Inches(0.28), Inches(12.2), Inches(0.58))
    run = title.text_frame.paragraphs[0].add_run()
    run.text = "Sobha AI Calling Agent"
    _style_run(run, 32, True, WHITE)
    sentence = slide.shapes.add_textbox(Inches(0.48), Inches(0.95), Inches(12.2), Inches(0.85))
    sentence.text_frame.word_wrap = True
    run = sentence.text_frame.paragraphs[0].add_run()
    run.text = (
        "An outbound assistant for Sobha Limited. It qualifies a customer, offers approved Bengaluru projects, "
        "answers from stored facts, and offers one site visit."
    )
    _style_run(run, 16, False, WHITE)
    label = slide.shapes.add_textbox(Inches(0.48), Inches(2.18), Inches(8), Inches(0.36))
    run = label.text_frame.paragraphs[0].add_run()
    run.text = "Hybrid voice agent"
    _style_run(run, 20, True, NAVY)
    script = add_round(
        slide, 0.40, 2.64, 6.15, 2.55, "1F7A72", "186860",
        "It speaks when it already has the line: yes or no, part of Bengaluru, place, project, configuration, purpose, budget, and the visit.",
        WHITE, 16, False, "The written script", 20, radius=0.08,
    )
    model = add_round(
        slide, 6.78, 2.64, 6.15, 2.55, "B85C6A", "9A4A58",
        "Sarvam speaks only when the script has no line. It cannot book a visit.",
        WHITE, 16, False, "The language model", 20, radius=0.08,
    )
    link(slide, script, 3)
    link(slide, model, 4)
    note = slide.shapes.add_textbox(Inches(0.48), Inches(5.32), Inches(12.2), Inches(0.36))
    run = note.text_frame.paragraphs[0].add_run()
    run.text = "Most turns never reach the model. Start the slide show, then click either branch."
    _style_run(run, 15, False, MUTED)
    call = add_round(
        slide, 5.15, 5.82, 3.05, 0.55, NAVY, NAVY, "The call", WHITE, 18, True, radius=0.2, nowrap=True,
    )
    link(slide, call, 2)
    return slide


def slide_map(prs):
    slide = content_slide(prs, "The call")
    _lead(slide, "Click a step. A first call starts fresh. A follow-up continues where the last call stopped.")
    first = add_round(
        slide, 3.15, 1.15, 2.8, 0.48, "1F7A72", "186860", "First call", WHITE, 15, True, radius=0.2, nowrap=True,
    )
    follow = add_round(
        slide, 7.35, 1.15, 2.8, 0.48, "3E4C8A", "2E3A6E", "Follow-up", WHITE, 15, True, radius=0.2, nowrap=True,
    )
    link(slide, first, 6)
    link(slide, follow, 9)
    stages = [
        ("Greeting", 6),
        ("Qualification", 6),
        ("Project", 7),
        ("Answer", 3),
        ("Visit", 8),
        ("Follow-up", 9),
        ("Close", 11),
    ]
    gap = 0.12
    width = (CONTENT_RIGHT - CONTENT_LEFT - gap * 6) / 7
    y = 2.35
    x = CONTENT_LEFT
    for name, target in stages:
        shape = add_round(
            slide, x, y, width, 1.85, NAVY, NAVY, name, WHITE, 16, True, radius=0.1,
        )
        link(slide, shape, target)
        x += width + gap
    _note(slide, "Start the slide show, then click a box.", 4.45)
    home = add_round(
        slide, 10.55, 6.62, 2.40, 0.42, WHITE, NAVY, "Back to the start", NAVY, 13, True, radius=0.2, nowrap=True,
    )
    link(slide, home, 1)
    return slide


def slide_script(prs):
    slide = content_slide(prs, "The written script")
    _lead(slide, "The script speaks the prepared line. These turns do not call the model.")
    flow = Flow(slide, 14)
    flow.y = 1.15
    flow.chips(
        [["Greeting", "Name", "Part", "Configuration", "Purpose", "Place", "Project", "Visit"]],
        kind="teal",
    )
    add_grid(
        slide,
        0.40,
        1.85,
        12.53,
        4.15,
        ["The situation", "What is spoken"],
        [
            ["The script already has the sentence", "That sentence. The model is not called."],
            ["Price, location, or size is on the card", "The card’s line for that point."],
            ["A short reply that was not understood", "The same question again."],
            ["A clear no", "The call closes."],
            ["A request to wait", "The agent waits."],
            ["The script has no line", "The language model may speak."],
        ],
    )
    model = add_round(
        slide, 4.55, 6.62, 3.40, 0.42, "B85C6A", "9A4A58", "The language model", WHITE, 13, True, radius=0.2, nowrap=True,
    )
    link(slide, model, 4)
    _back(slide, 2)
    return slide


def slide_model(prs):
    slide = content_slide(prs, "The language model")
    _lead(slide, "Sarvam speaks only when the script has no line. The reply is checked before it is spoken.")
    flow = Flow(slide, 14)
    flow.y = 1.20
    flow.box("decision", "Which kind of gap is it?", bold=True, height=0.48)
    flow.down(0.14)
    centers = flow.fork(
        [
            ("teal", "A project question the card does not answer. The model uses the card and the brochure passages.", "Project question"),
            ("rose", "A remark the script does not recognise. It is not given the brochure, and it may not book a visit.", "Other remark"),
        ],
        height=1.45,
        pt=14,
    )
    meet = flow.y + 0.06
    add_bar(slide, centers[0], centers[-1], meet)
    for cx in centers:
        add_vline(slide, cx, flow.y, meet)
    flow.y = meet
    flow.down(0.16)
    flow.box("navy", "The script checks the answer. One checked line is spoken.", bold=True, height=0.58)
    brochure = add_round(
        slide, 4.55, 6.62, 3.40, 0.42, "B85C6A", "9A4A58", "Brochure answers", WHITE, 13, True, radius=0.2, nowrap=True,
    )
    link(slide, brochure, 5)
    _back(slide, 2)
    return slide


def slide_brochure(prs):
    slide = content_slide(prs, "A brochure answer")
    _lead(slide, "The passages are found first. Sarvam may speak only from those passages and the card.")
    flow = Flow(slide, 14)
    flow.y = 1.12
    flow.box("decision", "Is the fact already on the project card?", bold=True, height=0.46)
    flow.down(0.12)
    centers = flow.fork(
        [
            ("green", "Price, location, or size. The card’s line is spoken. The brochure is not searched.", "On the card"),
            ("teal", "Search only the brochures of the projects now in focus.", "Not on the card"),
        ],
        height=0.95,
        pt=14,
    )
    add_arrow(slide, centers[1], flow.y, 0.16)
    flow.y += 0.16
    flow.box(
        "slate",
        "When it is not on the card: word match 0.55, shared words 0.25, and topic 0.20. Under 0.08 is dropped. At most four passages, capped at 2,200 characters.",
        height=0.72,
    )
    add_grid(
        slide,
        0.40,
        5.05,
        12.53,
        1.40,
        ["Amenities", "What is spoken"],
        [
            ["SOBHA Townpark", "The written amenity line. The brochure is not searched."],
            ["Any other project in focus", "Spoken only when a passage supports it. Otherwise it is not confirmed."],
        ],
    )
    _back(slide, 2)
    return slide


def slide_greet(prs):
    slide = content_slide(prs, "Greeting and qualification")
    _lead(slide, "The greeting asks whether now is a good time. A yes then takes the name and the four written points.")
    flow = Flow(slide, 14)
    flow.y = 1.12
    flow.box("step", "Is now a good time for a quick call?", bold=True, height=0.46)
    flow.down(0.12)
    flow.fork(
        [
            ("green", "The name is asked", "Yes"),
            ("cream", "The agent waits", "Hold"),
            ("indigo", "A time is confirmed", "Call back"),
            ("rose", "The call closes", "No"),
        ],
        height=0.78,
        pt=14,
    )
    add_grid(
        slide,
        0.40,
        3.55,
        12.53,
        2.85,
        ["Question", "What is asked"],
        [
            ["Part of Bengaluru", "North, East, or South."],
            ["Configuration", "Which home they are interested in."],
            ["Purpose", "Own use, or an investment."],
            ["Place", "Which place they have in mind."],
        ],
    )
    _back(slide, 2)
    return slide


def slide_project(prs):
    slide = content_slide(prs, "Project choice")
    _lead(slide, "One approved project is offered only when it fits. West is not offered.")
    flow = Flow(slide, 13)
    flow.y = 1.15
    flow.box("decision", "How many approved projects still fit?", bold=True, height=0.48)
    flow.down(0.12)
    flow.fork(
        [
            ("cream", "No place yet. Ask which place is closer. Those projects stay pending.", "More than two"),
            ("teal", "Say both starting prices, then ask which one, or both.", "Two"),
            ("green", "Offer that one project, and wait for a yes.", "One"),
            ("navy", "Mention the nearest project. The sales advisor can look further.", "None"),
        ],
        height=1.55,
        pt=13,
    )
    flow.y += 0.18
    flow.box(
        "navy",
        "A yes includes “interested to know about it” and “sounds good.” A separate question, such as amenities, is not a yes.",
        height=0.78,
    )
    _back(slide, 2)
    return slide


def slide_visit_now(prs):
    slide = content_slide(prs, "Site visit")
    _lead(slide, "The visit is offered once.")
    flow = Flow(slide, 14)
    flow.y = 1.20
    flow.box("decision", "The visit is offered once.", bold=True, height=0.48)
    flow.down(0.14)
    flow.fork(
        [
            ("green", "A day and a time are named. The visit is already noted.", "Booked"),
            ("navy", "The sales advisor will get in touch. There is no further call.", "Clear no"),
            ("teal", "The agent will call back. The visit is offered again.", "Not ready or will check"),
            ("cream", "The answer returns to the project facts. No date is asked.", "A question"),
        ],
        height=1.55,
        pt=14,
    )
    _back(slide, 2)
    return slide


def slide_follow(prs):
    slide = content_slide(prs, "Follow-up")
    _lead(slide, "The first page is a fresh greeting. The follow-up continues at the first step that was not finished.")
    flow = Flow(slide, 13)
    flow.y = 1.12
    gap = 0.28
    width = (flow.w - gap) / 2
    height = 0.90
    pages = [
        ("teal", "First page. Today’s greeting is spoken. A saved card is not loaded."),
        ("indigo", "Follow-up page. Hi, this is Sobha Limited calling again."),
    ]
    for index, (kind, text) in enumerate(pages):
        fill, line, font = paints(kind)
        add_round(
            slide, flow.left + index * (width + gap), flow.y, width, height,
            fill, line, text, font, 15, True, radius=0.08,
        )
    flow.y += height
    add_arrow(slide, flow.left + width + gap + width / 2, flow.y, 0.16)
    flow.y += 0.16
    flow.box("decision", "On a follow-up, where did the last call stop?", bold=True, height=0.46)
    flow.down(0.12)
    flow.fork(
        [
            ("cream", "Ask if now is a good time, then the first open question.", "Beginning"),
            ("teal", "Ask the next open point: part, configuration, purpose, or place.", "Qualification"),
            ("green", "Continue the project in focus, or offer one that was only pending.", "Project"),
            ("navy", "Not ready or will check offers the visit again. A yes without a date fixes the day.", "Visit"),
        ],
        height=1.35,
        pt=13,
    )
    add_grid(
        slide,
        0.40,
        flow.y + 0.18,
        12.53,
        1.35,
        ["Already saved", "The next call"],
        [
            ["Name, place, configuration, or purpose", "It is not asked again."],
            ["A booked visit, or a clear no", "There is no further call."],
        ],
    )
    _back(slide, 2)
    return slide


def slide_voice(prs):
    slide = content_slide(prs, "Hearing and speaking")
    _lead(slide, "The customer speaks. The agent hears the words, then speaks one line.")
    flow = Flow(slide, 15)
    flow.y = 2.15
    flow.across(
        [
            ("blue", "The customer speaks", True, 16),
            ("blue", "Saaras recovers the words", True, 16),
            ("violet", "A named Indian language is translated", True, 16),
            ("slate", "Bulbul speaks the line", True, 16),
        ],
        height=1.55,
        gap=0.28,
        nowrap=False,
    )
    _note(slide, "An English line is not translated. If Bulbul returns no audio, Neerja speaks the English line.", 4.00)
    _back(slide, 2)
    return slide


def slide_close(prs):
    slide = content_slide(prs, "Close")
    _lead(slide, "The ending matches what the customer decided.")
    add_grid(
        slide,
        0.40,
        1.25,
        12.53,
        3.55,
        ["What was decided", "What is spoken"],
        [
            ["A clear no to the visit", "The sales advisor will get in touch. There is no further call."],
            ["A visit with a day and a time", "The visit is already noted. Have a good day."],
            ["Not ready, or will check later", "The agent will call back, then offer the visit again."],
            ["Not interested before a visit", "The call closes. A visit is not offered."],
            ["A request to call back", "A time is confirmed, and the call closes."],
        ],
    )
    note = add_round(
        slide,
        0.40,
        5.05,
        12.53,
        1.15,
        NAVY,
        NAVY,
        "The review call stays in the browser. A phone line can use this same script later. It is not a second agent.",
        WHITE,
        16,
        True,
        radius=0.08,
    )
    _back(slide, 2)
    return slide


def build():
    prs = new_deck()
    builders = [
        slide_home,
        slide_map,
        slide_script,
        slide_model,
        slide_brochure,
        slide_greet,
        slide_project,
        slide_visit_now,
        slide_follow,
        slide_voice,
        slide_close,
    ]
    for make in builders:
        make(prs)
    total = len(prs.slides)
    for number, slide in enumerate(prs.slides, start=1):
        add_footer(slide, number, total)
    prs.save(OUT)
    print(OUT)
    print(f"slides {total}")


if __name__ == "__main__":
    build()
