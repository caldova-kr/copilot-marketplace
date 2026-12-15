import io
import uuid
import zipfile
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE, PP_PLACEHOLDER
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.oxml.slide import CT_NotesMaster
from pptx.parts.image import Image
from pptx.util import Emu, Inches, Pt

from .model import DeckError
from .theme import TINTS, resolve

TITLE_TYPES = (PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.CENTER_TITLE)
GAP = Inches(0.3)
ROW = Inches(0.45)


SECTIONS = "{http://schemas.microsoft.com/office/powerpoint/2010/main}sectionLst"
FOOTERS = (PP_PLACEHOLDER.DATE, PP_PLACEHOLDER.FOOTER, PP_PLACEHOLDER.SLIDE_NUMBER)


def _open_template(path: Path):
    data = path.read_bytes()
    if path.suffix.lower() == ".potx":
        source, buffer = zipfile.ZipFile(io.BytesIO(data)), io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as target:
            for item in source.infolist():
                part = source.read(item.filename)
                if item.filename == "[Content_Types].xml":
                    part = part.replace(b"presentationml.template.main+xml", b"presentationml.presentation.main+xml")
                target.writestr(item, part)
        data = buffer.getvalue()
    return Presentation(io.BytesIO(data))


def _ensure_notes_body(prs):
    # Notes slides copy their placeholders from the notes master; some event templates ship it empty.
    master = prs.notes_master
    if any(ph.placeholder_format.type == PP_PLACEHOLDER.BODY for ph in master.placeholders):
        return
    default = CT_NotesMaster.new_default()
    for sp in default.cSld.spTree.iterchildren(qn("p:sp")):
        ph = sp.find(".//" + qn("p:ph"))
        if ph is not None and ph.get("type") in ("sldImg", "body"):
            master.shapes._spTree.append(sp)


def _clear_slides(prs):
    slide_ids = prs.slides._sldIdLst
    for slide_id in list(slide_ids):
        prs.part.drop_rel(slide_id.rId)
        slide_ids.remove(slide_id)
    # Template sections and custom shows refer to the removed slide ids; PowerPoint asks to repair them.
    root = prs.part._element
    for node in list(root.iter(SECTIONS)) + list(root.iter(qn("p:custShowLst"))):
        parent = node.getparent()
        parent.remove(node)
        if parent.tag == qn("p:ext") and len(parent) == 0:
            parent.getparent().remove(parent)


def _contrast(first: str, second: str) -> float:
    def luminance(hex_color):
        channels = [int(hex_color[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        r, g, b = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    light, dark = sorted((luminance(first), luminance(second)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def _layout(prs, kind):
    """Pick layouts by placeholder structure so localized layout names (e.g. 제목만) still work."""
    def types(layout):
        return [ph.placeholder_format.type for ph in layout.placeholders if ph.placeholder_format.type not in FOOTERS]

    layouts = list(prs.slide_layouts)
    if kind == "blank":
        return next((layout for layout in layouts if not types(layout)), layouts[-1])
    if kind == "cover":
        # Event templates use a plain title + body cover instead of a centered title + subtitle.
        covers = ([PP_PLACEHOLDER.CENTER_TITLE, PP_PLACEHOLDER.SUBTITLE], [PP_PLACEHOLDER.CENTER_TITLE],
                  [PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.BODY])
        for wanted in covers:
            found = next((layout for layout in layouts if sorted(types(layout)) == sorted(wanted)), None)
            if found is not None:
                return found
        return next((layout for layout in layouts if PP_PLACEHOLDER.CENTER_TITLE in types(layout)), layouts[0])
    titled = [layout for layout in layouts if PP_PLACEHOLDER.TITLE in types(layout)]
    return min(titled, key=lambda layout: len(types(layout))) if titled else _layout(prs, "blank")


class Painter:
    def __init__(self, prs, theme, base: Path, deck: dict, templated: bool):
        self.prs, self.theme, self.base, self.deck, self.templated = prs, theme, base, deck, templated
        self.width, self.height = prs.slide_width, prs.slide_height
        self.margin = Inches(0.6)
        self.blank = _layout(prs, "blank")
        self.cover_layout = _layout(prs, "cover") if templated else self.blank
        self.title_layout = _layout(prs, "title") if templated else self.blank

    # -- text primitives -------------------------------------------------
    def color(self, name):
        return self.theme["background"] if name == "background" else self.theme["colors"][name]

    def style(self, run, size="body", color="text", bold=False):
        font = run.font
        font.name = self.theme["font"]
        font.size = Pt(self.theme["sizes"][size])
        font.bold = bold
        font.color.rgb = RGBColor.from_string(self.color(color))
        rpr = run._r.get_or_add_rPr()
        ea = rpr.find(qn("a:ea"))
        if ea is None:
            ea = rpr.makeelement(qn("a:ea"), {})
            rpr.find(qn("a:latin")).addnext(ea)
        ea.set("typeface", font.name)

    def fill_frame(self, frame, text, size="body", color="text", bold=False, align=None):
        frame.word_wrap = True
        frame.auto_size = MSO_AUTO_SIZE.NONE
        frame.margin_left = frame.margin_right = Inches(0.06)
        frame.margin_top = frame.margin_bottom = Inches(0.04)
        frame.clear()
        for index, line in enumerate(text.split("\n")):
            paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
            if align is not None:
                paragraph.alignment = align
            if line:
                run = paragraph.add_run()
                run.text = line
                self.style(run, size, color, bold)

    def text(self, slide, name, box, text, anchor=MSO_ANCHOR.TOP, **style):
        left, top, width, height = box
        shape = slide.shapes.add_textbox(left, top, width, height)
        shape.name = name
        self.fill_frame(shape.text_frame, text, **style)
        shape.text_frame.vertical_anchor = anchor
        return shape

    def tint(self, fill, key):
        color, opacity = key if isinstance(key, tuple) else TINTS.get(key, (key, 100))
        fill.solid()
        fill.fore_color.rgb = RGBColor.from_string(self.color(color))
        if opacity < 100:
            rgb = fill._xPr.find(qn("a:solidFill")).find(qn("a:srgbClr"))
            rgb.append(rgb.makeelement(qn("a:alpha"), {"val": str(opacity * 1000)}))

    def panel(self, slide, name, box):
        if self.theme["layout"]["panels"] == "outlined":
            shape = self.rect(slide, name, box, "background", MSO_SHAPE.ROUNDED_RECTANGLE)
            shape.adjustments[0] = 0.06
            shape.line.color.rgb = RGBColor.from_string(self.theme["colors"]["accent"])
            shape.line.width = Pt(1.25)
            return shape
        return self.rect(slide, name, box, "surface")

    def rect(self, slide, name, box, fill, kind=MSO_SHAPE.RECTANGLE):
        shape = slide.shapes.add_shape(kind, *box)
        shape.name = name
        self.tint(shape.fill, fill)
        shape.line.fill.background()
        shape.shadow.inherit = False
        return shape

    # -- grid style (session preset) ------------------------------------
    @property
    def grid(self):
        return self.theme["layout"]["panels"] == "grid"

    @property
    def centered(self):
        return self.theme["layout"]["title"] == "center" and not self.templated

    def outline(self, slide, name, box):
        shape = self.rect(slide, name, box, "background")
        shape.line.color.rgb = RGBColor.from_string(self.theme["colors"]["text"])
        shape.line.width = Pt(0.75)
        return shape

    def tile(self, slide, sid, base, decor, box, title, text=None, items=None, number=None, title_field="title",
             corner=False):
        """Grid cell: number and title on top, details in a tinted lower band. Cells sit edge to edge."""
        x, y, w, h = box
        pad = Inches(0.2)
        self.outline(slide, f"{sid}:{decor}", box)
        upper = int(h * 0.5) if (text or items) else h
        align = None if corner or items else PP_ALIGN.CENTER
        title_top = y + pad
        if number is not None:
            side = Inches(0.26) if corner else Inches(0.42)
            bx, by = (x, y) if corner else (x + Emu(int((w - side) / 2)), y + Inches(0.3))
            badge = self.rect(slide, f"{sid}:{decor}.no", (bx, by, side, side), "accent")
            self.fill_frame(badge.text_frame, str(number), size="caption", color="background", bold=True,
                            align=PP_ALIGN.CENTER)
            frame = badge.text_frame
            frame.vertical_anchor = MSO_ANCHOR.MIDDLE
            frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
            title_top = y + Inches(0.45) if corner else by + side + Inches(0.15)
        self.text(slide, f"{sid}:{base}.{title_field}", (x + pad, title_top, w - 2 * pad, y + upper - pad - title_top),
                  title, size="body", align=align)
        if not (text or items):
            return
        self.rect(slide, f"{sid}:{decor}.band", (x, y + upper, w, h - upper), "surface")
        inner = y + upper + pad
        if text:
            text_height = Inches(0.7) if items else y + h - pad - inner
            self.text(slide, f"{sid}:{base}.text", (x + pad, inner, w - 2 * pad, text_height), text, size="caption",
                      align=align)
            inner += text_height
        if items:
            self.items_column(slide, sid, f"{base}.items.", items, (x + pad, inner, w - 2 * pad, y + h - pad - inner))

    def grid_box(self, top, height, wanted=Inches(3.0)):
        """Vertically centre a grid of the wanted height inside the content area."""
        size = min(height, wanted)
        return top + Emu(int((height - size) / 2)), size

    # -- slide scaffolding -----------------------------------------------
    def new_slide(self, layout, background=None):
        slide = self.prs.slides.add_slide(layout)
        color = background or self.theme["background"]
        if color != "FFFFFF" or background:
            slide.background.fill.solid()
            slide.background.fill.fore_color.rgb = RGBColor.from_string(color)
        return slide

    def drop_unused_placeholders(self, slide):
        for placeholder in list(slide.placeholders):
            if not placeholder.has_text_frame or not placeholder.text_frame.text.strip():
                placeholder._element.getparent().remove(placeholder._element)

    def header(self, slide, spec, ink="text"):
        """Eyebrow + title on a fixed grid; returns the content box."""
        sid, left = spec["id"], self.margin
        width = self.width - 2 * self.margin
        title = next((ph for ph in slide.placeholders if ph.placeholder_format.type in TITLE_TYPES), None)
        if title is not None:
            title.name = f"{sid}:title"
            self.fill_frame(title.text_frame, spec["title"], "title", ink, True)
            title_top, title_bottom = title.top, title.top + title.height
        else:
            title_top, title_bottom = Inches(0.8), Inches(1.6)
            self.text(slide, f"{sid}:title", (left, title_top, width, title_bottom - title_top), spec["title"],
                      MSO_ANCHOR.MIDDLE, size="title", bold=True, align=PP_ALIGN.CENTER if self.centered else None)
        if spec.get("section") and title_top >= Inches(0.45):
            if self.theme["layout"]["section_label"] == "tag":
                size = self.theme["sizes"]["caption"]
                tag_width = Pt(size * (len(spec["section"]) + 2)) + Inches(0.2)
                tag = self.text(slide, f"{sid}:_section", (left, title_top - Inches(0.42), tag_width, Inches(0.32)),
                                spec["section"], MSO_ANCHOR.MIDDLE, size="caption", color="accent", bold=True)
                self.tint(tag.fill, "soft")
            else:
                self.text(slide, f"{sid}:_section", (left, title_top - Inches(0.4), width, Inches(0.35)), spec["section"],
                          MSO_ANCHOR.BOTTOM, size="caption", color="accent", bold=True,
                          align=PP_ALIGN.CENTER if self.centered else None)
        top = title_bottom + Inches(0.2)
        bottom = self.height - Inches(0.85)
        return left, top, width, max(bottom - top, Inches(1))

    def pixels(self, slide, sid, kind):
        """Pixel motif from palette tints: columns of blocks on the cover, a grey staircase on dividers."""
        if kind == "section":
            unit = Inches(0.55)
            cells = [(0, 0, "muted", 35), (1, 0, "text", 75), (2, 0, "muted", 60), (0, 1, "muted", 55),
                     (1, 1, "muted", 25), (0, 2, "muted", 45)]
            for index, (col, row, color, opacity) in enumerate(cells):
                self.rect(slide, f"{sid}:_pixel.{index}",
                          (self.width - unit * (col + 1), self.height - unit * (row + 1), unit, unit), (color, opacity))
            return
        unit, block = Inches(0.2), 3
        palette = [("accent", 100), ("text", 100), ("accent", 55), ("muted", 45), ("accent", 25), ("text", 60)]
        tops, bottoms = [3, 6, 12, 9, 5, 11, 2, 8], [9, 5, 12, 6, 15, 7, 11, 4]
        x0 = int(self.width * 0.6)
        index = 0
        for col, (top_blocks, bottom_blocks) in enumerate(zip(tops, bottoms)):
            x = x0 + unit * col
            for start, count in ((0, top_blocks), (self.height - unit * bottom_blocks, bottom_blocks)):
                for k in range(0, count, block):
                    rows = min(block, count - k)
                    self.rect(slide, f"{sid}:_pixel.{index}", (x, start + unit * k, unit, unit * rows),
                              palette[(col * 2 + k // block) % len(palette)])
                    index += 1

    def page_number(self, slide, sid):
        box = (self.width - self.margin - Inches(1.2), self.height - Inches(0.6), Inches(1.2), Inches(0.35))
        shape = self.text(slide, f"{sid}:_page", box, "‹#›", MSO_ANCHOR.BOTTOM, size="caption", color="muted",
                          align=PP_ALIGN.RIGHT)
        run = shape.text_frame.paragraphs[0].runs[0]._r
        field = run.makeelement(qn("a:fld"), {"id": "{%s}" % str(uuid.uuid4()).upper(), "type": "slidenum"})
        for child in list(run):
            field.append(child)
        run.addprevious(field)
        run.getparent().remove(run)

    def add_references(self):
        used = []
        for spec in self.deck["slides"]:
            used += [key for key in spec.get("sources", []) if key in self.deck["sources"] and key not in used]
        for start in range(0, len(used), 8):
            slide = self.new_slide(self.title_layout)
            box = self.header(slide, {"id": "_references", "title": "참고 문서"})
            frame = self.text(slide, "_references:list", box, "").text_frame
            for number, key in enumerate(used[start:start + 8], start=start + 1):
                source = self.deck["sources"][key]
                paragraph = frame.paragraphs[0] if number == start + 1 else frame.add_paragraph()
                paragraph.space_after = Pt(8)
                run = paragraph.add_run()
                run.text = f"{number}. {source['title']}"
                self.style(run)
                if source.get("url"):
                    link = paragraph.add_run()
                    link.text = f"  {source['url']}"
                    self.style(link, size="caption", color="muted")
            self.page_number(slide, "_references")
            self.drop_unused_placeholders(slide)

    # -- kinds --------------------------------------------------------------
    def add(self, spec):
        kind = spec["kind"]
        dark = (kind == "cover" and self.theme["layout"]["cover"] == "dark") or (
            kind == "section" and self.theme["layout"]["dividers"] == "dark")
        slide = self.new_slide(self.cover_layout if kind == "cover" else self.title_layout,
                               self.theme["colors"]["text"] if dark else None)
        self.dark = dark
        motif = self.theme["layout"]["motif"] == "pixels" and not self.templated and not dark
        if kind in ("cover", "section") and motif:
            self.pixels(slide, spec["id"], kind)
        getattr(self, f"kind_{kind}")(slide, spec)
        if kind != "cover" and not (kind == "section" and motif):
            self.page_number(slide, spec["id"])
        if spec.get("notes"):
            self.fill_notes(slide, spec["notes"])
        self.drop_unused_placeholders(slide)

    def fill_notes(self, slide, notes):
        slide.notes_slide.notes_text_frame.text = notes

    def kind_cover(self, slide, spec):
        sid = spec["id"]
        title = next((ph for ph in slide.placeholders if ph.placeholder_format.type in TITLE_TYPES), None)
        subtitle = next((ph for ph in slide.placeholders
                         if ph.placeholder_format.type in (PP_PLACEHOLDER.SUBTITLE, PP_PLACEHOLDER.BODY)), None)
        left, width = Inches(1.1), self.width - Inches(2.2)
        ink, sub = ("background", "accent") if self.dark else ("text", "muted")
        if self.dark and _contrast(self.theme["colors"]["accent"], self.theme["colors"]["text"]) < 4.5:
            sub = "background"
        if title is None:
            if not self.dark and self.theme["layout"]["cover"] == "bar":
                self.rect(slide, f"{sid}:_accent", (0, 0, Inches(0.28), self.height), "accent")
            title = self.text(slide, f"{sid}:title", (left, Inches(2.4), width, Inches(1.4)), spec["title"],
                              MSO_ANCHOR.BOTTOM, size="title", color=ink, bold=True)
        else:
            title.name = f"{sid}:title"
            self.fill_frame(title.text_frame, spec["title"], "title", ink, True)
        if spec.get("subtitle"):
            if subtitle is not None:
                subtitle.name = f"{sid}:subtitle"
                self.fill_frame(subtitle.text_frame, spec["subtitle"], color=sub)
            else:
                self.text(slide, f"{sid}:subtitle", (left, title.top + title.height + Inches(0.2), width, Inches(0.6)),
                          spec["subtitle"], color=sub)

    def kind_section(self, slide, spec):
        sid = spec["id"]
        title = next((ph for ph in slide.placeholders if ph.placeholder_format.type in TITLE_TYPES), None)
        if title is not None:
            self.header(slide, spec, "background" if self.dark else "text")
            return
        if self.centered or (self.theme["layout"]["motif"] == "pixels" and not self.templated):
            self.text(slide, f"{sid}:title", (self.margin, Inches(2.6), self.width - 2 * self.margin, Inches(1.2)),
                      spec["title"], MSO_ANCHOR.MIDDLE, size="title", bold=True, align=PP_ALIGN.CENTER)
            return
        self.rect(slide, f"{sid}:_accent", (self.margin, Inches(3.1), Inches(0.12), Inches(1.0)), "accent")
        self.text(slide, f"{sid}:title", (self.margin + Inches(0.35), Inches(3.1), self.width - 3 * self.margin, Inches(1.0)),
                  spec["title"], MSO_ANCHOR.MIDDLE, size="title", color="background" if self.dark else "text", bold=True)

    def items_column(self, slide, sid, prefix, items, box, color="text"):
        left, top, width, height = box
        row = min(ROW + Inches(0.15), Emu(int(height / max(len(items), 1))))
        for index, item in enumerate(items):
            y = top + row * index
            self.rect(slide, f"{sid}:_mark.{prefix}{index}", (left, y + Inches(0.17), Inches(0.09), Inches(0.09)),
                      "accent")
            self.text(slide, f"{sid}:{prefix}{index}", (left + Inches(0.2), y, width - Inches(0.2), row), item, color=color)

    def kind_points(self, slide, spec):
        sid = spec["id"]
        left, top, width, height = self.header(slide, spec)
        items = spec["items"]
        if self.grid and 2 <= len(items) <= 4 and all(isinstance(item, dict) for item in items):
            tile_width = Emu(int(width / len(items)))
            y, box_height = self.grid_box(top, height, Inches(2.6))
            for index, item in enumerate(items):
                self.tile(slide, sid, f"items.{index}", f"_tile.{index}", (left + tile_width * index, y, tile_width, box_height),
                          item["term"], item.get("text"), title_field="term")
            return
        if self.grid:
            row = min(Inches(0.9), Emu(int(height / len(items))))
            term_width = int(width * 0.32)
            for index, item in enumerate(items):
                y = top + row * index
                self.rect(slide, f"{sid}:_rule.{index}", (left, y, width, Pt(0.75)), "muted")
                if isinstance(item, dict):
                    self.text(slide, f"{sid}:items.{index}.term", (left, y, term_width, row), item["term"],
                              MSO_ANCHOR.MIDDLE, bold=True)
                    if item.get("text"):
                        self.text(slide, f"{sid}:items.{index}.text", (left + term_width, y, width - term_width, row),
                                  item["text"], MSO_ANCHOR.MIDDLE, color="muted")
                else:
                    self.text(slide, f"{sid}:items.{index}", (left, y, width, row), item, MSO_ANCHOR.MIDDLE)
            self.rect(slide, f"{sid}:_rule.{len(items)}", (left, top + row * len(items), width, Pt(0.75)), "muted")
            return
        row = min(Inches(0.85), Emu(int(height / len(items))))
        term_width = int(width * 0.32)
        for index, item in enumerate(items):
            y = top + row * index
            self.rect(slide, f"{sid}:_mark.{index}", (left, y + Inches(0.17), Inches(0.09), Inches(0.09)),
                      "accent")
            if isinstance(item, dict):
                self.text(slide, f"{sid}:items.{index}.term", (left + Inches(0.2), y, term_width, row), item["term"], bold=True)
                if item.get("text"):
                    self.text(slide, f"{sid}:items.{index}.text",
                              (left + Inches(0.2) + term_width, y, width - term_width - Inches(0.2), row), item["text"],
                              color="muted")
            else:
                self.text(slide, f"{sid}:items.{index}", (left + Inches(0.2), y, width - Inches(0.2), row), item)

    def kind_cards(self, slide, spec):
        sid = spec["id"]
        left, top, width, height = self.header(slide, spec)
        cards = spec["cards"]
        card_width = Emu(int((width - GAP * (len(cards) - 1)) / len(cards)))
        if self.grid:
            card_width = Emu(int(width / len(cards)))
            y, box_height = self.grid_box(top, height)
            for index, card in enumerate(cards):
                self.tile(slide, sid, f"cards.{index}", f"_card.{index}", (left + card_width * index, y, card_width, box_height),
                          card["title"], card.get("text"), card.get("items"), number=index + 1)
            return
        pad = Inches(0.2)
        content = max((Inches(0.9) if card.get("text") else 0) + len(card.get("items", [])) * (ROW + Inches(0.15))
                      for card in cards)
        card_height = min(height, Inches(3.6), max(Inches(1.6), 2 * pad + Inches(0.6) + content))
        for index, card in enumerate(cards):
            x = left + (card_width + GAP) * index
            self.panel(slide, f"{sid}:_card.{index}", (x, top, card_width, card_height))
            inner = card_width - 2 * pad
            self.text(slide, f"{sid}:cards.{index}.title", (x + pad, top + pad, inner, Inches(0.5)), card["title"],
                      size="body", bold=True)
            y = top + pad + Inches(0.6)
            if card.get("text"):
                self.text(slide, f"{sid}:cards.{index}.text", (x + pad, y, inner, Inches(0.8)), card["text"], color="muted")
                y += Inches(0.9)
            if card.get("items"):
                self.items_column(slide, sid, f"cards.{index}.items.", card["items"],
                                  (x + pad, y, inner, top + card_height - pad - y))

    def kind_compare(self, slide, spec):
        sid = spec["id"]
        left, top, width, height = self.header(slide, spec)
        column_width = Emu(int((width - GAP) / 2))
        if self.grid:
            head, pad = Inches(0.6), Inches(0.2)
            for index, column in enumerate(spec["columns"]):
                x = left + (column_width + GAP) * index
                y, box_height = self.grid_box(top, height)
                self.outline(slide, f"{sid}:_column.{index}", (x, y, column_width, box_height))
                self.rect(slide, f"{sid}:_band.{index}", (x, y, column_width, head), "accent")
                self.text(slide, f"{sid}:columns.{index}.title", (x + pad, y, column_width - 2 * pad, head),
                          column["title"], MSO_ANCHOR.MIDDLE, size="body", color="background", bold=True)
                self.items_column(slide, sid, f"columns.{index}.items.", column["items"],
                                  (x + pad, y + head + pad, column_width - 2 * pad, box_height - head - 2 * pad))
            return
        for index, column in enumerate(spec["columns"]):
            x = left + (column_width + GAP) * index
            self.rect(slide, f"{sid}:_band.{index}", (x, top, column_width, Inches(0.06)), "accent")
            self.text(slide, f"{sid}:columns.{index}.title", (x, top + Inches(0.15), column_width, Inches(0.55)),
                      column["title"], size="body", bold=True)
            self.items_column(slide, sid, f"columns.{index}.items.", column["items"],
                              (x, top + Inches(0.85), column_width, height - Inches(0.85)))

    def kind_steps(self, slide, spec):
        sid = spec["id"]
        left, top, width, height = self.header(slide, spec)
        steps = spec["steps"]
        arrow = Inches(0.35)
        step_width = Emu(int((width - arrow * (len(steps) - 1)) / len(steps)))
        if self.grid:
            step_width = Emu(int(width / len(steps)))
            y, box_height = self.grid_box(top, height, Inches(2.8))
            for index, step in enumerate(steps):
                self.tile(slide, sid, f"steps.{index}", f"_steps.{index}", (left + step_width * index, y, step_width, box_height),
                          step["title"], step.get("text"), number=index + 1, corner=True)
            return
        circle = Inches(0.55)
        for index, step in enumerate(steps):
            x = left + (step_width + arrow) * index
            badge = self.rect(slide, f"{sid}:_steps.{index}.no", (x, top, circle, circle), "soft", MSO_SHAPE.OVAL)
            self.fill_frame(badge.text_frame, str(index + 1), color="accent", bold=True, align=PP_ALIGN.CENTER)
            badge.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
            self.text(slide, f"{sid}:steps.{index}.title", (x, top + circle + Inches(0.15), step_width, Inches(0.5)),
                      step["title"], size="body", bold=True)
            if step.get("text"):
                self.text(slide, f"{sid}:steps.{index}.text", (x, top + circle + Inches(0.7), step_width, Inches(1.2)),
                          step["text"], color="muted")
            if index < len(steps) - 1:
                self.rect(slide, f"{sid}:_arrow.{index}",
                          (x + step_width + Inches(0.07), top + Inches(0.14), arrow - Inches(0.14), Inches(0.27)),
                          "solid", MSO_SHAPE.RIGHT_ARROW)

    def side_items(self, slide, spec, box):
        left, top, width, height = box
        if not spec.get("items"):
            return box
        main = int(width * 0.62)
        self.items_column(slide, spec["id"], "items.", spec["items"], (left + main + GAP, top, width - main - GAP, height))
        return left, top, main, height

    def kind_image(self, slide, spec):
        sid = spec["id"]
        left, top, width, height = self.side_items(slide, spec, self.header(slide, spec))
        path = self.base / spec["image"]
        if not path.is_file():
            raise DeckError(f"{sid}: 이미지 파일이 없습니다: {spec['image']}")
        caption_height = Inches(0.4) if spec.get("caption") else 0
        pixel_width, pixel_height = Image.from_file(str(path)).size
        area_height = height - caption_height
        scale = min(width / pixel_width, area_height / pixel_height)
        picture_width, picture_height = int(pixel_width * scale), int(pixel_height * scale)
        picture = slide.shapes.add_picture(str(path), left, top, picture_width, picture_height)
        picture.name = f"{sid}:image"
        if spec.get("caption"):
            self.text(slide, f"{sid}:caption", (left, top + picture_height + Inches(0.05), width, Inches(0.35)),
                      spec["caption"], size="caption", color="muted")

    def kind_table(self, slide, spec):
        sid = spec["id"]
        left, top, width, height = self.header(slide, spec)
        table_spec = spec["table"]
        rows, columns = len(table_spec["rows"]) + 1, len(table_spec["header"])
        row_height = min(Inches(0.7 if self.grid else 0.55), Emu(int(height / rows)))
        shape = slide.shapes.add_table(rows, columns, left, top, width, row_height * rows)
        shape.name = f"{sid}:table"
        table = shape.table
        for column in range(columns):
            table.columns[column].width = Emu(int(width / columns))
        for row_index in range(rows):
            table.rows[row_index].height = row_height
            values = table_spec["header"] if row_index == 0 else table_spec["rows"][row_index - 1]
            for column, value in enumerate(values):
                cell = table.cell(row_index, column)
                header = row_index == 0
                if header or row_index % 2 == 0:
                    self.tint(cell.fill, ("accent" if self.grid else "soft") if header else "surface")
                else:
                    cell.fill.background()
                cell.vertical_anchor = MSO_ANCHOR.MIDDLE
                self.fill_frame(cell.text_frame, value, color="background" if header and self.grid else "text",
                                bold=header)

    def kind_code(self, slide, spec):
        sid = spec["id"]
        left, top, width, height = self.side_items(slide, spec, self.header(slide, spec))
        lines = spec["code"].count("\n") + 1
        size = "body" if lines <= 12 else "caption"
        line_height = Pt(self.theme["sizes"][size] * 1.25)
        box_height = min(height, line_height * lines + Inches(0.4))
        if self.grid:
            box_height = max(box_height, min(height, Inches(3.2)))
        shape = self.text(slide, f"{sid}:code", (left, top, width, box_height), spec["code"], size=size,
                          color="background" if self.grid else "text")
        self.tint(shape.fill, "text" if self.grid else "surface")
        frame = shape.text_frame
        frame.word_wrap = False
        frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = Inches(0.2)


def build(deck: dict, deck_path: Path, out_path: Path) -> Path:
    base = Path(deck_path).resolve().parent
    template = deck.get("template")
    if template:
        template_path = base / str(template)
        if not template_path.is_file():
            raise DeckError(f"template 파일이 없습니다: {template}")
        prs = _open_template(template_path)
        _clear_slides(prs)
        _ensure_notes_body(prs)
    else:
        prs = Presentation()
        prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    theme = resolve(deck, prs if template else None)
    painter = Painter(prs, theme, base, deck, bool(template))
    slides = deck["slides"]
    # A trailing cover-kind slide is the closing slide, so references go right before it.
    closing = slides[-1] if len(slides) > 1 and slides[-1]["kind"] == "cover" else None
    for spec in slides[:-1] if closing else slides:
        painter.add(spec)
    painter.add_references()
    if closing:
        painter.add(closing)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        prs.save(str(out_path))
    except PermissionError as error:
        raise DeckError(f"{out_path}: 저장할 수 없습니다. PowerPoint에서 파일을 닫고 다시 실행하세요.") from error
    return out_path
