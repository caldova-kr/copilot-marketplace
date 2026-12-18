import math
import re
from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE, PP_PLACEHOLDER
from pptx.enum.text import MSO_AUTO_SIZE, PP_ALIGN
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.oxml.ns import qn
from pptx.util import Inches, Length, Pt

from .model import DeckError, Finding
from .shapes import split_name
from .theme import _color_hex, resolve

PROMPT = re.compile(r"click to (add|edit)|텍스트를 입력|제목을 입력|부제목을 입력|lorem ipsum|xxxx", re.IGNORECASE)
TOLERANCE = Pt(1)
MIN_OVERLAP = Inches(0.05)
LINE_SPACING = 1.2
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


def _em(char: str) -> float:
    code = ord(char)
    if char == " ":
        return 0.28
    if 0x1100 <= code <= 0x11FF or 0x3000 <= code <= 0x9FFF or 0xAC00 <= code <= 0xD7A3 or 0xFF00 <= code <= 0xFFEF:
        return 1.0
    if char in "ilI.,:;'|!()[]":
        return 0.3
    if char.isupper():
        return 0.65
    return 0.56


def _width(text: str, size: int, mono: bool = False) -> float:
    if mono:  # Consolas: every Latin character, space included, is 0.55 em; Hangul falls back to a full em
        # A tab stops at least four columns on, as code editors and PowerPoint's default stops do.
        return sum(2.2 if char == "\t" else 1.0 if _em(char) == 1.0 else 0.55 for char in text) * size
    return sum(_em(char) for char in text) * size


def wrap(text: str, size: int, available: float) -> list:
    """Approximate PowerPoint word wrapping; returns the text of each rendered line."""
    if "\v" in text or "\n" in text:
        return [line for part in re.split(r"[\v\n]", text) for line in wrap(part, size, available)]
    lines, current = [], ""
    for token in re.findall(r"\S+\s*", text) or [""]:
        word = token.rstrip()
        if _width(current + word, size) <= available + 1:
            current += token
            continue
        if current.strip():
            lines.append(current.rstrip())
            current = ""
        while _width(word, size) > available + 1 and len(word) > 1:
            cut = 1
            while cut < len(word) and _width(word[:cut + 1], size) <= available + 1:
                cut += 1
            lines.append(word[:cut])
            word = word[cut:]
        current = word + token[len(token.rstrip()):]
    lines.append(current.rstrip())
    return lines


def _identity(x, y):
    return x, y


def _walk(shapes, mapping=_identity):
    """Yield (shape, slide-space bounding box, (width, height), bounds, shown axes, place) through group scaling and
    rotation; place maps a point in the shape's own unrotated frame to slide space."""
    for shape in shapes:
        left, top, width, height = _box(shape)
        center_x, center_y = left + width / 2, top + height / 2
        angle = math.radians(getattr(shape, "rotation", 0) or 0)
        cos, sin = math.cos(angle), math.sin(angle)

        def place(x, y, cx=center_x, cy=center_y, cos=cos, sin=sin):
            dx, dy = x - cx, y - cy
            return mapping(cx + dx * cos - dy * sin, cy + dx * sin + dy * cos)

        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            xfrm = shape._element.grpSpPr.find(qn("a:xfrm"))
            offset, extent = xfrm.find(qn("a:chOff")), xfrm.find(qn("a:chExt"))
            scale_x = width / int(extent.get("cx")) if int(extent.get("cx")) else 1.0
            scale_y = height / int(extent.get("cy")) if int(extent.get("cy")) else 1.0

            flip_x, flip_y = xfrm.get("flipH") in ("1", "true"), xfrm.get("flipV") in ("1", "true")

            def child(x, y, sx=scale_x, sy=scale_y, ox=int(offset.get("x")), oy=int(offset.get("y")), l=left, t=top,
                      place=place, cx=center_x, cy=center_y, fx=flip_x, fy=flip_y):
                gx, gy = l + (x - ox) * sx, t + (y - oy) * sy
                # A flipped group mirrors its children about its center before rotating.
                return place(2 * cx - gx if fx else gx, 2 * cy - gy if fy else gy)

            yield from _walk(shape.shapes, child)
            continue
        def bounds(local_height, left=left, top=top, width=width, place=place):
            """Slide-space bounding box of the shape at a given local height (auto-fit boxes grow)."""
            corners = [place(x, y) for x, y in ((left, top), (left + width, top), (left, top + local_height),
                                                (left + width, top + local_height))]
            xs, ys = [x for x, _ in corners], [y for _, y in corners]
            return min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)

        origin = place(left, top)
        axes = tuple(math.dist(origin, place(*corner)) for corner in ((left + width, top), (left, top + height)))
        # Text is measured in the shape's own coordinates: a scaled group scales its text along with the box.
        # Pictures compare the displayed axis lengths, so a group stretched on one axis shows as distortion.
        yield shape, bounds(height), (width, height), bounds, axes, place


COLOR_TAGS = tuple(f"{A}{tag}" for tag in ("srgbClr", "schemeClr", "sysClr", "scrgbClr", "hslClr", "prstClr"))


def _hex(node):
    """RGB hex of a literal DrawingML color; preset names stay as a marker that never matches the contract."""
    if node.tag == f"{A}prstClr":
        return f"prstClr:{node.get('val', '')}"
    try:
        return (_color_hex(node) or "").upper() or None
    except (DeckError, TypeError, ValueError):
        return None


def _scheme(master) -> dict:
    """Theme colors of a slide master by name, including bg1/tx1-style aliases from its color map."""
    theme = etree.fromstring(master.part.part_related_by(RT.THEME).blob).find(f".//{A}clrScheme")
    colors = {}
    for slot in theme if theme is not None else []:
        value = next(iter(slot), None)
        if value is not None and _hex(value):
            colors[slot.tag.split("}")[1]] = _hex(value)
    clr_map = master._element.find(qn("p:clrMap"))
    for alias, target in (clr_map.attrib.items() if clr_map is not None else []):
        if target in colors:
            colors[alias] = colors[target]
    return colors


FILLS = tuple(f"{A}{tag}" for tag in ("noFill", "solidFill", "gradFill", "blipFill", "pattFill", "grpFill"))


def _style_overridden(element, ref):
    """Whether a p:style reference is replaced by spPr (or unused), so its color never shows."""
    if ref.get("idx") == "0":
        return True
    props = element.find(qn("p:spPr"))
    name = ref.tag.split("}")[1]
    if name == "fillRef":
        return props is not None and any(props.find(tag) is not None for tag in FILLS)
    if name == "lnRef":
        line = props.find(f"{A}ln") if props is not None else None
        return line is not None and any(line.find(tag) is not None for tag in FILLS)
    if name == "fontRef":
        # The style's font color shows on text runs that set no color of their own.
        runs = element.iter(qn("a:r"))
        return all(run.find(qn("a:rPr")) is not None and any(run.find(qn("a:rPr")).find(tag) is not None for tag in FILLS)
                   for run in runs if (run.findtext(qn("a:t")) or "").strip())
    return True  # effect references: effects aren't checked


# Lighter tones (transparency, tint, lighten) of a contract color stay inside the contract.
LIGHTER = {"alpha", "alphaMod", "alphaOff", "tint", "lumMod", "lumOff"}


def _tone(node, value):
    """The color value, or a marked value when a transform shifts hue, saturation or darkens it."""
    transforms = {child.tag.split("}")[1]: child.get("val") for child in node}
    # lumMod/lumOff map luminance L to L * mod + off; it never darkens only when off >= 0 and mod + off >= 1.
    mod = int(transforms.get("lumMod") or 100000) / 100000
    off = int(transforms.get("lumOff") or 0) / 100000
    darkened = off < 0 or mod + off < 1
    shifted = [name for name in transforms if name not in LIGHTER]
    return f"{value}+{(shifted or ['lumMod'])[0]}" if shifted or darkened else value


def _colors(element, scheme):
    """(hex, is_text) for every color that shows, including p:style fill/line colors spPr doesn't override."""
    for node in element.iter(*COLOR_TAGS):
        ancestors = list(node.iterancestors())
        style = next((parent for parent in ancestors if parent.tag == qn("p:style")), None)
        ref = None
        if style is not None:
            ref = next(parent for parent in ancestors if parent.getparent() is style)
            if _style_overridden(style.getparent(), ref):
                continue
        value = scheme.get(node.get("val", "")) if node.tag == f"{A}schemeClr" else _hex(node)
        if value:
            text = (ref is not None and ref.tag == qn("a:fontRef")) or any(
                parent.tag.endswith(("}rPr", "}defRPr", "}endParaRPr")) for parent in ancestors)
            yield _tone(node, value), text


def _frames(shape):
    if shape.has_text_frame:
        yield shape.text_frame
    if getattr(shape, "has_table", False) and shape.has_table:
        for row in shape.table.rows:
            for cell in row.cells:
                yield cell.text_frame


def _box(shape):
    return shape.left or 0, shape.top or 0, shape.width or 0, shape.height or 0


def check(pptx_path: Path, deck=None) -> list:
    try:
        prs = Presentation(str(pptx_path))
    except Exception as error:  # python-pptx raises several types for broken packages
        raise DeckError(f"{pptx_path}: PPT 파일을 열 수 없습니다 ({error})") from error
    contract = None
    if deck is not None:
        theme = resolve(deck, prs if deck.get("template") else None)
        contract = {
            "fonts": {theme["font"], "Consolas"},  # Consolas: the builder's code font
            "sizes": {Pt(size) for size in theme["sizes"].values()},
            "colors": set(theme["colors"].values()) | {theme["background"]},
        }
        body_size = Pt(theme["sizes"]["body"])
    else:
        body_size = Pt(18)

    findings = []
    seen = set()
    schemes = {}

    def add(level, rule, slide_id, field, message, suggest=""):
        key = (rule, slide_id, field)
        if key not in seen:
            seen.add(key)
            findings.append(Finding(level, slide_id, field, rule, message, suggest))

    for number, slide in enumerate(prs.slides, start=1):
        placed = []
        # Each slide resolves theme colors through its own master; decks can carry several masters.
        master = slide.slide_layout.slide_master
        scheme = schemes.get(master.part.partname)
        if scheme is None:
            scheme = schemes[master.part.partname] = _scheme(master)
        for shape, box, (width, height), bounds, (shown_width, shown_height), _ in _walk(slide.shapes):
            parts = split_name(shape.name)
            slide_id, field = parts if parts else (f"slide{number}", shape.name)
            # Diagram shapes use meaning colors and their own sizes; their overlaps with each other are allowed below.
            drawn = field.startswith("_diagram.")
            left, top = box[0], box[1]
            if (left < -TOLERANCE or top < -TOLERANCE or left + box[2] > prs.slide_width + TOLERANCE
                    or top + box[3] > prs.slide_height + TOLERANCE):
                add("error", "off-slide", slide_id, field, "도형이 슬라이드 밖으로 나갑니다.")

            if shape.is_placeholder and shape.has_text_frame and not shape.text_frame.text.strip():
                add("error", "empty-placeholder", slide_id, field, "비어 있는 자리표시자가 남아 있습니다.", "삭제하거나 내용 채우기")
            # Pictures inserted into picture placeholders are p:pic too but report a placeholder shape type.
            if shape._element.tag == qn("p:pic"):
                pixel_width, pixel_height = shape.image.size
                visible_width = pixel_width * (1 - shape.crop_left - shape.crop_right)
                visible_height = pixel_height * (1 - shape.crop_top - shape.crop_bottom)
                if visible_width <= 0 or visible_height <= 0:
                    add("error", "image-cropped", slide_id, field, "이미지가 모두 잘려 보이지 않습니다.", "자르기를 되돌리거나 이미지 삭제")
                elif shown_height and abs((shown_width / shown_height) / (visible_width / visible_height) - 1) > 0.02:
                    add("error", "image-distorted", slide_id, field, "이미지 가로세로 비율이 원본과 다릅니다.", "원본 비율로 다시 넣기")
                placed.append((slide_id, field, box, shape.name))

            if contract and not drawn:
                for value, text_color in _colors(shape._element, scheme):
                    code = field == "code" or field.endswith(".code")  # syntax colors are the exception
                    if text_color and value not in contract["colors"] and not code:
                        add("warn", "color-contract", slide_id, field, f"테마에 없는 글자 색입니다: {value}")
                    elif not text_color and value not in contract["colors"] | {"FFFFFF"}:
                        add("warn", "fill-contract", slide_id, field, f"테마 3색 밖의 채우기·선 색입니다: {value}",
                            "theme.colors 3색과 그 연한 톤만 사용")
            has_text = False
            for frame in _frames(shape):
                text = frame.text
                if not text.strip():
                    continue
                has_text = True
                # Code may hold masked values such as "xxxx" on purpose.
                if PROMPT.search(text) and not (field == "code" or field.endswith(".code")):
                    add("error", "placeholder-text", slide_id, field, f"자리표시자 안내 문구가 남아 있습니다: {text[:30]}")
                if contract and not drawn:
                    for paragraph in frame.paragraphs:
                        for run in paragraph.runs:
                            if not run.text.strip():
                                continue
                            # Runs without their own font or size show the inherited one, so check that.
                            # Korean text shows the East Asian typeface, other text the Latin one; check both.
                            names = {_inherited_font(shape, paragraph, run, frame._txBody, script)
                                     for script in ("latin", "ea")}
                            size = run.font.size or _inherited_size(shape, paragraph, frame._txBody)
                            for name in sorted(name for name in names if name and not name.startswith("+")
                                               and name not in contract["fonts"]):
                                add("warn", "font-contract", slide_id, field, f"테마에 없는 글꼴입니다: {name}")
                            if size and size not in contract["sizes"]:
                                add("warn", "size-contract", slide_id, field, f"테마에 없는 글자 크기입니다: {size.pt:g}pt")
                if frame.auto_size == MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE:
                    add("warn", "autofit", slide_id, field, "자동 글자 축소가 켜져 있어 크기 규칙이 흐트러집니다.", "상자를 키우거나 문구 줄이기")
            if has_text and shape.has_text_frame:
                frame = shape.text_frame
                grows = frame.auto_size == MSO_AUTO_SIZE.SHAPE_TO_FIT_TEXT
                overflow, needed = _overflows(frame, width, height, float("inf"),
                                              lambda paragraph: _inherited_size(shape, paragraph) or body_size,
                                              add, slide_id, field,
                                              lambda paragraph: _paragraph_indent(shape, paragraph))
                if grows and needed > height:
                    # The box grows to fit; map the grown local box to slide space for bounds and overlap.
                    box = bounds(needed)
                    overflow = box[1] + box[3] > prs.slide_height + TOLERANCE
                    if (box[0] < -TOLERANCE or box[1] < -TOLERANCE
                            or box[0] + box[2] > prs.slide_width + TOLERANCE) and not overflow:
                        add("error", "off-slide", slide_id, field, "자동으로 커진 텍스트 상자가 슬라이드 밖으로 나갑니다.")
                # Shrink-to-fit text is scaled down by PowerPoint; the autofit warning already covers it.
                if overflow and frame.auto_size != MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE:
                    add("error", "text-overflow", slide_id, field, "텍스트가 상자 높이를 넘칠 가능성이 높습니다.", "문구 줄이기 또는 슬라이드 나누기")
                # Highlight badges are drawn on top of their image on purpose.
                if not field.startswith("_highlight."):
                    placed.append((slide_id, field, box, shape.name))
            if has_text and getattr(shape, "has_table", False) and shape.has_table:
                placed.append((slide_id, field, box, shape.name))
                table = shape.table
                widths, heights = [column.width for column in table.columns], [row.height for row in table.rows]
                for row_index, row in enumerate(table.rows):
                    for column_index, cell in enumerate(row.cells):
                        if cell.is_spanned:
                            continue
                        cell_width = sum(widths[column_index:column_index + cell.span_width])
                        cell_height = sum(heights[row_index:row_index + cell.span_height])
                        frame = cell.text_frame
                        if frame.auto_size == MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE:
                            continue  # PowerPoint shrinks it; the autofit warning covers it
                        if _overflows(frame, cell_width, cell_height, cell_height,
                                      lambda paragraph: _inherited_size(shape, paragraph, frame._txBody) or body_size,
                                      add, slide_id, field,
                                      lambda paragraph: _paragraph_indent(shape, paragraph, frame._txBody))[0]:
                            add("error", "text-overflow", slide_id, field, "표 셀 내용이 행 높이를 넘칩니다.", "셀 문구 줄이기 또는 표 나누기")

        for index, (slide_id, field, box, _) in enumerate(placed):
            left, top, width, height = box
            for _, other_field, other, other_name in placed[:index]:
                other_left, other_top, other_width, other_height = other
                overlap_x = min(left + width, other_left + other_width) - max(left, other_left)
                overlap_y = min(top + height, other_top + other_height) - max(top, other_top)
                if overlap_x > MIN_OVERLAP and overlap_y > MIN_OVERLAP:
                    add("error", "overlap", slide_id, field, f"'{other_name}'와 겹칩니다.")
        for slide_id, field, label in _crossings(slide):
            add("warn", "diagram-crossing", slide_id, field, f"연결선이 '{label}' 위를 지납니다.",
                "architecture.yaml에서 서브넷 width·순서나 링크 끝을 바꾸거나, 개요는 flows: cross로")
    return findings


def _freeform_points(shape, place=lambda x, y: (x, y)):
    """Points of a freeform line in slide space (EMU), or None for other shapes. The shape's own flip is applied
    here; place adds its rotation and any group transforms (see _walk)."""
    path = shape._element.find(f".//{qn('a:custGeom')}/{qn('a:pathLst')}/{qn('a:path')}")
    if path is None:
        return None
    left, top, width, height = _box(shape)
    scale_x = width / int(path.get("w")) if int(path.get("w", 0)) else 0
    scale_y = height / int(path.get("h")) if int(path.get("h", 0)) else 0
    xfrm = shape._element.spPr.find(qn("a:xfrm"))
    flip_x = xfrm is not None and xfrm.get("flipH") in ("1", "true")
    flip_y = xfrm is not None and xfrm.get("flipV") in ("1", "true")
    points = []
    for point in path.iter(qn("a:pt")):
        x, y = int(point.get("x")) * scale_x, int(point.get("y")) * scale_y
        points.append(place(left + (width - x if flip_x else x), top + (height - y if flip_y else y)))
    return points


def _glyph_box(shape, place):
    """Slide-space box the text itself covers: a label box is often as wide as its slot, the words only fill the
    middle."""
    left, top, width, height = _box(shape)
    widths = []
    for paragraph in shape.text_frame.paragraphs:
        size = next((run.font.size for run in paragraph.runs if run.font.size), None) or Pt(6)
        widths.append((_width(paragraph.text, size), paragraph.alignment))
    glyphs = min(width, max(value for value, _ in widths))
    align = widths[0][1]
    start = left + {PP_ALIGN.CENTER: (width - glyphs) / 2, PP_ALIGN.RIGHT: width - glyphs}.get(align, 0)
    return _mapped(place, start, top, glyphs, height)


def _mapped(place, left, top, width, height):
    """Slide-space bounding box of a local box after rotation and group transforms."""
    corners = [place(x, y) for x, y in ((left, top), (left + width, top), (left, top + height),
                                        (left + width, top + height))]
    xs, ys = [x for x, _ in corners], [y for _, y in corners]
    return min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)


def _hits(a, b, box, inset=Inches(0.015)):
    """True when segment a-b runs through the inside of box (Liang-Barsky clipping)."""
    left, top, width, height = box
    x0, y0, x1, y1 = left + inset, top + inset, left + width - inset, top + height - inset
    if x1 <= x0 or y1 <= y0:
        return False
    low, high = 0.0, 1.0
    dx, dy = b[0] - a[0], b[1] - a[1]
    for p, q in ((-dx, a[0] - x0), (dx, x1 - a[0]), (-dy, a[1] - y0), (dy, y1 - a[1])):
        if p == 0:
            if q < 0:
                return False
        else:
            t = q / p
            if p < 0:
                low = max(low, t)
            else:
                high = min(high, t)
            if low > high:
                return False
    return True


def _crossings(slide):
    """Diagram connectors running over icons or names. Connectors stop just outside the boxes they join, so any
    icon or name a connector runs through is an unrelated one, whether the engine or a later edit put it there."""
    lines, things = [], []
    # Through groups too: grouping diagram shapes in PowerPoint keeps their names, and must not hide a crossing.
    for shape, box, _, _, _, place in _walk(slide.shapes):
        parts = split_name(shape.name)
        if not parts or not parts[1].startswith("_diagram."):
            continue
        points = _freeform_points(shape, place)
        if points and len(points) >= 2:
            lines.append((parts, points))
        elif shape._element.tag == qn("p:pic"):
            things.append((box, shape._element.nvPicPr.cNvPr.get("descr") or "아이콘"))
        elif shape.has_text_frame and shape.text_frame.text.strip():
            text = shape.text_frame.text.replace("\n", " ")
            # Names are text boxes and only the words count; a lettered box is a stand-in icon, all of it counts.
            if shape.shape_type == MSO_SHAPE_TYPE.TEXT_BOX:
                things.append((_glyph_box(shape, place), text))
            else:
                things.append((box, f"{text} 아이콘"))
    for (slide_id, field), points in lines:
        for box, label in things:
            if any(_hits(a, b, box) for a, b in zip(points, points[1:])):
                yield slide_id, field, label
                break


def _style_size(container, level):
    """Size (hundredths of a point) from a list style (a:lstStyle, p:titleStyle, ...) at a paragraph level."""
    if container is None:
        return None
    level_props = container.find(qn(f"a:lvl{level + 1}pPr"))
    props = level_props.find(qn("a:defRPr")) if level_props is not None else None
    return int(props.get("sz")) if props is not None and props.get("sz") else None


def _defaults(shape, paragraph, body=None):
    """Run defaults (a:defRPr) a paragraph inherits, nearest first: paragraph, its text body, placeholder layout and
    master placeholders, then the master title/body text style."""
    level = paragraph.level
    props = paragraph._p.find(qn("a:pPr"))
    yield props.find(qn("a:defRPr")) if props is not None else None
    bodies = [body if body is not None else shape._element.find(qn("p:txBody"))]
    if shape.is_placeholder:
        try:
            layout = shape._base_placeholder
            for source in (layout, layout._base_placeholder if layout is not None else None):
                bodies.append(source._element.find(qn("p:txBody")) if source is not None else None)
        except (AttributeError, KeyError):
            pass
    containers = [item.find(qn("a:lstStyle")) if item is not None else None for item in bodies]
    if shape.is_placeholder:
        kind = shape.placeholder_format.type
        style = "p:titleStyle" if kind in (PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.CENTER_TITLE) else "p:bodyStyle"
        styles = shape.part.slide_layout.slide_master._element.find(qn("p:txStyles"))
        containers.append(styles.find(qn(style)) if styles is not None else None)
    for container in containers:
        level_props = container.find(qn(f"a:lvl{level + 1}pPr")) if container is not None else None
        yield level_props.find(qn("a:defRPr")) if level_props is not None else None


def _inherited_font(shape, paragraph, run, body=None, script="latin"):
    """Typeface a run shows for a script (latin or ea): its own, then the nearest inherited default."""
    props = run._r.find(qn("a:rPr"))
    for source in [props, *_defaults(shape, paragraph, body)]:
        font = source.find(qn(f"a:{script}")) if source is not None else None
        if font is not None and font.get("typeface"):
            return font.get("typeface")
    return None


def _paragraph_indent(shape, paragraph, body=None):
    """Left and right paragraph margins (marL, marR) from the paragraph or its inherited list styles."""
    sources = [paragraph._p.find(qn("a:pPr"))]
    sources += [default.getparent() for default in _defaults(shape, paragraph, body) if default is not None]
    left = right = None
    for source in sources:
        if source is None:
            continue
        if left is None and source.get("marL") is not None:
            left = int(source.get("marL"))
        if right is None and source.get("marR") is not None:
            right = int(source.get("marR"))
    return left or 0, right or 0


def _inherited_size(shape, paragraph, body=None):
    """Font size a run without its own size gets from the nearest inherited default."""
    for source in _defaults(shape, paragraph, body):
        if source is not None and source.get("sz"):
            return Pt(int(source.get("sz")) / 100)
    return None


def _segments(paragraph, default_size):
    """Split a paragraph at line breaks into (text, size), sizing each line by its own runs."""
    segments, text, sizes, unsized = [], "", [], False
    for child in paragraph._p:
        tag = child.tag.split("}")[1]
        if tag == "br":
            segments.append((text, sizes, unsized))
            text, sizes, unsized = "", [], False
        elif tag in ("r", "fld"):
            node = child.find(qn("a:t"))
            text += (node.text or "") if node is not None else ""
            props = child.find(qn("a:rPr"))
            if props is not None and props.get("sz"):
                sizes.append(Pt(int(props.get("sz")) / 100))
            else:
                unsized = True  # runs without their own size use the inherited size
    segments.append((text, sizes, unsized))
    fallback = default_size(paragraph)
    return [(line, max(line_sizes + ([fallback] if missing or not line_sizes else [])))
            for line, line_sizes, missing in segments]


URL_LINE = re.compile(r"^(https?://)?[\w.-]+\.[a-z]{2,}(:\d+)?([/?#]\S*)?$", re.IGNORECASE)


def _overflows(frame, width, height, room, default_size, add, slide_id, field, indent=lambda paragraph: (0, 0)):
    """Estimate wrapped text height and return (overflows, needed height); reports wide lines and orphans too."""
    box_width = width - frame.margin_left - frame.margin_right
    needed = frame.margin_top + frame.margin_bottom
    mono = any(run.font.name == "Consolas" for paragraph in frame.paragraphs for run in paragraph.runs)
    for paragraph in frame.paragraphs:
        spacing = paragraph.line_spacing
        left, right = indent(paragraph)
        # Paragraph margins (bullet indents) narrow the lines.
        available = max(box_width - left - right, Pt(12))
        for text, size in _segments(paragraph, default_size):
            if frame.word_wrap is False:
                lines = re.split(r"[\v\n]", text)
                if any(_width(line, size, mono) > available * 1.02 for line in lines):
                    add("error", "text-overflow", slide_id, field, "줄바꿈 없는 텍스트가 상자 폭을 넘습니다.", "줄을 나누거나 상자 넓히기")
            else:
                lines = wrap(text, size, available)
                last = lines[-1].replace(" ", "")
                # Wrapped URLs aren't prose, so a short last piece of an address isn't an orphan.
                if len(lines) > 1 and 0 < len(last) <= 2 and not URL_LINE.match(text.strip()):
                    add("warn", "orphan-line", slide_id, field, f"마지막 줄에 '{last}'만 남습니다.", "문구를 줄이거나 상자 폭 조정")
            # LINE_SPACING is PowerPoint's single-spacing line height, so a multiple of 1.0 means 1.2x the font size.
            line_height = spacing if isinstance(spacing, Length) else size * LINE_SPACING * (spacing or 1.0)
            needed += len(lines) * line_height
        needed += (paragraph.space_before or 0) + (paragraph.space_after or 0)
    limit = room if frame.auto_size == MSO_AUTO_SIZE.SHAPE_TO_FIT_TEXT else height
    return needed > limit * 1.08, needed
