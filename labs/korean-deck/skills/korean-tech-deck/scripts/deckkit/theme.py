import re

from lxml import etree
from pptx.opc.constants import RELATIONSHIP_TYPE as RT

from .model import DeckError

DEFAULT = {
    "fonts": {"heading": "Malgun Gothic", "body": "Malgun Gothic", "code": "Consolas"},
    "sizes": {"title": 28, "heading": 18, "body": 14, "caption": 10},
    "colors": {"text": "1F2937", "muted": "4B5563", "accent": "0078D4", "inverse": "FFFFFF"},
    "fills": {"surface": "F3F4F6", "line": "D1D5DB"},
}
HEX = re.compile(r"^[0-9A-Fa-f]{6}$")
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


def template_fonts(prs) -> dict:
    theme = prs.slide_masters[0].part.part_related_by(RT.THEME)
    root = etree.fromstring(theme.blob)

    def face(tag):
        node = root.find(f".//{A}{tag}")
        if node is None:
            return None
        for child in ("ea", "latin"):
            element = node.find(f"{A}{child}")
            if element is not None and element.get("typeface"):
                return element.get("typeface")
        return None

    fonts = {}
    if face("majorFont"):
        fonts["heading"] = face("majorFont")
    if face("minorFont"):
        fonts["body"] = face("minorFont")
    return fonts


def resolve(deck: dict, template=None) -> dict:
    theme = deck.get("theme") or {}
    if not isinstance(theme, dict):
        raise DeckError("theme: fonts, sizes, colors 매핑이 필요합니다.")
    fonts = dict(DEFAULT["fonts"])
    if template is not None:
        fonts.update(template_fonts(template))
    result = {"fonts": fonts}
    for key in ("fonts", "sizes", "colors", "fills"):
        section = theme.get(key) or {}
        if not isinstance(section, dict) or set(section) - set(DEFAULT[key]):
            raise DeckError(f"theme.{key}: {', '.join(DEFAULT[key])} 키만 사용할 수 있습니다.")
        merged = {**(fonts if key == "fonts" else DEFAULT[key]), **section}
        for name, value in merged.items():
            if key == "fonts" and (not isinstance(value, str) or not value.strip()):
                raise DeckError(f"theme.fonts.{name}: 글꼴 이름이 필요합니다.")
            if key == "sizes" and (not isinstance(value, (int, float)) or not 6 <= value <= 96):
                raise DeckError(f"theme.sizes.{name}: 6~96 사이 pt 값이 필요합니다.")
            if key in ("colors", "fills") and not HEX.match(str(value)):
                raise DeckError(f"theme.{key}.{name}: 6자리 16진수 색상이 필요합니다.")
        if key in ("colors", "fills"):
            merged = {name: str(value).upper() for name, value in merged.items()}
        result[key] = merged
    return result
