import re

from lxml import etree
from pptx.opc.constants import RELATIONSHIP_TYPE as RT

from .model import DeckError

DEFAULT = {
    "font": "Malgun Gothic",
    "sizes": {"title": 28, "body": 16, "caption": 11},
    "colors": {"text": "1F2937", "muted": "6B7280", "accent": "0078D4"},
}
# Shape fills reuse the three theme colors at reduced opacity, so the palette never grows.
TINTS = {"surface": ("muted", 12), "soft": ("accent", 15), "solid": ("muted", 100)}
HEX = re.compile(r"^[0-9A-Fa-f]{6}$")
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


def template_font(prs):
    theme = prs.slide_masters[0].part.part_related_by(RT.THEME)
    node = etree.fromstring(theme.blob).find(f".//{A}minorFont")
    if node is None:
        return None
    for child in ("ea", "latin"):
        element = node.find(f"{A}{child}")
        if element is not None and element.get("typeface"):
            return element.get("typeface")
    return None


def resolve(deck: dict, template=None) -> dict:
    theme = deck.get("theme") or {}
    if not isinstance(theme, dict):
        raise DeckError("theme: font, sizes, colors 매핑이 필요합니다.")
    unknown = set(theme) - set(DEFAULT)
    if unknown:
        raise DeckError(f"theme: {', '.join(sorted(unknown))}은(는) 쓸 수 없습니다. 글꼴은 theme.font 하나만 지정합니다.")
    font = theme.get("font") or (template_font(template) if template is not None else None) or DEFAULT["font"]
    if not isinstance(font, str) or not font.strip():
        raise DeckError("theme.font: 글꼴 이름 하나가 필요합니다.")
    result = {"font": font}
    for key, limit in (("sizes", "제목·본문·캡션 3단계"), ("colors", "text·muted·accent 3색")):
        section = theme.get(key) or {}
        if not isinstance(section, dict) or set(section) - set(DEFAULT[key]):
            raise DeckError(f"theme.{key}: {limit}만 지정할 수 있습니다 ({', '.join(DEFAULT[key])}).")
        merged = {**DEFAULT[key], **section}
        for name, value in merged.items():
            if key == "sizes" and (not isinstance(value, (int, float)) or not 6 <= value <= 96):
                raise DeckError(f"theme.sizes.{name}: 6~96 사이 pt 값이 필요합니다.")
            if key == "colors" and not HEX.match(str(value)):
                raise DeckError(f"theme.colors.{name}: 6자리 16진수 색상이 필요합니다.")
        if key == "colors":
            merged = {name: str(value).upper() for name, value in merged.items()}
        result[key] = merged
    return result
