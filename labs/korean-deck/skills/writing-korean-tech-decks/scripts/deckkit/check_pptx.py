import re
from pathlib import Path

from pptx import Presentation
from pptx.enum.dml import MSO_COLOR_TYPE
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.enum.text import MSO_AUTO_SIZE
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

from .model import DeckError, Finding
from .shapes import split_name
from .theme import resolve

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


def _width(text: str, size: int) -> float:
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


IDENTITY = (1.0, 0.0, 1.0, 0.0)


def _walk(shapes, transform=IDENTITY):
    """Yield (shape, slide-space box); group children are mapped through each group's child coordinate space."""
    for shape in shapes:
        box = _map(transform, _box(shape))
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            xfrm = shape._element.grpSpPr.find(qn("a:xfrm"))
            offset, extent = xfrm.find(qn("a:chOff")), xfrm.find(qn("a:chExt"))
            scale_x = box[2] / int(extent.get("cx")) if int(extent.get("cx")) else 1.0
            scale_y = box[3] / int(extent.get("cy")) if int(extent.get("cy")) else 1.0
            child = (scale_x, box[0] - int(offset.get("x")) * scale_x, scale_y, box[1] - int(offset.get("y")) * scale_y)
            yield from _walk(shape.shapes, child)
        else:
            yield shape, box


def _map(transform, box):
    scale_x, shift_x, scale_y, shift_y = transform
    left, top, width, height = box
    return left * scale_x + shift_x, top * scale_y + shift_y, width * scale_x, height * scale_y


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
            "fonts": {theme["font"]},
            "sizes": {Pt(size) for size in theme["sizes"].values()},
            "colors": set(theme["colors"].values()) | {theme["background"]},
        }
        body_size = Pt(theme["sizes"]["body"])
    else:
        body_size = Pt(18)

    findings = []
    seen = set()

    def add(level, rule, slide_id, field, message, suggest=""):
        key = (rule, slide_id, field)
        if key not in seen:
            seen.add(key)
            findings.append(Finding(level, slide_id, field, rule, message, suggest))

    for number, slide in enumerate(prs.slides, start=1):
        placed = []
        for shape, box in _walk(slide.shapes):
            parts = split_name(shape.name)
            slide_id, field = parts if parts else (f"slide{number}", shape.name)
            left, top, width, height = box
            if (left < -TOLERANCE or top < -TOLERANCE or left + width > prs.slide_width + TOLERANCE
                    or top + height > prs.slide_height + TOLERANCE):
                add("error", "off-slide", slide_id, field, "도형이 슬라이드 밖으로 나갑니다.")

            if shape.is_placeholder and shape.has_text_frame and not shape.text_frame.text.strip():
                add("error", "empty-placeholder", slide_id, field, "비어 있는 자리표시자가 남아 있습니다.", "삭제하거나 내용 채우기")
            if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                pixel_width, pixel_height = shape.image.size
                visible_width = pixel_width * (1 - shape.crop_left - shape.crop_right)
                visible_height = pixel_height * (1 - shape.crop_top - shape.crop_bottom)
                if visible_width <= 0 or visible_height <= 0:
                    add("error", "image-cropped", slide_id, field, "이미지가 모두 잘려 보이지 않습니다.", "자르기를 되돌리거나 이미지 삭제")
                elif height and abs((width / height) / (visible_width / visible_height) - 1) > 0.02:
                    add("error", "image-distorted", slide_id, field, "이미지 가로세로 비율이 원본과 다릅니다.", "원본 비율로 다시 넣기")
                placed.append((slide_id, field, box, shape.name))

            if contract:
                for node in shape._element.iter(f"{A}srgbClr"):
                    text_color = any(parent.tag.endswith(("}rPr", "}defRPr", "}endParaRPr")) for parent in node.iterancestors())
                    if not text_color and node.get("val", "").upper() not in contract["colors"] | {"FFFFFF"}:
                        add("warn", "fill-contract", slide_id, field, f"테마 3색 밖의 채우기·선 색입니다: {node.get('val')}",
                            "theme.colors 3색과 그 연한 톤만 사용")
            has_text = False
            for frame in _frames(shape):
                text = frame.text
                if not text.strip():
                    continue
                has_text = True
                if PROMPT.search(text):
                    add("error", "placeholder-text", slide_id, field, f"자리표시자 안내 문구가 남아 있습니다: {text[:30]}")
                if contract:
                    for paragraph in frame.paragraphs:
                        for run in paragraph.runs:
                            if not run.text.strip():
                                continue
                            font = run.font
                            if font.name and font.name not in contract["fonts"]:
                                add("warn", "font-contract", slide_id, field, f"테마에 없는 글꼴입니다: {font.name}")
                            if font.size and font.size not in contract["sizes"]:
                                add("warn", "size-contract", slide_id, field, f"테마에 없는 글자 크기입니다: {font.size.pt:g}pt")
                            if font.color and font.color.type == MSO_COLOR_TYPE.RGB and str(font.color.rgb) not in contract["colors"]:
                                add("warn", "color-contract", slide_id, field, f"테마에 없는 글자 색입니다: {font.color.rgb}")
                if frame.auto_size == MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE:
                    add("warn", "autofit", slide_id, field, "자동 글자 축소가 켜져 있어 크기 규칙이 흐트러집니다.", "상자를 키우거나 문구 줄이기")
            if has_text and shape.has_text_frame:
                placed.append((slide_id, field, box, shape.name))
                if _overflows(shape.text_frame, width, height, prs.slide_height - top, body_size, add, slide_id, field):
                    add("error", "text-overflow", slide_id, field, "텍스트가 상자 높이를 넘칠 가능성이 높습니다.", "문구 줄이기 또는 슬라이드 나누기")
            if has_text and getattr(shape, "has_table", False) and shape.has_table:
                placed.append((slide_id, field, box, shape.name))
                table = shape.table
                for row in table.rows:
                    for column, cell in zip(table.columns, row.cells):
                        if _overflows(cell.text_frame, column.width, row.height, row.height, body_size, add, slide_id, field):
                            add("error", "text-overflow", slide_id, field, "표 셀 내용이 행 높이를 넘칩니다.", "셀 문구 줄이기 또는 표 나누기")

        for index, (slide_id, field, box, _) in enumerate(placed):
            left, top, width, height = box
            for _, _, other, other_name in placed[:index]:
                other_left, other_top, other_width, other_height = other
                overlap_x = min(left + width, other_left + other_width) - max(left, other_left)
                overlap_y = min(top + height, other_top + other_height) - max(top, other_top)
                if overlap_x > MIN_OVERLAP and overlap_y > MIN_OVERLAP:
                    add("error", "overlap", slide_id, field, f"'{other_name}'와 겹칩니다.")
    return findings


def _overflows(frame, width, height, room, body_size, add, slide_id, field) -> bool:
    """Estimate wrapped text height; reports width overflow and orphan lines along the way."""
    available = width - frame.margin_left - frame.margin_right
    needed = frame.margin_top + frame.margin_bottom
    for paragraph in frame.paragraphs:
        # Field runs (slide numbers) are not in paragraph.runs, so read sizes from every rPr.
        sizes = [Pt(int(rpr.get("sz")) / 100) for rpr in paragraph._p.iter(qn("a:rPr")) if rpr.get("sz")]
        size = max(sizes) if sizes else body_size
        text = paragraph.text
        if frame.word_wrap is False:
            lines = re.split(r"[\v\n]", text)
            if any(_width(line, size) > available * 1.02 for line in lines):
                add("error", "text-overflow", slide_id, field, "줄바꿈 없는 텍스트가 상자 폭을 넘습니다.", "줄을 나누거나 상자 넓히기")
        else:
            lines = wrap(text, size, available)
            last = lines[-1].replace(" ", "")
            if len(lines) > 1 and 0 < len(last) <= 2:
                add("warn", "orphan-line", slide_id, field, f"마지막 줄에 '{last}'만 남습니다.", "문구를 줄이거나 상자 폭 조정")
        needed += len(lines) * size * LINE_SPACING
    limit = room if frame.auto_size == MSO_AUTO_SIZE.SHAPE_TO_FIT_TEXT else height
    return needed > limit * 1.08
