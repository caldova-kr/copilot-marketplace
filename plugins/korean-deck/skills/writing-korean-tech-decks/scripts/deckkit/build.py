import io
import re
import uuid
import zipfile
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE, PP_PLACEHOLDER
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.oxml.slide import CT_NotesMaster
from pptx.parts.image import Image
from pptx.util import Emu, Inches, Pt

from . import diagram
from .check_pptx import _width as text_width
from .check_pptx import wrap as text_wrap
from .model import DeckError
from .theme import TINTS, resolve

TITLE_TYPES = (PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.CENTER_TITLE)
GAP = Inches(0.3)
FOOTER = Inches(0.4)
ROW = Inches(0.45)
CODE_FONT = "Consolas"  # ships with Office on Windows and macOS
CODE_HEADER = Inches(0.36)
# VS Code Light+ / Dark+ token colors; the code block's fill decides which set shows.
SYNTAX = {
    "light": {"comment": "008000", "keyword": "0000FF", "string": "A31515", "number": "098658",
              "tag": "800000", "type": "267F99", "function": "795E26", "name": "001080"},
    "dark": {"comment": "6A9955", "keyword": "569CD6", "string": "CE9178", "number": "B5CEA8",
             "tag": "569CD6", "type": "4EC9B0", "function": "DCDCAA", "name": "9CDCFE"},
}


SECTIONS = "{http://schemas.microsoft.com/office/powerpoint/2010/main}sectionLst"
FOOTERS = (PP_PLACEHOLDER.DATE, PP_PLACEHOLDER.FOOTER, PP_PLACEHOLDER.SLIDE_NUMBER)


def _open_template(path: Path):
    try:
        return _read_template(path)
    except Exception as error:  # zipfile and python-pptx raise many types for broken packages
        raise DeckError(f"{path}: 템플릿을 열 수 없습니다 ({error}). PowerPoint에서 열어 .pptx로 다시 저장하세요.") from error


def _read_template(path: Path):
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
    present = {ph.placeholder_format.type for ph in master.placeholders}
    wanted = {"sldImg": PP_PLACEHOLDER.SLIDE_IMAGE, "body": PP_PLACEHOLDER.BODY}
    next_id = max([int(node.get("id")) for node in master._element.iter(qn("p:cNvPr"))] + [0]) + 1
    for sp in CT_NotesMaster.new_default().cSld.spTree.iterchildren(qn("p:sp")):
        ph = sp.find(".//" + qn("p:ph"))
        if ph is not None and ph.get("type") in wanted and wanted[ph.get("type")] not in present:
            sp.find(".//" + qn("p:cNvPr")).set("id", str(next_id))
            next_id += 1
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


def _syntax_role(token):
    from pygments.token import Comment, Keyword, Name, Number, Operator, String

    for role, kinds in (("comment", (Comment,)), ("string", (String,)), ("number", (Number,)),
                        ("type", (Keyword.Type, Name.Class, Name.Builtin)), ("keyword", (Keyword, Operator.Word)),
                        ("tag", (Name.Tag,)), ("function", (Name.Function, Name.Decorator)),
                        ("name", (Name.Attribute, Name.Variable))):
        if any(token in kind for kind in kinds):
            return role
    return None


def code_lines(code: str, lang):
    """Lines of (text, role) runs and the language's display name; plain runs when Pygments or the lexer is missing."""
    plain = [[(line, None)] if line else [] for line in code.split("\n")]
    if not lang:
        return plain, None
    try:
        from pygments import lex
        from pygments.lexers import get_lexer_by_name
        from pygments.util import ClassNotFound
    except ImportError:
        return plain, str(lang)
    try:
        lexer = get_lexer_by_name(str(lang), stripnl=False, ensurenl=False)
    except ClassNotFound:
        return plain, str(lang)
    lines = [[]]
    for token, value in lex(code, lexer):
        role = _syntax_role(token)
        for index, part in enumerate(value.split("\n")):
            if index:
                lines.append([])
            if part and lines[-1] and lines[-1][-1][1] == role:
                lines[-1][-1] = (lines[-1][-1][0] + part, role)
            elif part:
                lines[-1].append((part, role))
    # The slide must show the source text exactly; fall back when a lexer rewrites it.
    if "\n".join("".join(text for text, _ in line) for line in lines) != code:
        return plain, lexer.name
    return lines, lexer.name


def _blend(color: str, ground: str, alpha: float) -> str:
    """The solid color a fill of `color` at `alpha` shows on top of `ground`."""
    channels = [round(int(color[i:i + 2], 16) * alpha + int(ground[i:i + 2], 16) * (1 - alpha)) for i in (0, 2, 4)]
    return "".join(f"{value:02X}" for value in channels)


def _short_url(url: str) -> str:
    """Display form of a source URL: no scheme, and no locale segment on Learn (the link still resolves)."""
    url = re.sub(r"^https?://(www\.)?", "", url)
    return re.sub(r"^(learn\.microsoft\.com)/[a-z]{2}-[a-z]{2}/", r"\1/", url)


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
        named = {layout.name: layout for layout in prs.slide_layouts}
        self.mapped = {}
        for kind, name in deck.get("layouts", {}).items():
            if name not in named:
                raise DeckError(f"layouts.{kind}: 템플릿에 '{name}' 레이아웃이 없습니다. 있는 레이아웃: {', '.join(named)}")
            self.mapped[kind] = named[name]
        self.dark = False

    # -- text primitives -------------------------------------------------
    def color(self, name):
        if name == "panel":
            # White panels on light themes; on dark themes panels take the slide background so text stays readable.
            return "FFFFFF" if _contrast("FFFFFF", self.theme["colors"]["text"]) >= 4.5 else self.theme["background"]
        return self.theme["background"] if name == "background" else self.theme["colors"][name]

    def style(self, run, size="body", color="text", bold=False):
        font = run.font
        font.name = self.theme["font"]
        font.size = Pt(self.theme["sizes"][size])
        font.bold = bold
        if color is not None:  # None keeps the template placeholder's own text color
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

    def panel_fill(self):
        return "background" if self.theme["layout"]["panels"] == "outlined" else "surface"

    def ink_on(self, fill):
        """Muted text when it stays readable (4.5:1) on the blended fill, otherwise the main text color."""
        color, opacity = TINTS.get(fill, (fill, 100))
        shown = _blend(self.color(color), self.theme["background"], opacity / 100)
        return "muted" if _contrast(self.theme["colors"]["muted"], shown) >= 4.5 else "text"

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
    def framed(self):
        return self.theme["layout"]["frame"] == "bars" and not self.templated

    def running_header(self, slide, sid, section):
        half = Emu(int((self.width - 2 * self.margin) / 2))
        self.text(slide, f"{sid}:_deck", (self.margin, Inches(0.3), half, Inches(0.3)), self.deck["title"],
                  MSO_ANCHOR.MIDDLE, size="caption", color="muted", bold=True)
        if section:
            self.text(slide, f"{sid}:_section", (self.margin + half, Inches(0.3), half, Inches(0.3)), section,
                      MSO_ANCHOR.MIDDLE, size="caption", bold=True, align=PP_ALIGN.RIGHT)

    def footer_band(self, slide, sid):
        self.rect(slide, f"{sid}:_footer", (0, self.height - FOOTER, self.width, FOOTER), "text")

    def outline(self, slide, name, box):
        shape = self.rect(slide, name, box, "panel")
        shape.line.color.rgb = RGBColor.from_string(self.theme["colors"]["muted"])
        shape.line.width = Pt(0.75)
        return shape

    def tile(self, slide, sid, base, decor, box, title, text=None, items=None, number=None, title_field="title",
             head=False):
        """Card with a navy top bar (or a navy header block holding the number) and left-aligned content."""
        x, y, w, h = box
        pad = Inches(0.2)
        self.outline(slide, f"{sid}:{decor}", box)
        align = None
        if head:
            block = self.rect(slide, f"{sid}:{decor}.head", (x, y, w, Inches(0.42)), "text")
            self.fill_frame(block.text_frame, f"{number:02d}", size="caption", color="background", bold=True,
                            align=PP_ALIGN.CENTER)
            block.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
            title_top, align = y + Inches(0.42) + pad, PP_ALIGN.CENTER
        else:
            self.rect(slide, f"{sid}:{decor}.bar", (x, y, w, Inches(0.06)), "text")
            title_top = y + Inches(0.06) + pad
            if number is not None:
                self.text(slide, f"{sid}:{decor}.no", (x + pad, title_top, w - 2 * pad, Inches(0.3)), f"{number:02d}",
                          size="caption", color="accent", bold=True)
                title_top += Inches(0.3)
        self.text(slide, f"{sid}:{base}.{title_field}", (x + pad, title_top, w - 2 * pad, Inches(0.6)), title,
                  size="body", bold=True, align=align)
        inner = title_top + Inches(0.7)
        if text:
            text_height = Inches(0.8) if items else max(y + h - pad - inner, Inches(0.4))
            self.text(slide, f"{sid}:{base}.text", (x + pad, inner, w - 2 * pad, text_height), text,
                      color="muted", align=align)
            inner += text_height
        if items:
            self.items_column(slide, sid, f"{base}.items.", items, (x + pad, inner, w - 2 * pad, y + h - pad - inner))

    @staticmethod
    def tile_height(height, entries, head=False, numbered=True):
        """Fit tiles to their content (title, text, items) so short cards don't leave empty boxes."""
        top = Inches(0.84) if head else Inches(0.26) + (Inches(0.3) if numbered else 0)
        needed = max(top + Inches(0.7) + (Inches(0.9) if entry.get("text") else 0)
                     + len(entry.get("items") or []) * (ROW + Inches(0.15)) + Inches(0.3) for entry in entries)
        return min(height, max(needed, Inches(2.2)))

    # -- slide scaffolding -----------------------------------------------
    def new_slide(self, layout, background=None, art=False):
        """art: cover/divider layouts whose template background (e.g. a stock photo) must stay visible."""
        slide = self.prs.slides.add_slide(layout)
        color = background or self.theme["background"]
        if self.templated:
            # Templates keep their own backgrounds; only an explicit theme.background repaints content slides.
            fill = background or (self.theme.get("background_set") and not art)
        else:
            fill = background or color != "FFFFFF"
        if fill:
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
            if spec.get("section") and not self.framed and title.top < Inches(0.45):
                title.top = Inches(0.45)  # make room for the eyebrow instead of dropping it
            title_top, title_bottom = title.top, title.top + title.height
        else:
            title_top, title_bottom = Inches(0.8), Inches(1.6)
            self.text(slide, f"{sid}:title", (left, title_top, width, title_bottom - title_top), spec["title"],
                      MSO_ANCHOR.MIDDLE, size="title", bold=True)
        if self.framed:
            self.running_header(slide, sid, spec.get("section"))
        elif spec.get("section"):
            if self.theme["layout"]["section_label"] == "tag":
                size = self.theme["sizes"]["caption"]
                tag_width = Pt(size * (len(spec["section"]) + 2)) + Inches(0.2)
                tag = self.text(slide, f"{sid}:_section", (left, title_top - Inches(0.42), tag_width, Inches(0.32)),
                                spec["section"], MSO_ANCHOR.MIDDLE, size="caption", color="accent", bold=True)
                self.tint(tag.fill, "soft")
            else:
                self.text(slide, f"{sid}:_section", (left, title_top - Inches(0.4), width, Inches(0.35)), spec["section"],
                          MSO_ANCHOR.BOTTOM, size="caption", color="accent", bold=True)
        top = title_bottom + Inches(0.2)
        bottom = self.height - Inches(0.85)
        return left, top, width, max(bottom - top, Inches(1))

    def page_number(self, slide, sid):
        if self.framed:
            self.footer_band(slide, sid)
            box = (self.width - self.margin - Inches(1.2), self.height - FOOTER, Inches(1.2), FOOTER)
            shape = self.text(slide, f"{sid}:_page", box, "‹#›", MSO_ANCHOR.MIDDLE, size="caption", color="background",
                              align=PP_ALIGN.RIGHT)
        else:
            box = (self.width - self.margin - Inches(1.2), self.height - Inches(0.6), Inches(1.2), Inches(0.35))
            shape = self.text(slide, f"{sid}:_page", box, "‹#›", MSO_ANCHOR.BOTTOM, size="caption",
                              color="background" if self.dark else "muted", align=PP_ALIGN.RIGHT)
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
        if not used:
            return
        self.dark = False
        sources = self.deck["sources"]
        headings = set()
        if any(sources[key].get("group") for key in used):
            # Grouped: a bold group name, then one linked title per line under it.
            groups = {}
            for key in used:
                groups.setdefault(sources[key].get("group") or "", []).append(key)
            entries, addresses = [], []
            for name, keys in groups.items():
                if name:
                    headings.add(len(entries))
                    entries.append((name, ""))
                    addresses.append("")
                entries += [(sources[key]["title"], "") for key in keys]
                addresses += [sources[key]["url"] for key in keys]
        else:
            entries = [(f"{number}. {sources[key]['title']}", _short_url(sources[key].get("url", "")))
                       for number, key in enumerate(used, start=1)]
            addresses = [sources[key].get("url", "") for key in used]
        slide, box = self.reference_slide()
        # One slide is preferred: body size in one column, then caption size in two columns, then two columns without
        # the gap between entries (three for grouped lists), then linked titles without the address line; split only
        # if all of them overflow.
        layouts = [("body", 1, Pt(3)), ("caption", 2, Pt(3)), ("caption", 2, 0)] + ([("caption", 3, 0)] if headings else [])
        size, columns, spacing = next((layout for layout in layouts
                                       if self.reference_fits(entries, box, *layout, headings)), (None, None, None))
        if size is None:
            entries = [(title, "") for title, _ in entries]
            size, columns, spacing = "caption", 2, 0
        width = Emu(int((box[2] - GAP * (columns - 1)) / columns))
        index = 0
        while index < len(entries):
            for column in range(columns):
                frame = self.text(slide, f"_references:list{'.' + str(column) if column else ''}",
                                  (box[0] + (width + GAP) * column, box[1], width, box[3]), "").text_frame
                room, first = box[3] - Inches(0.2), index
                while index < len(entries):
                    needed = self.reference_height(entries[index], width, size, spacing)
                    if index in headings and index + 1 < len(entries):
                        # A group name stays with its first document.
                        needed += self.reference_height(entries[index + 1], width, size, spacing)
                    if index > first and needed > room:
                        break
                    needed = self.reference_height(entries[index], width, size, spacing)
                    room -= needed
                    title, url = entries[index]
                    paragraph = frame.paragraphs[0] if index == first else frame.add_paragraph()
                    paragraph.space_after = spacing
                    run = paragraph.add_run()
                    run.text = title
                    self.style(run, size=size, bold=index in headings)
                    if not url and addresses[index]:
                        run.hyperlink.address = addresses[index]  # the title itself opens the page
                    if url:
                        paragraph.add_line_break()
                        link = paragraph.add_run()
                        link.text = url
                        link.hyperlink.address = addresses[index]
                        self.style(link, size="caption", color="muted")
                    index += 1
                if index >= len(entries):
                    break
            self.page_number(slide, "_references")
            self.drop_unused_placeholders(slide)
            if index < len(entries):
                slide, box = self.reference_slide()

    def reference_slide(self):
        slide = self.new_slide(self.title_layout)
        slide._element.cSld.set("name", "_references")
        return slide, self.header(slide, {"id": "_references", "title": "참고 문서"})

    def reference_fits(self, entries, box, size, columns, spacing, headings=()):
        width = Emu(int((box[2] - GAP * (columns - 1)) / columns))
        heights = [self.reference_height(entry, width, size, spacing) for entry in entries]
        room, column = box[3] - Inches(0.2), 0
        left = room
        for index, height in enumerate(heights):
            if height > room:
                return False  # one entry taller than a whole column: try the next layout
            # A group name needs room for its first document too.
            together = height + (heights[index + 1] if index in headings and index + 1 < len(heights) else 0)
            if together > room:
                return False  # a group name and its first document must share a column
            if together > left:
                column, left = column + 1, room
                if column >= columns:
                    return False
            left -= height
        return True

    def reference_height(self, entry, width, size="body", spacing=Pt(3)):
        title, url = entry
        title_size, url_size = Pt(self.theme["sizes"][size]), Pt(self.theme["sizes"]["caption"])
        lines = len(text_wrap(title, title_size, width - Inches(0.2))) * title_size
        if url:
            lines += len(text_wrap(url, url_size, width - Inches(0.2))) * url_size
        return lines * 1.2 + spacing

    # -- kinds --------------------------------------------------------------
    def add(self, spec):
        kind = spec["kind"]
        # Templates keep their own cover and divider backgrounds (e.g. stock photos) and theme text colors.
        dark = not self.templated and ((kind == "cover" and self.theme["layout"]["cover"] == "dark") or (
            kind == "section" and self.theme["layout"]["dividers"] == "dark"))
        slide = self.new_slide(self.mapped.get(kind) or (self.cover_layout if kind == "cover" else self.title_layout),
                               self.theme["colors"]["text"] if dark else None, art=kind in ("cover", "section"))
        self.dark = dark
        # The slide ID tells the slide the builder made from a PowerPoint duplicate, which copies the name.
        slide._element.cSld.set("name", f"{spec['id']}@{slide.slide_id}")
        getattr(self, f"kind_{kind}")(slide, spec)
        if kind != "cover":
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
            if not self.dark:
                self.rect(slide, f"{sid}:_accent", (0, 0, Inches(0.28), self.height), "accent")
            title = self.text(slide, f"{sid}:title", (left, Inches(2.4), width, Inches(1.4)), spec["title"],
                              MSO_ANCHOR.BOTTOM, size="title", color=ink, bold=True)
        else:
            # Template covers often put light text on a photo; keep the layout's own colors there.
            title.name = f"{sid}:title"
            self.fill_frame(title.text_frame, spec["title"], "title", None if self.templated else ink, True)
        if spec.get("subtitle"):
            if subtitle is not None:
                subtitle.name = f"{sid}:subtitle"
                self.fill_frame(subtitle.text_frame, spec["subtitle"], color=None if self.templated else sub)
            else:
                self.text(slide, f"{sid}:subtitle", (left, title.top + title.height + Inches(0.2), width, Inches(0.6)),
                          spec["subtitle"], color=sub)
        if self.framed and self.dark:
            self.rect(slide, f"{sid}:_rule", (left, Inches(5.0), Inches(2.4), Inches(0.05)), "accent")

    def kind_section(self, slide, spec):
        sid = spec["id"]
        title = next((ph for ph in slide.placeholders if ph.placeholder_format.type in TITLE_TYPES), None)
        if title is not None:
            self.header(slide, spec, None if self.templated else "background" if self.dark else "text")
            return
        if self.framed:
            left = Inches(1.1)
            self.text(slide, f"{sid}:title", (left, Inches(2.6), self.width - 2 * left, Inches(1.2)), spec["title"],
                      MSO_ANCHOR.BOTTOM, size="title", color="background" if self.dark else "text", bold=True)
            self.rect(slide, f"{sid}:_rule", (left, Inches(4.1), Inches(2.4), Inches(0.05)), "accent")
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
            tile_width = Emu(int((width - GAP * (len(items) - 1)) / len(items)))
            for index, item in enumerate(items):
                self.tile(slide, sid, f"items.{index}", f"_tile.{index}",
                          (left + (tile_width + GAP) * index, top, tile_width, self.tile_height(height, items)),
                          item["term"], item.get("text"), number=index + 1, title_field="term")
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
            for index, card in enumerate(cards):
                self.tile(slide, sid, f"cards.{index}", f"_card.{index}",
                          (left + (card_width + GAP) * index, top, card_width, self.tile_height(height, cards)),
                          card["title"], card.get("text"), card.get("items"), number=index + 1)
            return
        card_height = min(height, Inches(3.6))
        pad = Inches(0.2)
        for index, card in enumerate(cards):
            x = left + (card_width + GAP) * index
            self.panel(slide, f"{sid}:_card.{index}", (x, top, card_width, card_height))
            inner = card_width - 2 * pad
            self.text(slide, f"{sid}:cards.{index}.title", (x + pad, top + pad, inner, Inches(0.5)), card["title"],
                      size="body", bold=True)
            y = top + pad + Inches(0.6)
            if card.get("text"):
                self.text(slide, f"{sid}:cards.{index}.text", (x + pad, y, inner, Inches(0.8)), card["text"],
                          color=self.ink_on(self.panel_fill()))
                y += Inches(0.9)
            if card.get("items"):
                self.items_column(slide, sid, f"cards.{index}.items.", card["items"],
                                  (x + pad, y, inner, top + card_height - pad - y))

    def placeholder_boxes(self, slide, kinds):
        """Boxes of a mapped layout's content placeholders, left to right; empty for automatic layouts."""
        found = [ph for ph in slide.placeholders if ph.placeholder_format.type in kinds]
        return sorted(((ph.left, ph.top, ph.width, ph.height) for ph in found), key=lambda box: box[0])

    def kind_compare(self, slide, spec):
        sid = spec["id"]
        left, top, width, height = self.header(slide, spec)
        column_width = Emu(int((width - GAP) / 2))
        boxes = self.placeholder_boxes(slide, (PP_PLACEHOLDER.OBJECT, PP_PLACEHOLDER.BODY)) if "compare" in self.mapped else []
        if len(boxes) >= 2:
            # Use the template's two content areas for the columns.
            for index, column in enumerate(spec["columns"]):
                x, y, w, h = boxes[index]
                self.rect(slide, f"{sid}:_band.{index}", (x, y, w, Inches(0.06)), "accent")
                self.text(slide, f"{sid}:columns.{index}.title", (x, y + Inches(0.15), w, Inches(0.55)),
                          column["title"], size="body", bold=True)
                self.items_column(slide, sid, f"columns.{index}.items.", column["items"],
                                  (x, y + Inches(0.85), w, h - Inches(0.85)))
            return
        if self.grid:
            head, pad = Inches(0.6), Inches(0.2)
            for index, column in enumerate(spec["columns"]):
                x = left + (column_width + GAP) * index
                longest = max(len(item["items"]) for item in spec["columns"])
                y, box_height = top, min(height, max(Inches(2.2), head + 2 * pad + longest * (ROW + Inches(0.15))))
                self.outline(slide, f"{sid}:_column.{index}", (x, y, column_width, box_height))
                self.rect(slide, f"{sid}:_band.{index}", (x, y, column_width, head), "text")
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
            box_height = self.tile_height(height, steps, head=True)
            for index, step in enumerate(steps):
                x = left + (step_width + arrow) * index
                self.tile(slide, sid, f"steps.{index}", f"_steps.{index}", (x, top, step_width, box_height),
                          step["title"], step.get("text"), number=index + 1, head=True)
                if index < len(steps) - 1:
                    self.rect(slide, f"{sid}:_arrow.{index}",
                              (x + step_width + Inches(0.09), top + Inches(1.0), arrow - Inches(0.18), Inches(0.2)),
                              "text", MSO_SHAPE.RIGHT_ARROW)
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

    def picture(self, slide, name, relative, box):
        """Fit an image inside the box at its original ratio; returns the bottom edge."""
        left, top, width, height = box
        path = self.base / relative
        if not path.is_file():
            raise DeckError(f"{name}: 이미지 파일이 없습니다: {relative}")
        pixel_width, pixel_height = Image.from_file(str(path)).size
        scale = min(width / pixel_width, height / pixel_height)
        picture_width, picture_height = int(pixel_width * scale), int(pixel_height * scale)
        picture = slide.shapes.add_picture(str(path), left + int((width - picture_width) / 2), top,
                                           picture_width, picture_height)
        picture.name = name
        return top + picture_height

    def kind_image(self, slide, spec):
        self.image_content(slide, spec)
        # Alt text for screen readers and PowerPoint's accessibility check: the caption, else the slide title.
        for shape in slide.shapes:
            if shape.name.startswith(f"{spec['id']}:image"):
                shape._element.nvPicPr.cNvPr.set("descr", spec.get("caption") or spec["title"])
        self.highlight(slide, spec)

    def highlight(self, slide, spec):
        """Outline parts of the placed image(s) with the accent color; the image itself stays unedited."""
        sid = spec["id"]
        for index, item in enumerate(spec.get("highlights", [])):
            name = f"{sid}:image.{item['image']}" if isinstance(spec["image"], list) else f"{sid}:image"
            picture = next(shape for shape in slide.shapes if shape.name == name)
            x, y, w, h = item["box"]
            left, top = picture.left + int(picture.width * x), picture.top + int(picture.height * y)
            width, height = int(picture.width * w), int(picture.height * h)
            if item.get("style") == "underline":
                mark = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, left, top + height, left + width, top + height)
            else:
                mark = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, left, top, width, height)
                mark.fill.background()
                mark.shadow.inherit = False
            mark.name = f"{sid}:_highlight.{index}"
            mark.line.color.rgb = RGBColor.from_string(self.color("accent"))
            mark.line.width = Pt(2.5)
            if item.get("label"):
                # A numbered badge in the margin left of the image, level with the mark, so it never covers the
                # captured content; the notes refer to the marks by number.
                size = Inches(0.26)
                badge_top = top + height - size // 2 if item.get("style") == "underline" else top
                badge = slide.shapes.add_shape(MSO_SHAPE.OVAL, max(picture.left - size - Inches(0.02), 0),
                                               max(badge_top, 0), size, size)
                badge.name = f"{sid}:_highlight.{index}.label"
                self.tint(badge.fill, "accent")
                badge.line.fill.background()
                badge.shadow.inherit = False
                frame = badge.text_frame
                self.fill_frame(frame, item["label"], size="caption", color="background", bold=True,
                                align=PP_ALIGN.CENTER)
                frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
                frame.vertical_anchor = MSO_ANCHOR.MIDDLE

    def image_content(self, slide, spec):
        sid = spec["id"]
        caption_height = Inches(0.4) if spec.get("caption") else 0
        frames = self.placeholder_boxes(slide, (PP_PLACEHOLDER.PICTURE,)) if "image" in self.mapped else []
        if frames:
            # Fit images inside the template's picture placeholder; the caption goes in its caption area.
            self.header(slide, spec)
            left, top, width, height = self.side_items(slide, spec, frames[0])
            if isinstance(spec["image"], list):
                half = Emu(int((width - GAP) / 2))
                for index, relative in enumerate(spec["image"]):
                    self.picture(slide, f"{sid}:image.{index}", relative, (left + (half + GAP) * index, top, half, height))
            else:
                self.picture(slide, f"{sid}:image", spec["image"], (left, top, width, height))
            captions = self.placeholder_boxes(slide, (PP_PLACEHOLDER.BODY,))
            if spec.get("caption"):
                box = captions[0] if captions else (left, top + height + Inches(0.05), width, Inches(0.35))
                self.text(slide, f"{sid}:caption", box, spec["caption"], size="caption", color="muted")
            return
        if isinstance(spec["image"], list):
            left, top, width, height = self.header(slide, spec)
            half = Emu(int((width - GAP) / 2))
            bottom = max(self.picture(slide, f"{sid}:image.{index}", relative,
                                      (left + (half + GAP) * index, top, half, height - caption_height))
                         for index, relative in enumerate(spec["image"]))
        else:
            left, top, width, height = self.side_items(slide, spec, self.header(slide, spec))
            path = self.base / spec["image"]
            pixel_width, pixel_height = Image.from_file(str(path)).size if path.is_file() else (1, 1)
            scale = min(width / pixel_width, (height - caption_height) / pixel_height)
            # Left-align single images so the caption and items line up with the image edge.
            bottom = self.picture(slide, f"{sid}:image", spec["image"],
                                  (left, top, int(pixel_width * scale), height - caption_height))
        if spec.get("caption"):
            self.text(slide, f"{sid}:caption", (left, bottom + Inches(0.05), width, Inches(0.35)),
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
                    self.tint(cell.fill, ("text" if self.grid else "soft") if header else "surface")
                elif self.grid:
                    self.tint(cell.fill, "panel")
                else:
                    cell.fill.background()
                cell.vertical_anchor = MSO_ANCHOR.MIDDLE
                self.fill_frame(cell.text_frame, value, color="background" if header and self.grid else "text",
                                bold=header)

    def code_size(self, codes, width):
        """Body size unless the code is long or its widest line would not fit at body size."""
        lines = max(code.count("\n") + 1 for code in codes)
        widest = max((line for code in codes for line in code.split("\n")), key=lambda line: text_width(line, 1, True))
        fits = text_width(widest, Pt(self.theme["sizes"]["body"]), True) <= width - self.gutter(codes, "body") - Inches(0.45)
        return "body" if lines <= 12 and fits else "caption"

    def gutter(self, codes, size):
        digits = len(str(max(code.count("\n") + 1 for code in codes)))
        return Emu(int(text_width("0" * digits, Pt(self.theme["sizes"][size]), True))) + Inches(0.3)

    def code_height(self, codes, size, lang):
        lines = max(code.count("\n") + 1 for code in codes)
        return Pt(self.theme["sizes"][size] * 1.2) * lines + Inches(0.3) + (CODE_HEADER if lang else 0)

    def code_run(self, paragraph, text, size, color, italic=False):
        run = paragraph.add_run()
        run.text = text
        self.style(run, size, None)  # sets the East Asian face to the deck font: Consolas has no Hangul
        run.font.name = CODE_FONT
        run.font.italic = italic or None
        run.font.color.rgb = RGBColor.from_string(color)

    def code_paragraph(self, frame, index, size):
        """A code line; blank lines keep the code size so line numbers stay level with the code."""
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        paragraph.font.size = Pt(self.theme["sizes"][size])
        end = paragraph._p.get_or_add_endParaRPr()
        end.set("sz", str(round(self.theme["sizes"][size] * 100)))  # DrawingML sizes are whole 1/100 pt
        return paragraph

    def code_frame(self, shape, margin):
        frame = shape.text_frame
        frame.word_wrap = False
        frame.auto_size = MSO_AUTO_SIZE.NONE
        frame.margin_left = frame.margin_right = margin
        frame.margin_top = frame.margin_bottom = Inches(0.15)
        return frame

    def code_box(self, slide, name, code, box, size, lang=None):
        """A code block like an editor or Learn page: language bar, line numbers and syntax colors."""
        left, top, width, height = box
        owner, field = name.split(":", 1)
        dark = bool(self.grid)
        fill = "text" if dark else "surface"
        shown = _blend(self.color(TINTS.get(fill, (fill, 100))[0]), self.theme["background"],
                       TINTS.get(fill, (fill, 100))[1] / 100)
        ink = self.color("background" if dark else "text")
        faint = self.color("muted") if _contrast(self.color("muted"), shown) >= 4.5 else ink
        block = self.rect(slide, f"{owner}:_{field}.block", box, fill, MSO_SHAPE.ROUNDED_RECTANGLE)
        block.adjustments[0] = min(0.08, Inches(0.12) / max(min(width, height), 1))
        lines, language = code_lines(code, lang)
        if language:
            bar = self.text(slide, f"{owner}:_{field}.lang", (left, top, width, CODE_HEADER), language,
                            MSO_ANCHOR.MIDDLE, size="caption", color=None)
            bar.text_frame.margin_left = Inches(0.2)
            for run in bar.text_frame.paragraphs[0].runs:
                run.font.color.rgb = RGBColor.from_string(faint)
            rule = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, left, top + CODE_HEADER, left + width, top + CODE_HEADER)
            rule.name = f"{owner}:_{field}.rule"
            rule.line.color.rgb = RGBColor.from_string(faint)
            rule.line.width = Pt(0.75)
            rule.shadow.inherit = False
            top, height = top + CODE_HEADER, height - CODE_HEADER
        gutter = self.gutter([code], size)
        numbers = slide.shapes.add_textbox(left, top, gutter, height)
        numbers.name = f"{owner}:_{field}.lines"
        frame = self.code_frame(numbers, Inches(0.12))
        frame.clear()
        for index in range(len(lines)):
            paragraph = self.code_paragraph(frame, index, size)
            paragraph.alignment = PP_ALIGN.RIGHT
            self.code_run(paragraph, str(index + 1), size, faint)
        shape = slide.shapes.add_textbox(left + gutter, top, width - gutter, height)
        shape.name = name
        frame = self.code_frame(shape, Inches(0.12))
        frame.clear()
        palette = SYNTAX["dark" if _contrast("FFFFFF", shown) > _contrast("000000", shown) else "light"]
        for index, line in enumerate(lines):
            paragraph = self.code_paragraph(frame, index, size)
            for text, role in line:
                self.code_run(paragraph, text, size, palette.get(role, ink), role == "comment")

    def kind_code(self, slide, spec):
        sid = spec["id"]
        lang = spec.get("lang")
        if spec.get("panels"):
            left, top, width, height = self.header(slide, spec)
            half = Emu(int((width - GAP) / 2))
            codes = [panel["code"] for panel in spec["panels"]]
            size = self.code_size(codes, half)
            title_height = Inches(0.45)
            box_height = min(height - title_height, self.code_height(codes, size, lang))
            for index, panel in enumerate(spec["panels"]):
                x = left + (half + GAP) * index
                self.text(slide, f"{sid}:panels.{index}.title", (x, top, half, title_height), panel["title"],
                          MSO_ANCHOR.MIDDLE, size="body", bold=True)
                self.code_box(slide, f"{sid}:panels.{index}.code", panel["code"],
                              (x, top + title_height, half, box_height), size, lang)
            return
        left, top, width, height = self.side_items(slide, spec, self.header(slide, spec))
        size = self.code_size([spec["code"]], width)
        box_height = min(height, self.code_height([spec["code"]], size, lang))
        if self.grid:
            box_height = max(box_height, min(height, Inches(3.2)))
        self.code_box(slide, f"{sid}:code", spec["code"], (left, top, width, box_height), size, lang)

    def kind_diagram(self, slide, spec):
        left, top, width, height = self.header(slide, spec)
        # Diagrams use the whole width and run down to the page number line; their text is set by the diagram.
        top -= Inches(0.1)
        diagram.render(self, slide, spec, (left, top, width, self.height - Inches(0.6) - top))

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
    try:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        prs.save(str(out_path))
    except PermissionError as error:
        raise DeckError(f"{out_path}: 저장할 수 없습니다. PowerPoint에서 파일을 닫고 다시 실행하세요.") from error
    return out_path
