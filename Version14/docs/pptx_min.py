"""A small PowerPoint writer for the stakeholder deck.

python-pptx could not be installed here, so this module covers the calls
the deck builder makes and saves a normal .pptx package.
"""

from __future__ import annotations

import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from lxml import etree

EMU = 914400
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"
PR = "http://schemas.openxmlformats.org/package/2006/relationships"
CP = "http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
DC = "http://purl.org/dc/elements/1.1/"
DCT = "http://purl.org/dc/terms/"
EP = "http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"
VT = "http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes"

NS = {"a": A, "p": P, "r": R}


def qn(name):
    prefix, local = name.split(":")
    return f"{{{NS[prefix]}}}{local}"


def Inches(value):
    return int(round(float(value) * EMU))


def Pt(value):
    return float(value)


class RGBColor(tuple):
    @staticmethod
    def from_string(value):
        return RGBColor((int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)))

    def hex(self):
        return f"{self[0]:02X}{self[1]:02X}{self[2]:02X}"


class _Enum:
    def __init__(self, name):
        self.name = name

    def __repr__(self):
        return self.name


class MSO_SHAPE:
    ROUNDED_RECTANGLE = _Enum("roundRect")
    RECTANGLE = _Enum("rect")
    DOWN_ARROW = _Enum("downArrow")
    RIGHT_ARROW = _Enum("rightArrow")


class MSO_ANCHOR:
    MIDDLE = "ctr"


class PP_ALIGN:
    CENTER = "ctr"
    LEFT = "l"
    RIGHT = "r"


class _Node:
    def __init__(self, element):
        self._el = element

    def get_or_add_rPr(self):
        found = self._el.find(qn("a:rPr"))
        if found is None:
            found = etree.Element(qn("a:rPr"))
            self._el.insert(0, found)
        return found


class Font:
    def __init__(self, rpr):
        self._rpr = rpr

    @property
    def name(self):
        return "Calibri"

    @name.setter
    def name(self, value):
        latin = self._rpr.find(qn("a:latin"))
        if latin is None:
            latin = etree.SubElement(self._rpr, qn("a:latin"))
        latin.set("typeface", value)

    @property
    def size(self):
        return None

    @size.setter
    def size(self, value):
        self._rpr.set("sz", str(int(round(float(value) * 100))))

    @property
    def bold(self):
        return self._rpr.get("b") == "1"

    @bold.setter
    def bold(self, value):
        if value:
            self._rpr.set("b", "1")
        elif "b" in self._rpr.attrib:
            del self._rpr.attrib["b"]

    @property
    def color(self):
        return self

    @color.setter
    def color(self, _value):
        return None

    @property
    def rgb(self):
        return None

    @rgb.setter
    def rgb(self, value):
        fill = self._rpr.find(qn("a:solidFill"))
        if fill is not None:
            self._rpr.remove(fill)
        fill = etree.Element(qn("a:solidFill"))
        color = etree.SubElement(fill, qn("a:srgbClr"))
        color.set("val", value.hex())
        latin = self._rpr.find(qn("a:latin"))
        if latin is not None:
            latin.addprevious(fill)
        else:
            self._rpr.append(fill)


class Run:
    def __init__(self, element):
        self._r = _Node(element)
        self._t = element.find(qn("a:t"))
        self.font = Font(element.find(qn("a:rPr")))

    @property
    def text(self):
        return self._t.text or ""

    @text.setter
    def text(self, value):
        self._t.text = value
        if value[:1].isspace() or value[-1:].isspace():
            self._t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")


class Paragraph:
    def __init__(self, element):
        self._p = element

    def add_run(self):
        run = etree.SubElement(self._p, qn("a:r"))
        rpr = etree.SubElement(run, qn("a:rPr"))
        rpr.set("lang", "en-IN")
        etree.SubElement(run, qn("a:t"))
        return Run(run)

    @property
    def alignment(self):
        return None

    @alignment.setter
    def alignment(self, value):
        ppr = self._p.find(qn("a:pPr"))
        if ppr is None:
            ppr = etree.Element(qn("a:pPr"))
            self._p.insert(0, ppr)
        ppr.set("algn", value)

    @property
    def space_before(self):
        return 0

    @space_before.setter
    def space_before(self, _value):
        return None

    @property
    def space_after(self):
        return 0

    @space_after.setter
    def space_after(self, _value):
        return None


class TextFrame:
    def __init__(self, tx_body):
        self._txBody = tx_body
        self.word_wrap = True
        self.auto_size = None

    def _body(self):
        return self._txBody.find(qn("a:bodyPr"))

    @property
    def paragraphs(self):
        return [Paragraph(item) for item in self._txBody.findall(qn("a:p"))]

    def add_paragraph(self):
        element = etree.SubElement(self._txBody, qn("a:p"))
        return Paragraph(element)

    def _set_margin(self, attr, value):
        self._body().set(attr, str(int(value)))

    @property
    def margin_left(self):
        return 0

    @margin_left.setter
    def margin_left(self, value):
        self._set_margin("lIns", value)

    @property
    def margin_right(self):
        return 0

    @margin_right.setter
    def margin_right(self, value):
        self._set_margin("rIns", value)

    @property
    def margin_top(self):
        return 0

    @margin_top.setter
    def margin_top(self, value):
        self._set_margin("tIns", value)

    @property
    def margin_bottom(self):
        return 0

    @margin_bottom.setter
    def margin_bottom(self, value):
        self._set_margin("bIns", value)


class FillFormat:
    def __init__(self, apply):
        self._apply = apply
        self.fore_color = self

    def solid(self):
        return None

    def background(self):
        self._apply(None)

    @property
    def rgb(self):
        return None

    @rgb.setter
    def rgb(self, value):
        self._apply(value)


class LineFormat:
    def __init__(self, sp_pr):
        self._sp = sp_pr
        self.fill = FillFormat(self._nofill)
        self.color = self
        self._width = Pt(1)

    def _ln(self):
        ln = self._sp.find(qn("a:ln"))
        if ln is None:
            ln = etree.SubElement(self._sp, qn("a:ln"))
        return ln

    def _nofill(self, _value):
        ln = self._ln()
        for child in list(ln):
            ln.remove(child)
        etree.SubElement(ln, qn("a:noFill"))

    @property
    def rgb(self):
        return None

    @rgb.setter
    def rgb(self, value):
        ln = self._ln()
        for child in list(ln):
            if child.tag == qn("a:noFill") or child.tag == qn("a:solidFill"):
                ln.remove(child)
        fill = etree.Element(qn("a:solidFill"))
        color = etree.SubElement(fill, qn("a:srgbClr"))
        color.set("val", value.hex())
        ln.insert(0, fill)

    @property
    def width(self):
        return self._width

    @width.setter
    def width(self, value):
        self._width = value
        self._ln().set("w", str(int(round(float(value) * 12700))))


class Adjustments:
    def __init__(self, geom):
        self._geom = geom

    def __setitem__(self, _index, value):
        av = self._geom.find(qn("a:avLst"))
        for child in list(av):
            av.remove(child)
        guide = etree.SubElement(av, qn("a:gd"))
        guide.set("name", "adj")
        guide.set("fmla", f"val {int(round(float(value) * 100000))}")


class Shape:
    def __init__(self, element, tx_body=None):
        self._element = element
        self._tx = tx_body
        sp = element.find(qn("p:spPr"))
        if sp is None:
            sp = element.find(qn("p:xfrm"))
        self._sp = element.find(qn("p:spPr"))
        self.fill = FillFormat(self._set_fill)
        self.line = LineFormat(self._sp) if self._sp is not None else LineFormat(element)
        geom = self._sp.find(qn("a:prstGeom")) if self._sp is not None else None
        self.adjustments = Adjustments(geom) if geom is not None else Adjustments(element)
        self.text_frame = TextFrame(tx_body) if tx_body is not None else None

    def _set_fill(self, value):
        sp = self._sp
        for child in list(sp):
            if child.tag in (qn("a:solidFill"), qn("a:noFill")):
                sp.remove(child)
        geom = sp.find(qn("a:prstGeom"))
        element = etree.Element(qn("a:noFill") if value is None else qn("a:solidFill"))
        if value is not None:
            color = etree.SubElement(element, qn("a:srgbClr"))
            color.set("val", value.hex())
        if geom is not None:
            geom.addnext(element)
        else:
            sp.append(element)


def _tx_body(presentation=False):
    tag = qn("p:txBody") if presentation else qn("a:txBody")
    body = etree.Element(tag)
    props = etree.SubElement(body, qn("a:bodyPr"))
    props.set("wrap", "square")
    props.set("anchor", "ctr")
    etree.SubElement(body, qn("a:lstStyle"))
    etree.SubElement(body, qn("a:p"))
    return body


def _shape(slide, preset, x, y, cx, cy):
    sp = etree.Element(qn("p:sp"))
    nv = etree.SubElement(sp, qn("p:nvSpPr"))
    cnv = etree.SubElement(nv, qn("p:cNvPr"))
    cnv.set("id", str(slide.next_id()))
    cnv.set("name", preset)
    etree.SubElement(nv, qn("p:cNvSpPr"))
    etree.SubElement(nv, qn("p:nvPr"))
    props = etree.SubElement(sp, qn("p:spPr"))
    xfrm = etree.SubElement(props, qn("a:xfrm"))
    off = etree.SubElement(xfrm, qn("a:off"))
    off.set("x", str(int(x)))
    off.set("y", str(int(y)))
    ext = etree.SubElement(xfrm, qn("a:ext"))
    ext.set("cx", str(int(cx)))
    ext.set("cy", str(int(cy)))
    geom = etree.SubElement(props, qn("a:prstGeom"))
    geom.set("prst", preset)
    etree.SubElement(geom, qn("a:avLst"))
    etree.SubElement(props, qn("a:noFill"))
    ln = etree.SubElement(props, qn("a:ln"))
    etree.SubElement(ln, qn("a:noFill"))
    tx = _tx_body(presentation=True)
    sp.append(tx)
    slide.shapes._items.append(sp)
    return Shape(sp, tx)


class ShapeList:
    def __init__(self, slide):
        self._slide = slide
        self._items = slide._tree

    def add_shape(self, preset, x, y, cx, cy):
        return _shape(self._slide, preset.name, x, y, cx, cy)

    def add_textbox(self, x, y, cx, cy):
        return _shape(self._slide, "rect", x, y, cx, cy)

    def add_table(self, rows, cols, x, y, cx, cy):
        frame = etree.Element(qn("p:graphicFrame"))
        nv = etree.SubElement(frame, qn("p:nvGraphicFramePr"))
        cnv = etree.SubElement(nv, qn("p:cNvPr"))
        cnv.set("id", str(self._slide.next_id()))
        cnv.set("name", "Table")
        locks = etree.SubElement(nv, qn("p:cNvGraphicFramePr"))
        etree.SubElement(locks, qn("a:graphicFrameLocks")).set("noGrp", "1")
        etree.SubElement(nv, qn("p:nvPr"))
        xfrm = etree.SubElement(frame, qn("p:xfrm"))
        off = etree.SubElement(xfrm, qn("a:off"))
        off.set("x", str(int(x)))
        off.set("y", str(int(y)))
        ext = etree.SubElement(xfrm, qn("a:ext"))
        ext.set("cx", str(int(cx)))
        ext.set("cy", str(int(cy)))
        graphic = etree.SubElement(frame, qn("a:graphic"))
        data = etree.SubElement(graphic, qn("a:graphicData"))
        data.set("uri", "http://schemas.openxmlformats.org/drawingml/2006/table")
        tbl = etree.SubElement(data, qn("a:tbl"))
        etree.SubElement(tbl, qn("a:tblPr"))
        grid = etree.SubElement(tbl, qn("a:tblGrid"))
        shares = {2: (0.42, 0.58), 3: (0.20, 0.32, 0.48)}.get(cols, tuple([1 / cols] * cols))
        for share in shares:
            col = etree.SubElement(grid, qn("a:gridCol"))
            col.set("w", str(int(cx * share)))
        row_h = int(cy / rows)
        cells = []
        for _r in range(rows):
            tr = etree.SubElement(tbl, qn("a:tr"))
            tr.set("h", str(row_h))
            row_cells = []
            for _c in range(cols):
                tc = etree.SubElement(tr, qn("a:tc"))
                tx = _tx_body()
                tc.append(tx)
                tc_pr = etree.SubElement(tc, qn("a:tcPr"))
                row_cells.append(Cell(tc, tx, tc_pr))
            cells.append(row_cells)
        self._items.append(frame)
        return TableShape(cells)


class Cell:
    def __init__(self, element, tx_body, tc_pr):
        self._tc = element
        self._pr = tc_pr
        self.text_frame = TextFrame(tx_body)
        self.fill = FillFormat(self._set_fill)

    @property
    def text(self):
        return ""

    @text.setter
    def text(self, _value):
        tx = self.text_frame._txBody
        for child in list(tx.findall(qn("a:p"))):
            tx.remove(child)
        etree.SubElement(tx, qn("a:p"))

    @property
    def vertical_anchor(self):
        return self.text_frame._body().get("anchor")

    @vertical_anchor.setter
    def vertical_anchor(self, value):
        self.text_frame._body().set("anchor", value or "ctr")

    def _set_fill(self, value):
        for child in list(self._pr):
            if child.tag in (qn("a:solidFill"), qn("a:noFill")):
                self._pr.remove(child)
        if value is None:
            return
        fill = etree.Element(qn("a:solidFill"))
        color = etree.SubElement(fill, qn("a:srgbClr"))
        color.set("val", value.hex())
        self._pr.insert(0, fill)


class TableShape:
    def __init__(self, cells):
        self.table = self
        self._cells = cells

    def cell(self, row, col):
        return self._cells[row][col]


class Slide:
    def __init__(self):
        self._id = 2
        self._tree = []
        self.shapes = ShapeList(self)
        self.background = self
        self._clicks = []

    def next_id(self):
        value = self._id
        self._id += 1
        return value

    @property
    def fill(self):
        return FillFormat(self._set_bg)

    def _set_bg(self, value):
        self._bg = None if value is None else value.hex()


class Slides:
    def __init__(self):
        self._items = []

    def add_slide(self, _layout):
        slide = Slide()
        self._items.append(slide)
        return slide

    def __iter__(self):
        return iter(self._items)

    def __len__(self):
        return len(self._items)


class Core:
    def __init__(self):
        self.title = ""
        self.subject = ""
        self.category = ""


class Presentation:
    def __init__(self):
        self.slide_width = Inches(13.333)
        self.slide_height = Inches(7.5)
        self.core_properties = Core()
        self.slides = Slides()
        self.slide_layouts = [None] * 12

    def save(self, path):
        _write(self, path)


def _xml(element):
    return etree.tostring(element, xml_declaration=True, encoding="UTF-8", standalone=True)


def _write(prs, path):
    """Start from the October deck so the package shell is one PowerPoint already opens."""
    source = Path(
        r"C:\Users\nishanth.h\ai-calling-agent\AICallingAgent_Oct9_Docs\AI_Calling_Agent_Development_Summary_PPT.pptx"
    )
    with zipfile.ZipFile(source) as package:
        files = {name: package.read(name) for name in package.namelist()}
    for name in list(files):
        if name.startswith("ppt/slides/slide"):
            del files[name]
    count = len(prs.slides)
    for index, slide in enumerate(prs.slides, start=1):
        rels = _click_rels(slide)
        files[f"ppt/slides/slide{index}.xml"] = _slide(slide)
        files[f"ppt/slides/_rels/slide{index}.xml.rels"] = rels
    rels = files["ppt/_rels/presentation.xml.rels"].decode("utf-8")
    rels = re.sub(r'<Relationship [^>]*relationships/slide"[^>]*/>', "", rels)
    added = "".join(
        f'<Relationship Id="rId{19 + index}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide{index}.xml"/>'
        for index in range(1, count + 1)
    )
    rels = rels.replace("</Relationships>", added + "</Relationships>")
    files["ppt/_rels/presentation.xml.rels"] = rels.encode("utf-8")
    presentation = files["ppt/presentation.xml"].decode("utf-8")
    ids = "".join(
        f'<p:sldId id="{255 + index}" r:id="rId{19 + index}"/>' for index in range(1, count + 1)
    )
    presentation = re.sub(r"<p:sldIdLst>.*?</p:sldIdLst>", f"<p:sldIdLst>{ids}</p:sldIdLst>", presentation, count=1)
    files["ppt/presentation.xml"] = presentation.encode("utf-8")
    types = files["[Content_Types].xml"].decode("utf-8")
    for index in range(1, count + 1):
        part = f"/ppt/slides/slide{index}.xml"
        if part not in types:
            types = types.replace(
                "</Types>",
                f'<Override PartName="{part}" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/></Types>',
            )
    files["[Content_Types].xml"] = types.encode("utf-8")
    if "docProps/core.xml" in files:
        core = files["docProps/core.xml"].decode("utf-8")
        core = re.sub(r"<dc:title>.*?</dc:title>", "<dc:title>Sobha AI calling agent</dc:title>", core)
        subject = _esc(prs.core_properties.subject or "How the agent works")
        core = re.sub(
            r"<dc:subject>.*?</dc:subject>",
            f"<dc:subject>{subject}</dc:subject>",
            core,
        )
        files["docProps/core.xml"] = core.encode("utf-8")
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as package:
        for name, payload in files.items():
            package.writestr(name, payload)


def _bytes(text):
    return text.encode("utf-8")


def _content_types(count):
    overrides = [
        '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>',
        '<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>',
        '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>',
        '<Override PartName="/ppt/presProps.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presProps+xml"/>',
        '<Override PartName="/ppt/viewProps.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.viewProps+xml"/>',
        '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>',
        '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>',
    ]
    for index in range(1, count + 1):
        overrides.append(
            f'<Override PartName="/ppt/slides/slide{index}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>'
        )
    for index in range(1, 12):
        overrides.append(
            f'<Override PartName="/ppt/slideLayouts/slideLayout{index}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>'
        )
    body = "".join(overrides)
    return _bytes(
        f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="{CT}">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  {body}
</Types>"""
    )


def _core(props):
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return _bytes(
        f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="{CP}" xmlns:dc="{DC}" xmlns:dcterms="{DCT}">
  <dc:title>{_esc(props.title)}</dc:title>
  <dc:subject>{_esc(props.subject)}</dc:subject>
  <dc:creator>SOBHA AI Calling Agent</dc:creator>
  <cp:category>{_esc(props.category)}</cp:category>
  <dcterms:created xsi:type="dcterms:W3CDTF" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">{now}</dcterms:created>
</cp:coreProperties>"""
    )


def _esc(value):
    return (value or "").replace("&", "&amp;").replace("<", "&lt;")


def _presentation(prs):
    ids = []
    for index in range(len(prs.slides)):
        ids.append(f'<p:sldId id="{256 + index}" r:id="rId{index + 2}"/>')
    return _bytes(
        f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:presentation xmlns:a="{A}" xmlns:r="{R}" xmlns:p="{P}" saveSubsetFonts="1">
  <p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>
  <p:sldIdLst>{''.join(ids)}</p:sldIdLst>
  <p:sldSz cx="{int(prs.slide_width)}" cy="{int(prs.slide_height)}" type="screen16x9"/>
  <p:notesSz cx="6858000" cy="9144000"/>
</p:presentation>"""
    )


def _presentation_rels(count):
    rels = [
        f'<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="slideMasters/slideMaster1.xml"/>'
    ]
    for index in range(1, count + 1):
        rels.append(
            f'<Relationship Id="rId{index + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide{index}.xml"/>'
        )
    base = count + 2
    rels.append(
        f'<Relationship Id="rId{base}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/presProps" Target="presProps.xml"/>'
    )
    rels.append(
        f'<Relationship Id="rId{base + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/viewProps" Target="viewProps.xml"/>'
    )
    return _bytes(
        f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="{PR}">{''.join(rels)}</Relationships>"""
    )


def _copy_october_theme(files):
    """The October deck's theme, master, and layouts already open in PowerPoint."""
    source = Path(
        r"C:\Users\nishanth.h\ai-calling-agent\AICallingAgent_Oct9_Docs\AI_Calling_Agent_Development_Summary_PPT.pptx"
    )
    keep = (
        "ppt/theme/theme1.xml",
        "ppt/slideMasters/slideMaster1.xml",
        "ppt/slideMasters/_rels/slideMaster1.xml.rels",
    )
    with zipfile.ZipFile(source) as package:
        names = [
            name
            for name in package.namelist()
            if name in keep or name.startswith("ppt/slideLayouts/")
        ]
        for name in names:
            files[name] = package.read(name)


def _click_rels(slide):
    lines = [
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout7.xml"/>'
    ]
    for offset, (element, target) in enumerate(getattr(slide, "_clicks", []), start=2):
        rid = f"rId{offset}"
        cnv = element.find(".//" + qn("p:cNvPr"))
        link = etree.SubElement(cnv, qn("a:hlinkClick"))
        link.set(qn("r:id"), rid)
        link.set("action", "ppaction://hlinksldjump")
        lines.append(
            f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slide{int(target)}.xml"/>'
        )
    body = "".join(lines)
    return _bytes(
        f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="{PR}">{body}</Relationships>"""
    )


def _slide(slide):
    root = etree.Element(qn("p:sld"), nsmap={"a": A, "r": R, "p": P})
    c_sld = etree.SubElement(root, qn("p:cSld"))
    bg = getattr(slide, "_bg", None) or "F7FBFE"
    bg_el = etree.SubElement(c_sld, qn("p:bg"))
    bg_pr = etree.SubElement(bg_el, qn("p:bgPr"))
    fill = etree.SubElement(bg_pr, qn("a:solidFill"))
    color = etree.SubElement(fill, qn("a:srgbClr"))
    color.set("val", bg)
    etree.SubElement(bg_pr, qn("a:effectLst"))
    tree = etree.SubElement(c_sld, qn("p:spTree"))
    nv = etree.SubElement(tree, qn("p:nvGrpSpPr"))
    cnv = etree.SubElement(nv, qn("p:cNvPr"))
    cnv.set("id", "1")
    cnv.set("name", "")
    etree.SubElement(nv, qn("p:cNvGrpSpPr"))
    etree.SubElement(nv, qn("p:nvPr"))
    grp = etree.SubElement(tree, qn("p:grpSpPr"))
    xfrm = etree.SubElement(grp, qn("a:xfrm"))
    for tag, attrs in (
        ("a:off", {"x": "0", "y": "0"}),
        ("a:ext", {"cx": "0", "cy": "0"}),
        ("a:chOff", {"x": "0", "y": "0"}),
        ("a:chExt", {"cx": "0", "cy": "0"}),
    ):
        etree.SubElement(xfrm, qn(tag), attrs)
    for shape in slide._tree:
        tree.append(shape)
    etree.SubElement(root, qn("p:clrMapOvr")).append(etree.Element(qn("a:masterClrMapping")))
    return _xml(root)
