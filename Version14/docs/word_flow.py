"""Editable Word flowcharts. Each box is a shape whose words and fill can be changed in Word."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from lxml import etree

EMU = 914400
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
WP = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
WPS = "http://schemas.microsoft.com/office/word/2010/wordprocessingShape"
WPG = "http://schemas.microsoft.com/office/word/2010/wordprocessingGroup"
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"

FONT_PATH = Path(r"C:\Windows\Fonts\calibri.ttf")
BOLD_PATH = Path(r"C:\Windows\Fonts\calibrib.ttf")

# fill, outline, text
KINDS = {
    "navy": ("1B3A4B", "153044", "FFFFFF"),
    "indigo": ("3E4C8A", "2E3A6E", "FFFFFF"),
    "teal": ("1F7A72", "186860", "FFFFFF"),
    "cream": ("F6E7C1", "C4A15A", "1B3A4B"),
    "green": ("1E7A46", "16643A", "FFFFFF"),
    "rose": ("B85C6A", "9A4A58", "FFFFFF"),
    "blue": ("3A5F8A", "2E4C70", "FFFFFF"),
    "violet": ("6E5A9A", "5A4880", "FFFFFF"),
    "slate": ("4E5968", "3E4754", "FFFFFF"),
    "backup": ("E8EEF4", "8AA0B4", "1B3A4B"),
    "pill": ("FFFFFF", "C4A15A", "1B3A4B"),
}

LEGEND = (
    ("navy", "Start or close"),
    ("indigo", "Agent"),
    ("teal", "Script"),
    ("cream", "Decision"),
    ("green", "Spoken line"),
    ("rose", "Language model"),
    ("blue", "Hearing"),
    ("violet", "Translation"),
    ("slate", "Voice"),
)

_DOC_ID = 1


def inches(value):
    return int(round(value * EMU))


def _font(size, bold=False):
    return ImageFont.truetype(str(BOLD_PATH if bold else FONT_PATH), size)


def _wrap(text, face, width_pt):
    lines, cur = [], ""
    for word in text.split():
        trial = word if not cur else f"{cur} {word}"
        if face.getlength(trial) <= width_pt:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines or [""]


def _el(ns, tag, attrib=None):
    return etree.Element(f"{{{ns}}}{tag}", attrib or {})


def _w(tag, attrib=None):
    """WordprocessingML attributes belong in the w namespace. Bare attributes make Word refuse the file."""
    namespaced = {f"{{{W}}}{key}": value for key, value in (attrib or {}).items()}
    return _el(W, tag, namespaced)


class Flow:
    """One flowchart, stored as shapes in a single Word group."""

    def __init__(self, name, width=6.5):
        self.name = name
        self.w = inches(width)
        self.y = inches(0.06)
        self.records = []
        self._cols = None

    def _h(self, text, width, pt, bold):
        inner = max(20, (width / EMU) * 72 - 14)
        lines = _wrap(text, _font(pt, bold), inner)
        return max(inches(0.38), inches((8 + len(lines) * pt * 1.16) / 72))

    def legend(self):
        face = _font(14, True)
        sw = inches(0.32)
        row_h = inches(0.40)
        x = inches(0.04)
        y = self.y
        for kind, label in LEGEND:
            label_w = inches(face.getlength(label) / 72 + 0.28)
            if x + sw + label_w > self.w - inches(0.04):
                x = inches(0.04)
                y += row_h
            self._box(kind, x, y + inches(0.05), sw, sw, "", 14, True, radius=6000, shadow=False)
            self._box(
                "pill",
                x + sw + inches(0.06),
                y + inches(0.04),
                label_w,
                inches(0.36),
                label,
                14,
                True,
                radius=0,
                shadow=False,
                fill=False,
            )
            x += sw + label_w + inches(0.08)
        self.y = y + row_h + inches(0.02)
        self.line(inches(0.04), self.y, self.w - inches(0.04), self.y, arrow=False)
        self.y += inches(0.14)

    def full(self, kind, text, pt=12, bold=False, width=None):
        width = self.w if width is None else width
        height = self._h(text, width, pt, bold or kind == "cream")
        x = (self.w - width) // 2
        self._box(kind, x, self.y, width, height, text, pt, bold or kind == "cream")
        self.y += height
        return x, self.y - height, height

    def down(self, gap=0.18):
        y0 = self.y
        y1 = self.y + inches(gap)
        self.line(self.w // 2, y0, self.w // 2, y1)
        self.y = y1

    def _box(self, kind, x, y, w, h, text, pt, bold, radius=14000, shadow=True, fill=True):
        fill_hex, line_hex, text_hex = KINDS[kind]
        self.records.append(
            {
                "z": 2,
                "kind": "box",
                "x": x,
                "y": y,
                "w": w,
                "h": h,
                "text": text,
                "pt": pt,
                "bold": bold,
                "fill": fill_hex if fill else None,
                "line": line_hex if fill else None,
                "ink": text_hex,
                "radius": radius,
                "shadow": shadow and fill,
            }
        )

    def line(self, x0, y0, x1, y1, arrow=True):
        self.records.append(
            {
                "z": 1,
                "kind": "line",
                "x0": x0,
                "y0": y0,
                "x1": x1,
                "y1": y1,
                "arrow": arrow,
            }
        )

    def pill(self, cx, y, text):
        face = _font(11, True)
        w = inches(face.getlength(text) / 72 + 0.22)
        h = inches(0.30)
        self._box("pill", cx - w // 2, y, w, h, text, 11, True, radius=18000, shadow=False)
        return w

    def fork(self, pairs, stem=True):
        """pairs: (kind, text, label) for each column. Places them under the cursor.

        A blank label draws the branch without a pill. stem=False starts the split
        at the top of the figure, with no line hanging above it.
        """
        gap = inches(0.16)
        n = len(pairs)
        col = (self.w - gap * (n - 1)) // n
        heights = [self._h(text, col, 12, kind == "cream") for kind, text, _ in pairs]
        height = max(heights)
        top = self.y + inches(0.46 if stem else 0.28)
        centers = []
        for i, (kind, text, label) in enumerate(pairs):
            x = i * (col + gap)
            cx = x + col // 2
            centers.append(cx)
            self._box(kind, x, top, col, height, text, 12, kind == "cream")
        rail = self.y + inches(0.16 if stem else 0)
        if stem:
            self.line(self.w // 2, self.y, self.w // 2, rail, arrow=False)
        self.line(centers[0], rail, centers[-1], rail, arrow=False)
        for cx, (_, _, label) in zip(centers, pairs):
            self.line(cx, rail, cx, top)
            if label:
                self.pill(cx, rail + inches(0.02), label)
        self._cols = centers
        self.y = top + height
        return centers

    def join(self):
        centers = self._cols
        join = self.y + inches(0.20)
        for cx in centers:
            self.line(cx, self.y, cx, join)
        self.line(centers[0], join, centers[-1], join, arrow=False)
        self.y = join
        self.down(0.16)

    def across(self, items, pt=11):
        """items: (kind, text). One horizontal row, with an arrow between boxes."""
        n = len(items)
        gap = inches(0.24)
        col = (self.w - gap * (n - 1)) // n
        heights = []
        for kind, text in items:
            heights.append(self._h(text, col, pt, kind in ("cream", "navy")))
        height = max(heights)
        y = self.y
        for i, (kind, text) in enumerate(items):
            x = i * (col + gap)
            self._box(kind, x, y, col, height, text, pt, kind in ("cream", "navy"))
            if i < n - 1:
                mid = y + height // 2
                self.line(x + col, mid, x + col + gap, mid)
        self.y = y + height

    def chips(self, rows):
        face = _font(12, True)
        for row in rows:
            widths = [inches(face.getlength(chip) / 72 + 0.36) for chip in row]
            span = sum(widths) + inches(0.1) * (len(row) - 1)
            x = (self.w - span) // 2
            y = self.y
            h = inches(0.40)
            for chip, width in zip(row, widths):
                self._box("teal", x, y, width, h, chip, 12, True, radius=18000, shadow=False)
                x += width + inches(0.1)
            self.y = y + h + inches(0.1)

    def cards(self, items):
        """items: (title, body). Returns the center x of each card."""
        gap = inches(0.1)
        n = len(items)
        col = (self.w - gap * (n - 1)) // n
        bodies = [self._h(body, col, 11, False) for _, body in items]
        body_h = max(bodies)
        header = inches(0.40)
        total = header + body_h
        y = self.y
        centers = []
        for i, (title, body) in enumerate(items):
            x = i * (col + gap)
            self._box("cream", x, y, col, header, title, 12, True, radius=8000, shadow=False)
            self._box("teal", x, y + header, col, body_h, body, 11, False, radius=8000, shadow=False)
            centers.append(x + col // 2)
        rail = self.y
        # The caller draws the rail into y. Cards start at self.y.
        self.y = y + total
        self._card_top = y
        self._card_centers = centers
        return centers

    def height(self):
        bottom = self.y
        for rec in self.records:
            if rec["kind"] == "box":
                bottom = max(bottom, rec["y"] + rec["h"])
            else:
                bottom = max(bottom, rec["y0"], rec["y1"])
        return bottom + inches(0.08)

    def drawing(self):
        global _DOC_ID
        _DOC_ID += 1
        height = self.height()
        width = self.w
        drawing = _el(W, "drawing")
        inline = _el(WP, "inline", {"distT": "0", "distB": "0", "distL": "0", "distR": "0"})
        drawing.append(inline)
        inline.append(_el(WP, "extent", {"cx": str(width), "cy": str(height)}))
        inline.append(_el(WP, "effectExtent", {"l": "0", "t": "0", "r": "0", "b": "0"}))
        inline.append(_el(WP, "docPr", {"id": str(_DOC_ID), "name": self.name}))
        graphic = etree.Element(f"{{{A}}}graphic", nsmap={"a": A})
        inline.append(_el(WP, "cNvGraphicFramePr"))
        inline.append(graphic)
        data = _el(A, "graphicData", {"uri": WPG})
        graphic.append(data)
        group = _el(WPG, "wgp")
        data.append(group)
        group.append(_el(WPG, "cNvGrpSpPr"))
        props = _el(WPG, "grpSpPr")
        xfrm = _el(A, "xfrm")
        xfrm.append(_el(A, "off", {"x": "0", "y": "0"}))
        xfrm.append(_el(A, "ext", {"cx": str(width), "cy": str(height)}))
        xfrm.append(_el(A, "chOff", {"x": "0", "y": "0"}))
        xfrm.append(_el(A, "chExt", {"cx": str(width), "cy": str(height)}))
        props.append(xfrm)
        group.append(props)
        back = self._shape_xml(
            {
                "kind": "box",
                "x": 0,
                "y": 0,
                "w": width,
                "h": height,
                "text": "",
                "pt": 12,
                "bold": False,
                "fill": "F7F5F1",
                "line": "E4DDD2",
                "ink": "202428",
                "radius": 6000,
                "shadow": False,
            }
        )
        group.append(back)
        for rec in sorted(self.records, key=lambda item: item["z"]):
            group.append(self._shape_xml(rec))
        return drawing

    def _shape_xml(self, rec):
        if rec["kind"] == "line":
            return self._line_xml(rec)
        wsp = _el(WPS, "wsp")
        wsp.append(_el(WPS, "cNvSpPr", {"txBox": "1"}))
        sp = _el(WPS, "spPr")
        xfrm = _el(A, "xfrm")
        xfrm.append(_el(A, "off", {"x": str(rec["x"]), "y": str(rec["y"])}))
        xfrm.append(_el(A, "ext", {"cx": str(rec["w"]), "cy": str(rec["h"])}))
        sp.append(xfrm)
        geom = _el(A, "prstGeom", {"prst": "roundRect"})
        av = _el(A, "avLst")
        if rec["radius"]:
            av.append(_el(A, "gd", {"name": "adj", "fmla": f"val {rec['radius']}"}))
        geom.append(av)
        sp.append(geom)
        if rec["fill"]:
            fill = _el(A, "solidFill")
            fill.append(_el(A, "srgbClr", {"val": rec["fill"]}))
            sp.append(fill)
        else:
            sp.append(_el(A, "noFill"))
        ln = _el(A, "ln", {"w": "12700"} if rec["line"] else {})
        if rec["line"]:
            ink = _el(A, "solidFill")
            ink.append(_el(A, "srgbClr", {"val": rec["line"]}))
            ln.append(ink)
        else:
            ln.append(_el(A, "noFill"))
        sp.append(ln)
        if rec["shadow"]:
            effects = _el(A, "effectLst")
            shadow = _el(
                A,
                "outerShdw",
                {"blurRad": "50800", "dist": "25400", "dir": "2700000", "algn": "tl", "rotWithShape": "0"},
            )
            color = _el(A, "srgbClr", {"val": "1B3A4B"})
            color.append(_el(A, "alpha", {"val": "14000"}))
            shadow.append(color)
            effects.append(shadow)
            sp.append(effects)
        wsp.append(sp)
        if rec["text"]:
            txbx = _el(WPS, "txbx")
            content = _el(W, "txbxContent")
            p = _el(W, "p")
            ppr = _el(W, "pPr")
            ppr.append(_w("spacing", {"before": "0", "after": "0"}))
            ppr.append(_w("jc", {"val": "center" if rec["fill"] else "left"}))
            p.append(ppr)
            run = _el(W, "r")
            rpr = _el(W, "rPr")
            rpr.append(_w("rFonts", {"ascii": "Calibri", "hAnsi": "Calibri", "cs": "Calibri"}))
            if rec["bold"]:
                rpr.append(_el(W, "b"))
            half = str(int(rec["pt"] * 2))
            rpr.append(_w("sz", {"val": half}))
            rpr.append(_w("szCs", {"val": half}))
            rpr.append(_w("color", {"val": rec["ink"]}))
            run.append(rpr)
            text = _el(W, "t")
            text.text = rec["text"]
            run.append(text)
            p.append(run)
            content.append(p)
            txbx.append(content)
            wsp.append(txbx)
        body = _el(
            WPS,
            "bodyPr",
            {
                "wrap": "square",
                "lIns": "45720",
                "tIns": "36576",
                "rIns": "45720",
                "bIns": "36576",
                "anchor": "ctr",
                "anchorCtr": "0",
            },
        )
        body.append(_el(A, "noAutofit"))
        wsp.append(body)
        return wsp

    def _line_xml(self, rec):
        x0, y0, x1, y1 = rec["x0"], rec["y0"], rec["x1"], rec["y1"]
        left, top = min(x0, x1), min(y0, y1)
        cx = max(abs(x1 - x0), 9525)
        cy = max(abs(y1 - y0), 9525)
        if abs(x1 - x0) < 9525:
            left = x0 - 4762
        if abs(y1 - y0) < 9525:
            top = y0 - 4762
        flips = {}
        if x1 < x0:
            flips["flipH"] = "1"
        if y1 < y0:
            flips["flipV"] = "1"
        wsp = _el(WPS, "wsp")
        wsp.append(_el(WPS, "cNvCnPr"))
        sp = _el(WPS, "spPr")
        xfrm = _el(A, "xfrm", flips)
        xfrm.append(_el(A, "off", {"x": str(left), "y": str(top)}))
        xfrm.append(_el(A, "ext", {"cx": str(cx), "cy": str(cy)}))
        sp.append(xfrm)
        geom = _el(A, "prstGeom", {"prst": "straightConnector1"})
        geom.append(_el(A, "avLst"))
        sp.append(geom)
        ln = _el(A, "ln", {"w": "19050", "cap": "rnd"})
        ink = _el(A, "solidFill")
        ink.append(_el(A, "srgbClr", {"val": "4E5968"}))
        ln.append(ink)
        if rec["arrow"]:
            ln.append(_el(A, "tailEnd", {"type": "triangle", "w": "med", "len": "med"}))
        sp.append(ln)
        wsp.append(sp)
        wsp.append(_el(WPS, "bodyPr"))
        return wsp

    def preview(self, path):
        scale = 110 / EMU
        height = self.height()
        img = Image.new("RGB", (int(self.w * scale) + 8, int(height * scale) + 8), (247, 245, 241))
        draw = ImageDraw.Draw(img)

        def px(value):
            return int(value * scale)

        for rec in sorted(self.records, key=lambda item: item["z"]):
            if rec["kind"] == "line":
                draw.line(
                    (px(rec["x0"]), px(rec["y0"]), px(rec["x1"]), px(rec["y1"])),
                    fill=(78, 89, 104),
                    width=3,
                )
                continue
            if not rec["fill"]:
                fill = (247, 245, 241)
            else:
                fill = tuple(int(rec["fill"][i : i + 2], 16) for i in (0, 2, 4))
            draw.rounded_rectangle(
                (px(rec["x"]), px(rec["y"]), px(rec["x"] + rec["w"]), px(rec["y"] + rec["h"])),
                radius=8,
                fill=fill,
            )
            if rec["text"]:
                ink = tuple(int(rec["ink"][i : i + 2], 16) for i in (0, 2, 4))
                face = _font(max(10, int(rec["pt"] * scale * EMU / 72)), rec["bold"])
                # The preview font above is oversized. Use a point-sized face and wrap in preview pixels.
                face = _font(rec["pt"], rec["bold"])
                inner = px(rec["w"]) - 12
                # getlength is in px at font size == pt, while inner is preview px. Scale the measure.
                lines = _wrap(rec["text"], face, inner * 72 / (110 * rec["pt"]) * rec["pt"])
                # Simpler wrap against preview width: rebuild with a font whose px size matches preview.
                face = _font(max(8, int(rec["pt"] * 110 / 72)), rec["bold"])
                lines = _wrap(rec["text"], face, inner)
                line_h = face.size + 2
                block = len(lines) * line_h
                ty = px(rec["y"]) + max(2, (px(rec["h"]) - block) // 2)
                for line in lines:
                    tw = face.getlength(line)
                    draw.text((px(rec["x"]) + (px(rec["w"]) - tw) / 2, ty), line, font=face, fill=ink)
                    ty += line_h
        path.parent.mkdir(parents=True, exist_ok=True)
        img.save(path)


def figure_turn():
    flow = Flow("Figure 1")
    flow.legend()
    flow.full("navy", "The agent starts the outbound call.")
    flow.down()
    flow.full(
        "indigo",
        "The agent speaks the greeting. “Hi, this is Sobha Limited calling. "
        "I’m getting in touch about our residential projects in Bengaluru. "
        "Is now a good time for a quick call?”",
    )
    flow.down()
    flow.full("blue", "The customer answers on the microphone.")
    flow.down()
    flow.full(
        "blue",
        "Saaras turns the voice into words after 0.45 seconds of speech. "
        "The name is transcribed. Any other turn is translated into text.",
    )
    flow.down()
    flow.full("cream", "Does the script already have this sentence?")
    flow.fork(
        [
            ("green", "Yes. The written line is spoken. The language model is not called.", "Yes"),
            ("rose", "No. Sarvam 105B writes one sentence from the facts it was given.", "No"),
        ]
    )
    flow.join()
    flow.full("cream", "Has the customer named a language other than English?")
    flow.fork(
        [
            ("slate", "English. Bulbul speaks the line. The speaker is Ishita, at an even pace.", "English"),
            (
                "violet",
                "Named language. Sarvam Translate prepares the line, then Bulbul speaks Hindi, Kannada, Tamil, Telugu, or Malayalam.",
                "Other language",
            ),
        ]
    )
    flow.join()
    flow.full("backup", "If Bulbul returns no audio, Neerja speaks the English line.")
    flow.down()
    flow.full("navy", "The customer hears one line, then the next turn begins.")
    return flow


def figure_script():
    flow = Flow("Figure 2")
    flow.legend()
    flow.full(
        "navy",
        "A call moves in this order: greeting, name, part of Bengaluru, configuration, purpose, place, one project, questions, then one site visit.",
    )
    flow.down(0.2)
    flow.chips(
        [
            ["Greeting", "Name", "North, East, or South", "Configuration", "Purpose"],
            ["Place", "One project offer", "Questions", "One site visit"],
        ]
    )
    flow.down(0.16)
    flow.full("cream", "Does the script own this turn?")
    flow.fork(
        [
            (
                "green",
                "Yes. It speaks the written line. The model is not called. It owns the next question, a yes or no to the offer, purpose, price, location, size, the floor plan, and any detail that is not stored.",
                "Yes",
            ),
            (
                "rose",
                "No. It loads the project card from the approved spreadsheet, then the brochure passages for the projects in focus. At most four passages, capped at 2,200 characters. Only then may the model speak.",
                "No",
            ),
        ]
    )
    flow.y += inches(0.16)
    flow.full(
        "teal",
        "Three other exits sit beside that choice. A clear no closes the call. A request to wait holds the call. A later call with the same number skips every step already stored.",
    )
    flow.down()
    flow.full("navy", "The turn ends with one spoken line, and the script keeps its place in the call.")
    return flow


def figure_model():
    flow = Flow("Figure 3")
    flow.legend()
    flow.full("navy", "The script has no written line for this turn.")
    flow.down()
    flow.full("cream", "Which kind of gap is it?")
    left = (
        "A project question the card does not answer. The model is given the rules, the customer’s words, "
        "the stage, known preferences, the last question, the project card, and the brochure excerpts."
    )
    right = (
        "A remark the script does not own. The model is given the customer’s words only. It is not given the brochure. "
        "The reply may not ask a question, name a price, or name a project that was not selected."
    )
    flow.fork([("teal", left, "Project question"), ("teal", right, "Other remark")])
    left_cx, right_cx = flow._cols
    gap = inches(0.16)
    col = (flow.w - gap) // 2
    q = "Amenities only: does the brochure passage support them?"
    q_h = flow._h(q, col, 12, True)
    q_top = flow.y + inches(0.28)
    flow.line(left_cx, flow.y, left_cx, q_top)
    flow._box("cream", 0, q_top, col, q_h, q, 12, True)
    stop = "The spoken line is: The amenity details are not confirmed. The model is not called."
    stop_w = int(col * 0.72)
    stop_h = flow._h(stop, stop_w, 12, False)
    stop_top = q_top + q_h + inches(0.58)
    stop_cx = stop_w // 2
    support_x = col - inches(0.1)
    model = (
        "Sarvam 105B writes the spoken answer. On a later call, a short note of the previous call is included. "
        "The focus is the accepted project. An offer that was not accepted is not the focus."
    )
    model_h = flow._h(model, flow.w, 12, False)
    model_top = stop_top + stop_h + inches(0.26)
    join_y = model_top - inches(0.16)
    rail = q_top + q_h + inches(0.16)
    flow.line(left_cx, q_top + q_h, left_cx, rail, arrow=False)
    flow.line(stop_cx, rail, support_x, rail, arrow=False)
    flow.line(stop_cx, rail, stop_cx, stop_top)
    flow.pill(stop_cx, rail + inches(0.02), "Not supported")
    flow.line(support_x, rail, support_x, join_y, arrow=False)
    flow.pill(support_x, rail + inches(0.02), "Supported")
    flow._box("green", 0, stop_top, stop_w, stop_h, stop, 12, False)
    flow.line(right_cx, flow.y, right_cx, join_y, arrow=False)
    flow.line(support_x, join_y, right_cx, join_y, arrow=False)
    flow.line(flow.w // 2, join_y, flow.w // 2, model_top)
    flow._box("rose", 0, model_top, flow.w, model_h, model, 12, False)
    flow.y = model_top + model_h
    flow.down()
    flow.full(
        "teal",
        "The script then checks the answer. It drops a sentence that invents a discount, a percent, an amenity, a floor plan, or a size. An empty or unsafe answer becomes a written fallback. If the answer repeats the previous line, the script asks the next question instead.",
    )
    flow.down()
    flow.full("green", "The customer hears one checked line.")
    return flow


def figure_project():
    flow = Flow("Figure 4")
    flow.legend()
    flow.full(
        "teal",
        "The script stores the part of Bengaluru, the place, the bedroom count, and any budget the customer has given. A misspelled catalog place is corrected before the match.",
    )
    flow.down()
    flow.full("cream", "How many approved projects still fit?")
    fork = flow.y
    items = [
        ("More than two", "No place yet. Ask which of those places is closer. Those projects stay pending."),
        ("Two", "Say both starting prices, then ask which one, or both."),
        ("One", "Offer that one project, and wait for a yes."),
        ("None", "Mention the nearest project. The sales advisor can look further."),
    ]
    gap = inches(0.1)
    col = (flow.w - gap * 3) // 4
    body_h = max(flow._h(body, col, 11, False) for _, body in items)
    header = inches(0.42)
    top = fork + inches(0.36)
    centers = []
    for i, (title, body) in enumerate(items):
        x = i * (col + gap)
        flow._box("cream", x, top, col, header, title, 12, True, radius=7000, shadow=False)
        flow._box("teal", x, top + header, col, body_h, body, 11, False, radius=7000, shadow=False)
        centers.append(x + col // 2)
    flow.line(flow.w // 2, fork, flow.w // 2, top, arrow=False)
    flow.line(centers[0], top, centers[-1], top, arrow=False)
    for cx in centers:
        flow.line(cx, top, cx, top + inches(0.06))
    flow.y = top + header + body_h
    flow.line(centers[2], flow.y, centers[2], flow.y + inches(0.28))
    flow.y += inches(0.28)
    flow.full("cream", "Did the customer accept that one project?", width=inches(5.4))
    flow.fork(
        [
            (
                "green",
                "Yes. This includes “interested to know about it” and “sounds good”. The project becomes active and its brochure opens.",
                "Yes",
            ),
            (
                "teal",
                "Not yet, or they asked a separate question. The project stays pending. A question such as amenities does not count as a yes.",
                "Not a yes",
            ),
        ]
    )
    flow.y += inches(0.16)
    flow.full(
        "navy",
        "On a later call, an open project continues, an offer that was only pending is offered again, a deferred visit returns to the visit question, and a booked visit or a clear no is said once.",
    )
    return flow


def figure_score():
    """Figure 5. One row: a local call is scored, then the script is revised."""
    flow = Flow("Figure 5", width=6.7)
    flow.across(
        [
            ("navy", "A person places the review call in the browser."),
            ("blue", "The transcript and the project facts are saved."),
            ("slate", "Claude Opus scores the saved call. It does not speak."),
            ("cream", "The scorecard names one change."),
            ("navy", "The written script is revised. The model weights are not fine-tuned."),
        ],
        pt=10,
    )
    return flow


def figure_caller():
    """Figure 6. Four models, then the caller that was kept."""
    flow = Flow("Figure 6", width=6.7)
    flow.across(
        [
            ("cream", "Sarvam 105B Conversations"),
            ("cream", "DeepSeek V4.1 Flash"),
            ("cream", "Claude Sonnet 4.6"),
            ("cream", "Claude Opus 4.8"),
        ],
        pt=11,
    )
    flow.down(0.18)
    flow.full(
        "navy",
        "Sarvam speaks. The response was the shortest, and the language-model cost was the lowest.",
        pt=12,
        bold=True,
    )
    return flow


def figure_followup():
    """Figure 8. A follow-up reads the saved card, then continues only when the visit is still open."""
    flow = Flow("Figure 8")
    flow.legend()
    flow.full(
        "navy",
        "The first page starts a fresh call and speaks today’s greeting. When the customer has spoken, the card is saved in this browser. A silent call leaves the earlier card alone.",
    )
    flow.down()
    flow.full(
        "teal",
        "The follow-up page lists the saved details: name, calls, last call, language, part of Bengaluru, location, configuration, purpose, budget, projects, the site visit, and a callback.",
    )
    flow.down()
    flow.full("cream", "Is the visit finished?")
    centers = flow.fork(
        [
            (
                "green",
                "Clear yes, with a day and a time. The button is hidden. The visit is already noted. Have a good day.",
                "Booked",
            ),
            (
                "green",
                "The button is hidden. Our sales advisor will get in touch. Have a good day. There is no further call.",
                "Clear no",
            ),
            (
                "teal",
                "Continue Second call as the name, then Third and Fourth. Hi, this is Sobha Limited calling again.",
                "Still open",
            ),
        ]
    )
    open_cx = centers[2]
    rail = flow.y + inches(0.22)
    flow.line(open_cx, flow.y, open_cx, rail, arrow=False)
    flow.line(open_cx, rail, flow.w // 2, rail, arrow=False)
    flow.y = rail
    flow.down(0.12)
    flow.full("cream", "Where did the last call stop?", width=inches(4.2))
    items = [
        (
            "Beginning",
            "Stopped at the greeting. Ask if now is a good time, then the first open question.",
        ),
        (
            "Qualification",
            "Part of Bengaluru, configuration, purpose, or place is still open. Ask that next question.",
        ),
        (
            "Project questions",
            "A project in focus continues. A project that was only offered is offered again.",
        ),
        (
            "Visit",
            "Not ready or will check offers the visit again. A yes without a date fixes the day and time.",
        ),
    ]
    gap = inches(0.1)
    col = (flow.w - gap * 3) // 4
    body_h = max(flow._h(body, col, 11, False) for _, body in items) + inches(0.18)
    header = max(flow._h(title, col, 11, True) for title, _ in items)
    top = flow.y + inches(0.36)
    card_centers = []
    for index, (title, body) in enumerate(items):
        x = index * (col + gap)
        flow._box("cream", x, top, col, header, title, 11, True, radius=7000, shadow=False)
        flow._box("teal", x, top + header, col, body_h, body, 11, False, radius=7000, shadow=False)
        card_centers.append(x + col // 2)
    flow.line(flow.w // 2, flow.y, flow.w // 2, top, arrow=False)
    flow.line(card_centers[0], top, card_centers[-1], top, arrow=False)
    for cx in card_centers:
        flow.line(cx, top, cx, top + inches(0.06))
    flow.y = top + header + body_h
    flow.down()
    flow.full(
        "navy",
        "The call continues at the first unfinished step. A stored answer is not asked again.",
    )
    return flow


def figure_rag():
    """Figure 9. A brochure answer is retrieved before the model may speak."""
    flow = Flow("Figure 9")
    flow.legend()
    flow.full("navy", "A project question the card does not answer.")
    flow.down()
    flow.full("cream", "Is the fact already on the project card?")
    centers = flow.fork(
        [
            (
                "green",
                "Price, location, or size. The card’s line is spoken. The brochure is not searched.",
                "On the card",
            ),
            (
                "teal",
                "Search only the brochures of the projects now in focus.",
                "Not on the card",
            ),
        ]
    )
    open_cx = centers[1]
    rail = flow.y + inches(0.22)
    flow.line(open_cx, flow.y, open_cx, rail, arrow=False)
    flow.line(open_cx, rail, flow.w // 2, rail, arrow=False)
    flow.y = rail
    flow.down(0.12)
    flow.full(
        "teal",
        "Each brochure is split into overlapping passages of about 900 characters. The customer’s words are extended with the project names, or with the topic.",
    )
    flow.down()
    flow.full(
        "slate",
        "Scored on this machine: word match 0.55, shared words 0.25, and topic 0.20.",
    )
    score = flow.records[-1]
    extra = inches(0.16)
    score["h"] += extra
    flow.y += extra
    flow.down()
    flow.full("cream", "Does a passage score at least 0.08?")
    centers = flow.fork(
        [
            (
                "green",
                "Amenities the passage does not support. The amenity details are not confirmed. The model is not called. SOBHA Townpark amenities stay written.",
                "Not supported",
            ),
            (
                "rose",
                "At most four passages, capped at 2,200 characters, are given to Sarvam with the project card.",
                "Retrieved",
            ),
        ]
    )
    open_cx = centers[1]
    rail = flow.y + inches(0.22)
    flow.line(open_cx, flow.y, open_cx, rail, arrow=False)
    flow.line(open_cx, rail, flow.w // 2, rail, arrow=False)
    flow.y = rail
    flow.down(0.12)
    flow.full("teal", "The script checks the answer before it is spoken.")
    flow.down()
    flow.full("navy", "The customer hears one checked line.")
    return flow


def figure_dashboard():
    """Figure 7. Counts, then the list, then one call."""
    flow = Flow("Figure 7", width=6.7)
    flow.across(
        [
            ("navy", "Six counts across the top"),
            ("cream", "Search the list by name, project, or place"),
            ("navy", "Open one call"),
        ],
        pt=12,
    )
    return flow
