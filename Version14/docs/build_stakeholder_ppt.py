"""Build the stakeholder PowerPoint from the 5 December report.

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
OUT = ROOT / "Version14" / "Sobha_AICallingAgent_4Dec2026_A4.pptx"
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
    run.text = "SOBHA AI Calling Agent   ·   5 December 2026"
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
    prs.core_properties.subject = "How the agent works, 5 December 2026"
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
    run.text = "5 December 2026"
    _style_run(run, 18, False, NAVY)
    note = slide.shapes.add_textbox(Inches(0.70), Inches(5.15), Inches(11.5), Inches(1.2))
    note.text_frame.word_wrap = True
    run = note.text_frame.paragraphs[0].add_run()
    run.text = "It qualifies a customer, offers one approved project, answers from that project, and can offer one site visit."
    _style_run(run, 18, False, INK)
    return slide


def _note(slide, text, y):
    box = slide.shapes.add_textbox(Inches(0.40), Inches(y), Inches(12.5), Inches(0.40))
    box.text_frame.word_wrap = True
    paragraph = box.text_frame.paragraphs[0]
    paragraph.alignment = PP_ALIGN.CENTER
    run = paragraph.add_run()
    run.text = text
    _style_run(run, 15, False, MUTED)


def slide_stages(prs):
    slide = content_slide(prs, "A call has five stages.")
    flow = Flow(slide, 18)
    flow.y = 2.55
    flow.across(
        [
            ("step", "Greeting", True, 18),
            ("step", "Qualification", True, 18),
            ("step", "Answers", True, 18),
            ("step", "One visit", True, 18),
            ("remember", "Close", True, 18),
        ],
        height=0.95,
        gap=0.22,
    )
    _note(slide, "A yes asks for the name. The visit is offered once.", 4.00)
    return slide


def slide_greeting(prs):
    slide = content_slide(prs, "A yes continues. A hold waits. A no closes.")
    flow = Flow(slide, 16)
    flow.y = 1.25
    flow.box("step", "Is now a good time for a quick call?", bold=True, height=0.62)
    flow.down(0.16)
    flow.fork(
        [
            ("step", "The name is asked", "Yes"),
            ("decision", "The agent waits", "Hold"),
            ("remember", "A time is confirmed", "Call back"),
            ("remember", "The call closes", "No"),
        ],
        height=1.05,
        pt=16,
    )
    return slide


def _join_some(flow, centers, count, kind, text, height=0.70):
    top = flow.y
    rail = top + 0.20
    for center in centers[:count]:
        add_vline(flow.slide, center, top, rail)
    add_bar(flow.slide, centers[0], centers[count - 1], rail - 0.015)
    middle = (centers[0] + centers[count - 1]) / 2
    bend = rail + 0.16
    add_vline(flow.slide, middle, rail, bend)
    if abs(middle - flow.cx) > 0.08:
        add_bar(flow.slide, middle, flow.cx, bend - 0.015)
    add_arrow(flow.slide, flow.cx, bend, 0.16)
    flow.y = bend + 0.16
    flow.box(kind, text, bold=True, height=height)


def slide_visit(prs):
    slide = content_slide(prs, "The visit is offered once.")
    flow = Flow(slide, 15)
    flow.y = 0.82
    flow.box("decision", "The visit is offered once.", bold=True, height=0.52)
    flow.down(0.14)
    centers = flow.fork(
        [
            ("step", "Ask the date and time", "Yes"),
            ("remember", "No date is asked", "No"),
            ("decision", "Confirm later. No date.", "Later"),
            ("step", "Back to the project facts", "A question"),
        ],
        height=0.95,
        pt=14,
    )
    _join_some(
        flow,
        centers,
        3,
        "remember",
        "The sales advisor follows up. The visit is not booked.",
        height=0.68,
    )
    add_round(
        slide,
        0.40,
        5.85,
        12.53,
        0.95,
        NAVY,
        NAVY,
        "Not interested, or needs time, closes the call. No visit is offered.",
        WHITE,
        18,
        True,
        radius=0.08,
    )
    return slide


def slide_turn(prs):
    slide = content_slide(prs, "The script speaks, unless it has no line.")
    flow = Flow(slide, 16)
    flow.y = 0.78
    flow.box("step", "The customer speaks.", bold=True, height=0.48)
    flow.down(0.12)
    flow.box("step", "Saaras writes the words.", bold=True, height=0.48)
    flow.down(0.12)
    flow.box("decision", "Does the script have this line?", bold=True, height=0.52)
    flow.down(0.12)
    centers = flow.fork(
        [
            ("step", "The script speaks.", "Yes"),
            ("exception", "The model writes one sentence.", "No"),
        ],
        height=0.78,
        pt=16,
    )
    _join_some(flow, centers, 2, "remember", "Bulbul speaks. Neerja speaks only when Bulbul returns no audio.", height=0.62)
    _note(slide, "The greeting waits 0.45 seconds of speech. An ordinary turn waits 0.25 seconds.", 6.55)
    return slide, flow.y


def slide_sentences(prs):
    slide = content_slide(prs, "These questions are already written.")
    _note(slide, "None of these turns call the model.", 0.78)
    cards = [
        "Name",
        "Part of Bengaluru",
        "Configuration",
        "Purpose",
        "Place",
        "One visit question",
    ]
    width, height, gap_x, gap_y = 3.95, 1.55, 0.22, 0.22
    origin_x, origin_y = 0.55, 1.55
    for index, label in enumerate(cards):
        column, row = index % 3, index // 3
        add_round(
            slide,
            origin_x + column * (width + gap_x),
            origin_y + row * (height + gap_y),
            width,
            height,
            WHITE,
            NAVY,
            label,
            NAVY,
            20,
            True,
            radius=0.08,
        )
    return slide


def slide_model(prs):
    slide = content_slide(prs, "The model answers only when the script has no line.")
    flow = Flow(slide, 15)
    flow.y = 0.95
    doors = [
        "A project question the card does not answer",
        "A remark the script does not recognise",
    ]
    for index, label in enumerate(doors):
        add_round(
            slide,
            0.40 + index * 6.40,
            flow.y,
            6.15,
            1.20,
            PALE,
            NAVY,
            label,
            NAVY,
            18,
            True,
            radius=0.08,
        )
    checks = [
        ("One question", "The reply does not ask two questions."),
        ("No invented price", "A discount or a price that was not supplied is not spoken."),
        ("Amenities", "A facility is spoken only when the brochure states it."),
    ]
    width = 4.05
    gap = 0.18
    for index, (title, body) in enumerate(checks):
        add_round(
            slide,
            0.40 + index * (width + gap),
            2.55,
            width,
            2.35,
            WHITE,
            NAVY,
            body,
            INK,
            16,
            False,
            title,
            radius=0.08,
        )
    _note(slide, "The written script is revised. The model weights are not fine-tuned.", 5.85)
    return slide


def slide_project(prs):
    slide = content_slide(prs, "One approved project is offered.")
    flow = Flow(slide, 16)
    flow.y = 1.15
    flow.across(
        [
            ("step", "Part", True, 18),
            ("step", "Configuration", True, 16),
            ("step", "Purpose", True, 18),
            ("step", "Place", True, 18),
        ],
        height=0.85,
        gap=0.20,
    )
    flow.y += 0.28
    flow.down(0.20)
    flow.box("remember", "One project from the approved list.", bold=True, height=0.70)
    notes = [
        ("West is not a part", "There is no West Bengaluru project."),
        ("A plot skips bedrooms", "The configuration question is not asked."),
    ]
    for index, (title, body) in enumerate(notes):
        add_round(
            slide,
            0.40 + index * 6.40,
            4.55,
            6.15,
            1.55,
            WHITE,
            "4F81BD",
            body,
            INK,
            18,
            False,
            title,
            radius=0.08,
        )
    return slide, flow.y


def slide_memory(prs):
    slide = content_slide(prs, "The next call continues from what was saved.")
    rows = [
        ("Name and preferences", "They are not asked again."),
        ("The project", "The call continues with that project."),
        ("A clear yes", "The visit is already noted."),
        ("A clear no", "The earlier no stands."),
        ("Will check and confirm later", "The visit question is offered again."),
    ]
    for index, (title, body) in enumerate(rows):
        y = 0.85 + index * 1.15
        add_round(slide, 0.40, y, 4.30, 0.98, NAVY, NAVY, title, WHITE, 16, True, radius=0.08)
        add_round(slide, 4.85, y, 8.05, 0.98, WHITE, LINE, body, INK, 18, False, radius=0.08)
    return slide


def slide_dashboard(prs):
    slide = content_slide(prs, "Six counts, then one call.")
    counts = ["Dialled", "Connected", "Spoke", "Visit yes", "Visit no", "Needs time"]
    width = 1.95
    gap = 0.12
    for index, label in enumerate(counts):
        add_round(
            slide,
            0.40 + index * (width + gap),
            1.05,
            width,
            1.15,
            NAVY,
            NAVY,
            label,
            WHITE,
            15,
            True,
            radius=0.08,
        )
    flow = Flow(slide, 16)
    flow.y = 2.85
    flow.across(
        [
            ("step", "Six counts", True, 18),
            ("decision", "Search the list", True, 18),
            ("remember", "Open one call", True, 18),
        ],
        height=0.95,
        gap=0.28,
    )
    _note(slide, "A name-only call stays off the list. The price shown is Sarvam only.", 4.40)
    return slide


def slide_next(prs):
    slide = content_slide(prs, "The review call stays in the browser.")
    cards = [
        ("The review call", "The customer answers on the microphone. This is the call that is reviewed today."),
        ("A phone line, later", "A phone line can use this same script. It is not a second agent."),
    ]
    for index, (title, body) in enumerate(cards):
        add_round(
            slide,
            0.40 + index * 6.40,
            1.70,
            6.15,
            3.80,
            WHITE,
            "4F81BD",
            body,
            INK,
            20,
            False,
            title,
            radius=0.08,
        )
    return slide


def build():
    prs = new_deck()
    builders = [
        slide_title,
        slide_stages,
        slide_greeting,
        slide_visit,
        slide_turn,
        slide_sentences,
        slide_model,
        slide_project,
        slide_memory,
        slide_dashboard,
        slide_next,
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
