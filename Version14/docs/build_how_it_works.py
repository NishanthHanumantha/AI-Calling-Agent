"""Build the Version 14 stakeholder report and its four flowcharts.

Run from the repository root:

    venv\\Scripts\\python.exe Version14\\docs\\build_how_it_works.py
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = Path(__file__).resolve().parent
FIG_DIR = OUT_DIR / "figures"
DOCX = ROOT / "Version14" / "How_the_AI_Agent_Works_3Dec2026.docx"

PAPER = (247, 245, 241)
NAVY = (27, 58, 75)
TEAL = (31, 111, 120)
CREAM = (244, 230, 195)
CREAM_EDGE = (168, 132, 62)
GREEN = (26, 122, 72)
ROSE = (176, 84, 102)
SLATE = (70, 78, 92)
INK = (32, 36, 40)
WHITE = (255, 255, 255)
LINE = (176, 168, 156)
SOFT = (232, 228, 220)

FONT_PATH = Path(r"C:\Windows\Fonts\calibri.ttf")
BOLD_PATH = Path(r"C:\Windows\Fonts\calibrib.ttf")


def font(size, bold=False):
    return ImageFont.truetype(str(BOLD_PATH if bold else FONT_PATH), size)


class Figure:
    """A portrait flowchart. Boxes are placed down the page, then the canvas is cropped."""

    def __init__(self, width=1580):
        self.w = width
        self.im = Image.new("RGB", (width, 3200), PAPER)
        self.d = ImageDraw.Draw(self.im)
        self.y = 28
        self.body = font(34)
        self.bold = font(34, True)
        self.small = font(24)
        self.small_bold = font(24, True)
        self.tiny = font(22)

    def wrap(self, text, face, width):
        lines, cur = [], ""
        for word in text.split():
            trial = word if not cur else f"{cur} {word}"
            if face.getlength(trial) <= width:
                cur = trial
            else:
                if cur:
                    lines.append(cur)
                cur = word
        if cur:
            lines.append(cur)
        return lines or [""]

    def _text(self, lines, face, fill, box, line_h):
        left, top, right, bottom = box
        height = len(lines) * line_h
        y = top + (bottom - top - height) / 2
        for line in lines:
            width = face.getlength(line)
            x = left + (right - left - width) / 2
            self.d.text((x, y), line, font=face, fill=fill)
            y += line_h

    def gap(self, n=18):
        self.y += n

    def arrow(self, x, y0, y1, label=""):
        if y1 < y0 + 8:
            return
        self.d.line((x, y0, x, y1 - 12), fill=SLATE, width=3)
        self.d.polygon(
            [(x - 8, y1 - 14), (x + 8, y1 - 14), (x, y1)],
            fill=SLATE,
        )
        if label:
            face = self.small_bold
            pad = 10
            tw = face.getlength(label)
            self.d.rounded_rectangle(
                (x + 14, (y0 + y1) / 2 - 16, x + 22 + tw + pad, (y0 + y1) / 2 + 16),
                radius=8,
                fill=WHITE,
                outline=LINE,
            )
            self.d.text((x + 20, (y0 + y1) / 2 - 14), label, font=face, fill=NAVY)

    def drop_to(self, fork_y, entries, box_top, stem_x=None):
        """Draw a fork above the boxes. Labels sit in the gap, not on the box text."""
        stem_x = self.w // 2 if stem_x is None else stem_x
        rail = fork_y + 14
        xs = [x for x, _ in entries]
        self.d.line((stem_x, fork_y, stem_x, rail), fill=SLATE, width=3)
        self.d.line((min(xs), rail, max(xs), rail), fill=SLATE, width=3)
        face = self.small_bold
        for cx, label in entries:
            self.d.line((cx, rail, cx, box_top - 12), fill=SLATE, width=3)
            self.d.polygon(
                [(cx - 8, box_top - 14), (cx + 8, box_top - 14), (cx, box_top - 2)],
                fill=SLATE,
            )
            tw = face.getlength(label)
            pill_top = rail + 10
            self.d.rounded_rectangle(
                (cx - tw / 2 - 10, pill_top, cx + tw / 2 + 10, pill_top + 30),
                radius=8,
                fill=WHITE,
                outline=LINE,
            )
            self.d.text((cx - tw / 2, pill_top + 2), label, font=face, fill=NAVY)

    def box(self, x, y, w, h, fill, text, ink=WHITE, outline=None, dashed=False, face=None):
        face = face or self.body
        outline = outline or fill
        shadow = (x + 4, y + 5, x + w + 4, y + h + 5)
        self.d.rounded_rectangle(shadow, radius=16, fill=SOFT)
        if dashed:
            self.d.rounded_rectangle((x, y, x + w, y + h), radius=16, fill=WHITE, outline=PAPER)
            self._dash_round(x, y, w, h, outline)
        else:
            self.d.rounded_rectangle((x, y, x + w, y + h), radius=16, fill=fill, outline=outline, width=2)
        lines = self.wrap(text, face, w - 36)
        self._text(lines, face, ink, (x + 12, y + 8, x + w - 12, y + h - 8), 42 if face == self.body or face == self.bold else 30)
        return y + h

    def _dash_round(self, x, y, w, h, color):
        """A dashed border, drawn as a rounded rectangle in short strokes."""
        self.d.rounded_rectangle((x, y, x + w, y + h), radius=16, outline=color, width=3)
        # Break the outline with paper gaps so the stroke reads as dashed.
        gap, dash = 10, 16
        for i in range(0, w, dash + gap):
            self.d.line((x + i + dash, y, min(x + i + dash + gap, x + w - 16), y), fill=WHITE, width=5)
            self.d.line((x + i + dash, y + h, min(x + i + dash + gap, x + w - 16), y + h), fill=WHITE, width=5)
        for i in range(0, h, dash + gap):
            self.d.line((x, y + i + dash, x, min(y + i + dash + gap, y + h - 16)), fill=WHITE, width=5)
            self.d.line((x + w, y + i + dash, x + w, min(y + i + dash + gap, y + h - 16)), fill=WHITE, width=5)

    def measure(self, text, width, face=None):
        face = face or self.body
        lines = self.wrap(text, face, width - 36)
        return max(92, 28 + len(lines) * 42)

    def center(self, kind, text, width=1040):
        styles = {
            "navy": (NAVY, WHITE, None, False),
            "teal": (TEAL, WHITE, None, False),
            "green": (GREEN, WHITE, None, False),
            "rose": (ROSE, WHITE, None, False),
            "cream": (CREAM, INK, CREAM_EDGE, False),
            "slate": (SLATE, WHITE, None, False),
            "dash": (WHITE, INK, NAVY, True),
        }
        fill, ink, outline, dashed = styles[kind]
        x = (self.w - width) // 2
        h = self.measure(text, width)
        bottom = self.box(x, self.y, width, h, fill, text, ink, outline, dashed)
        cx = self.w // 2
        top = self.y
        self.y = bottom
        return cx, top, bottom

    def legend(self):
        items = [
            (NAVY, "Start or close"),
            (TEAL, "Our script"),
            (CREAM, "A decision"),
            (GREEN, "Spoken line"),
            (ROSE, "Language model"),
            (SLATE, "A Sarvam service"),
        ]
        x = 36
        y = self.y
        face = self.tiny
        for color, label in items:
            self.d.rounded_rectangle((x, y + 4, x + 22, y + 26), radius=4, fill=color)
            self.d.text((x + 30, y), label, font=face, fill=INK)
            x += 30 + face.getlength(label) + 28
        self.d.rounded_rectangle((x, y + 4, x + 22, y + 26), radius=4, outline=NAVY, width=2)
        self.d.text((x + 30, y), "Phone path, later", font=face, fill=INK)
        self.y = y + 44
        self.d.line((36, self.y, self.w - 36, self.y), fill=LINE, width=2)
        self.y += 22

    def save(self, path):
        cropped = self.im.crop((0, 0, self.w, min(self.im.height, self.y + 28)))
        path.parent.mkdir(parents=True, exist_ok=True)
        cropped.save(path, "PNG", optimize=True)
        return path


def figure_turn(path):
    fig = Figure()
    fig.legend()
    fig.center("navy", "The customer speaks.")
    fig.gap(28)
    left_w, right_w, gutter = 700, 700, 40
    total = left_w + gutter + right_w
    x0 = (fig.w - total) // 2
    y = fig.y
    left = "The review call uses the browser microphone. No number is dialed."
    right = "Later, Exotel rings one number and carries the sound. It passes the dialed number through. It does not choose the words."
    h = max(fig.measure(left, left_w), fig.measure(right, right_w, fig.body))
    fig.box(x0, y, left_w, h, TEAL, left)
    fig.box(x0 + left_w + gutter, y, right_w, h, WHITE, right, INK, NAVY, dashed=True)
    fig.y = y + h
    merge_y = fig.y + 36
    fig.arrow(x0 + left_w // 2, y + h, merge_y)
    fig.arrow(x0 + left_w + gutter + right_w // 2, y + h, merge_y)
    fig.d.line(
        (x0 + left_w // 2, merge_y, x0 + left_w + gutter + right_w // 2, merge_y),
        fill=SLATE,
        width=3,
    )
    fig.y = merge_y
    fig.arrow(fig.w // 2, fig.y, fig.y + 36)
    fig.y += 36
    fig.center(
        "slate",
        "Saaras turns the voice into words after 0.45 seconds of speech. The name is transcribed. Any other turn is translated into text.",
    )
    fig.gap(16)
    fig.arrow(fig.w // 2, fig.y, fig.y + 36)
    fig.y += 36
    fig.center("cream", "Does the script already have this sentence?")
    fork = fig.y
    yes = "Yes. The written line is spoken. The language model is not called."
    no = "No. Sarvam 105B writes one sentence from the facts it was given."
    h = max(fig.measure(yes, left_w), fig.measure(no, right_w))
    y = fork + 96
    fig.drop_to(fork, [(x0 + left_w // 2, "Yes"), (x0 + left_w + gutter + right_w // 2, "No")], y)
    fig.box(x0, y, left_w, h, GREEN, yes)
    fig.box(x0 + left_w + gutter, y, right_w, h, ROSE, no)
    fig.y = y + h
    join = fig.y + 40
    fig.arrow(x0 + left_w // 2, y + h, join)
    fig.arrow(x0 + left_w + gutter + right_w // 2, y + h, join)
    fig.d.line((x0 + left_w // 2, join, x0 + left_w + gutter + right_w // 2, join), fill=SLATE, width=3)
    fig.y = join
    fig.arrow(fig.w // 2, fig.y, fig.y + 36)
    fig.y += 36
    fig.center("cream", "Has the customer named a language other than English?")
    fork = fig.y
    en = "English. Bulbul speaks the line. The speaker is Ishita, at an even pace."
    other = "Named language. Sarvam Translate prepares the line, then Bulbul speaks Hindi, Kannada, Tamil, Telugu, or Malayalam."
    h = max(fig.measure(en, left_w), fig.measure(other, right_w))
    y = fork + 96
    fig.drop_to(fork, [(x0 + left_w // 2, "English"), (x0 + left_w + gutter + right_w // 2, "Other language")], y)
    fig.box(x0, y, left_w, h, SLATE, en)
    fig.box(x0 + left_w + gutter, y, right_w, h, SLATE, other)
    join = y + h + 36
    fig.arrow(x0 + left_w // 2, y + h, join)
    fig.arrow(x0 + left_w + gutter + right_w // 2, y + h, join)
    fig.d.line((x0 + left_w // 2, join, x0 + left_w + gutter + right_w // 2, join), fill=SLATE, width=3)
    fig.y = join
    fig.arrow(fig.w // 2, fig.y, fig.y + 32)
    fig.y += 32
    note = "If Bulbul returns no audio, Neerja speaks the English line. Neerja is the backup voice."
    fig.center("dash", note, width=1040)
    fig.gap(16)
    fig.arrow(fig.w // 2, fig.y, fig.y + 32)
    fig.y += 32
    fig.center("navy", "The customer hears one line, then the next turn begins.")
    fig.save(path)


def figure_script(path):
    fig = Figure()
    fig.legend()
    fig.center(
        "navy",
        "A call moves in this order: greeting, name, part of Bengaluru, configuration, purpose, place, one project, questions, then one site visit.",
    )
    fig.gap(16)
    fig.arrow(fig.w // 2, fig.y, fig.y + 32)
    fig.y += 32
    face = fig.small_bold
    rows = [
        ["Greeting", "Name", "North, East, or South", "Configuration", "Purpose"],
        ["Place", "One project offer", "Questions", "One site visit"],
    ]
    for line in rows:
        widths = [face.getlength(chip) + 36 for chip in line]
        span = sum(widths) + 12 * (len(line) - 1)
        x = (fig.w - span) // 2
        y = fig.y
        for chip, width in zip(line, widths):
            fig.d.rounded_rectangle((x, y, x + width, y + 46), radius=14, fill=TEAL)
            tw = face.getlength(chip)
            fig.d.text((x + (width - tw) / 2, y + 8), chip, font=face, fill=WHITE)
            x += width + 12
        fig.y = y + 60
    fig.arrow(fig.w // 2, fig.y, fig.y + 32)
    fig.y += 32
    fig.center("cream", "Does the script own this turn?")
    fork = fig.y
    left_w, right_w, gutter = 720, 720, 36
    x0 = (fig.w - (left_w + gutter + right_w)) // 2
    yes = "Yes. It speaks the written line. The model is not called. It owns the next question, a yes or no to the offer, purpose, price, location, size, the floor plan, and any detail that is not stored."
    no = "No. It loads the project card from the approved spreadsheet, then the brochure passages for the projects in focus. At most four passages, capped at 2,200 characters. Only then may the model speak."
    h = max(fig.measure(yes, left_w), fig.measure(no, right_w))
    y = fork + 96
    fig.drop_to(fork, [(x0 + left_w // 2, "Yes"), (x0 + left_w + gutter + right_w // 2, "No")], y)
    fig.box(x0, y, left_w, h, GREEN, yes)
    fig.box(x0 + left_w + gutter, y, right_w, h, ROSE, no)
    fig.y = y + h + 28
    fig.center(
        "teal",
        "Three other exits sit beside that choice. A clear no closes the call. A request to wait holds the call. A later call with the same number skips every step already stored.",
        width=1480,
    )
    fig.gap(16)
    fig.arrow(fig.w // 2, fig.y, fig.y + 32)
    fig.y += 32
    fig.center("navy", "The turn ends with one spoken line, and the script keeps its place in the call.")
    fig.save(path)


def figure_model(path):
    fig = Figure()
    fig.legend()
    fig.center("navy", "The script has no written line for this turn.")
    fig.gap(10)
    fig.arrow(fig.w // 2, fig.y, fig.y + 26)
    fig.y += 26
    fig.center("cream", "Which kind of gap is it?")
    fork = fig.y
    left_w, right_w, gutter = 730, 730, 36
    x0 = (fig.w - (left_w + gutter + right_w)) // 2
    left_cx = x0 + left_w // 2
    right_cx = x0 + left_w + gutter + right_w // 2
    left = "A project question the card does not answer. The model is given the rules, the customer's words, the stage, known preferences, the last question, the project card, and the brochure excerpts."
    right = "A remark the script does not own. The model is given the customer's words only. It is not given the brochure. The reply may not ask a question, name a price, or name a project that was not selected."
    h = max(fig.measure(left, left_w), fig.measure(right, right_w))
    y = fork + 96
    fig.drop_to(fork, [(left_cx, "Project question"), (right_cx, "Other remark")], y)
    fig.box(x0, y, left_w, h, TEAL, left)
    fig.box(x0 + left_w + gutter, y, right_w, h, TEAL, right)

    q = "Amenities only: does the brochure passage support them?"
    qh = fig.measure(q, left_w)
    q_top = y + h + 40
    fig.arrow(left_cx, y + h, q_top)
    fig.box(x0, q_top, left_w, qh, CREAM, q, INK, CREAM_EDGE)

    stop = "The spoken line is: The amenity details are not confirmed. The model is not called."
    stop_w = 460
    sh = fig.measure(stop, stop_w)
    stop_top = q_top + qh + 78
    stop_cx = x0 + stop_w // 2
    support_x = x0 + left_w - 16
    rail = q_top + qh + 16
    fig.d.line((left_cx, q_top + qh, left_cx, rail), fill=SLATE, width=3)
    fig.d.line((stop_cx, rail, support_x, rail), fill=SLATE, width=3)
    fig.arrow(stop_cx, rail, stop_top, "Not supported")
    fig.d.line((support_x, rail, support_x, stop_top), fill=SLATE, width=3)
    face = fig.small_bold
    label = "Supported"
    tw = face.getlength(label)
    fig.d.rounded_rectangle(
        (support_x - tw / 2 - 10, rail + 8, support_x + tw / 2 + 10, rail + 38),
        radius=8,
        fill=WHITE,
        outline=LINE,
    )
    fig.d.text((support_x - tw / 2, rail + 10), label, font=face, fill=NAVY)
    fig.box(x0, stop_top, stop_w, sh, GREEN, stop)

    model = "Sarvam 105B writes the spoken answer. On a later call, a short note of the previous call is included. The focus is the accepted project. An offer that was not accepted is not the focus."
    mw = 1480
    mh = fig.measure(model, mw)
    model_top = stop_top + sh + 36
    join_y = model_top - 16
    fig.d.line((support_x, stop_top, support_x, join_y), fill=SLATE, width=3)
    fig.d.line((right_cx, y + h, right_cx, join_y), fill=SLATE, width=3)
    fig.d.line((support_x, join_y, right_cx, join_y), fill=SLATE, width=3)
    fig.arrow(fig.w // 2, join_y, model_top)
    mx = (fig.w - mw) // 2
    fig.box(mx, model_top, mw, mh, ROSE, model)
    fig.y = model_top + mh
    fig.gap(14)
    fig.arrow(fig.w // 2, fig.y, fig.y + 30)
    fig.y += 30
    fig.center(
        "teal",
        "The script then checks the answer. It drops a sentence that invents a discount, a percent, an amenity, a floor plan, or a size. An empty or unsafe answer becomes a written fallback. If the answer repeats the previous line, the script asks the next question instead.",
        width=1480,
    )
    fig.gap(14)
    fig.arrow(fig.w // 2, fig.y, fig.y + 30)
    fig.y += 30
    fig.center("green", "The customer hears one checked line.")
    fig.save(path)


def figure_project(path):
    fig = Figure()
    fig.legend()
    fig.center(
        "teal",
        "The script stores the part of Bengaluru, the place, the bedroom count, and any budget the customer has given. A misspelled catalog place is corrected before the match.",
        width=1480,
    )
    fig.gap(14)
    fig.arrow(fig.w // 2, fig.y, fig.y + 30)
    fig.y += 30
    fig.center("cream", "How many approved projects still fit?")
    fork = fig.y
    fig.gap(56)
    labels = ["More than two", "Two", "One", "None"]
    texts = [
        "No place yet. Ask which of those places is closer. Those projects stay pending.",
        "Say both starting prices, then ask which one, or both.",
        "Offer that one project, and wait for a yes.",
        "Mention the nearest project. The sales advisor can look further.",
    ]
    n = 4
    gap = 16
    bw = (fig.w - 72 - gap * (n - 1)) // n
    x = 36
    y = fig.y
    heights = [fig.measure(t, bw, fig.small) for t in texts]
    # Use body font measure via small for narrower columns.
    h = max(heights) + 56
    centers = []
    for label, text in zip(labels, texts):
        fig.d.rounded_rectangle((x + 4, y + 5, x + bw + 4, y + h + 5), radius=16, fill=SOFT)
        fig.d.rounded_rectangle((x, y + 52, x + bw, y + h), radius=16, fill=TEAL)
        fig.d.rounded_rectangle((x, y, x + bw, y + 58), radius=12, fill=CREAM, outline=CREAM_EDGE)
        tw = fig.small_bold.getlength(label)
        fig.d.text((x + (bw - tw) / 2, y + 14), label, font=fig.small_bold, fill=INK)
        lines = fig.wrap(text, fig.small, bw - 28)
        ty = y + 74
        for line in lines:
            lw = fig.small.getlength(line)
            fig.d.text((x + (bw - lw) / 2, ty), line, font=fig.small, fill=WHITE)
            ty += 30
        centers.append(x + bw // 2)
        x += bw + gap
    fig.d.line((fig.w // 2, fork, fig.w // 2, y), fill=SLATE, width=3)
    fig.d.line((centers[0], y, centers[-1], y), fill=SLATE, width=3)
    for cx in centers:
        fig.d.line((cx, y, cx, y + 8), fill=SLATE, width=3)
    fig.y = y + h + 28
    fig.arrow(centers[2], fig.y - 28, fig.y + 8)
    fig.y += 8
    fig.center("cream", "Did the customer accept that one project?", width=980)
    fork = fig.y
    left_w, right_w, gutter = 730, 730, 36
    x0 = (fig.w - (left_w + gutter + right_w)) // 2
    yes = "Yes. This includes “interested to know about it” and “sounds good”. The project becomes active and its brochure opens."
    no = "Not yet, or they asked a separate question. The project stays pending. A question such as amenities does not count as a yes."
    h = max(fig.measure(yes, left_w), fig.measure(no, right_w))
    y = fork + 96
    fig.drop_to(fork, [(x0 + left_w // 2, "Yes"), (x0 + left_w + gutter + right_w // 2, "Not a yes")], y)
    fig.box(x0, y, left_w, h, GREEN, yes)
    fig.box(x0 + left_w + gutter, y, right_w, h, TEAL, no)
    fig.y = y + h + 24
    fig.center(
        "navy",
        "On a later call, an open project continues, an offer that was only pending is offered again, a deferred visit returns to the visit question, and a booked visit or a clear no is said once.",
        width=1480,
    )
    fig.save(path)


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


def add_figure(doc, path, caption):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(2)
    run = p.add_run()
    run.add_picture(str(path), width=Inches(6.45))
    cap = doc.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap.paragraph_format.space_after = Pt(10)
    r = cap.add_run(caption)
    _set_run_font(r, size=10, italic=True, color=(70, 78, 92))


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


def build_doc(figures):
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
        "A phone line can use the same script later. The slides and the code explanation will be prepared from this note.",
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

    add_heading(doc, "2. How a turn works, without a phone line")
    add_body(
        doc,
        "Each turn is the same path. The customer speaks, the words are recovered, the script answers if it can, "
        "and one voice speaks the chosen line. Figure 1 shows that path. The review call is the solid path on the left. "
        "The phone path is the dashed path on the right. Both paths meet at the same script.",
    )
    add_figure(
        doc,
        figures["turn"],
        "Figure 1. One turn. The browser is the review call. Exotel is the later phone path into the same script.",
    )
    add_body(
        doc,
        "On the review page the browser records the microphone. A short gate of 0.45 seconds treats that sound as speech. "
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
    add_body(
        doc,
        "Exotel, when it is connected, places the call and opens a live audio socket. It passes the dialed number "
        "into the same script and the same voice. It does not choose the words. The review page does not dial, and a "
        "review call has no number, so it always starts as a first call. A phone call can continue a known customer "
        "because the number is present.",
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
            [
                "Phone, later",
                "Exotel",
                "Rings one number, carries the sound, and passes the dialed number to the same script.",
                "It does not choose the words. The review page does not dial.",
            ],
        ],
        [1.25, 1.55, 2.15, 1.7],
    )
    add_body(
        doc,
        "After the call, a separate judge may score the saved conversation. That judge is Anthropic Claude Opus "
        "(claude-opus-5-5). It never speaks on the call, so it is not part of Figure 1.",
    )

    add_heading(doc, "3. How the script chooses the sentence")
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
    add_figure(
        doc,
        figures["script"],
        "Figure 2. The script speaks first. Facts are fetched only when the script has no line.",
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
        figures["model"],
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
        figures["project"],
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
        "The review call remains the browser. The phone path is the Exotel connection in Figure 1, using the same "
        "script rather than a second agent. A slide deck and a code explanation will be prepared from this document. "
        "Offline tests lock the rule that the script speaks first.",
    )

    core = doc.core_properties
    core.title = "How the SOBHA Bengaluru AI calling agent works"
    core.subject = "Version 14 stakeholder report, 3 December 2026"
    core.category = "Stakeholder report"
    doc.save(DOCX)
    return DOCX


def main():
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    figures = {
        "turn": FIG_DIR / "figure1_one_turn.png",
        "script": FIG_DIR / "figure2_script.png",
        "model": FIG_DIR / "figure3_model.png",
        "project": FIG_DIR / "figure4_project.png",
    }
    figure_turn(figures["turn"])
    figure_script(figures["script"])
    figure_model(figures["model"])
    figure_project(figures["project"])
    path = build_doc(figures)
    print(path)
    for name, fig in figures.items():
        print(name, fig, fig.stat().st_size)


if __name__ == "__main__":
    main()
