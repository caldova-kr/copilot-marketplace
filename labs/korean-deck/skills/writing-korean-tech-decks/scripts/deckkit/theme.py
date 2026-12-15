import re
from pathlib import Path

import yaml
from lxml import etree
from pptx.opc.constants import RELATIONSHIP_TYPE as RT

from .model import DeckError

PRESETS = Path(__file__).resolve().parents[2] / "assets" / "styles"
LAYOUT = {"cover": ("bar", "dark", "plain"), "dividers": ("light", "dark"), "panels": ("filled", "outlined", "grid"),
          "section_label": ("text", "tag"), "motif": ("none", "pixels"),
          "title": ("left", "center")}
# Shape fills reuse the three theme colors at reduced opacity, so the palette never grows.
TINTS = {"surface": ("muted", 12), "soft": ("accent", 15), "solid": ("muted", 100)}
HEX = re.compile(r"^[0-9A-Fa-f]{6}$")
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


def presets() -> list:
    return sorted(path.stem for path in PRESETS.glob("*.yaml"))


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


def template_colors(prs):
    """Text, muted, accent and background from the template theme, following the master color map."""
    master = prs.slide_masters[0]
    scheme = etree.fromstring(master.part.part_related_by(RT.THEME).blob).find(f".//{A}clrScheme")
    clr_map = master._element.find("{http://schemas.openxmlformats.org/presentationml/2006/main}clrMap")
    if scheme is None or clr_map is None:
        return {}

    def slot(name):
        node = scheme.find(f"{A}{clr_map.get(name, name)}")
        value = next(iter(node), None) if node is not None else None
        if value is None:
            return None
        found = value.get("val") if value.tag == f"{A}srgbClr" else value.get("lastClr")
        return found.upper() if found and HEX.match(found) else None

    colors = {"text": slot("tx1"), "muted": slot("tx2"), "accent": slot("accent1"), "background": slot("bg1")}
    return {key: value for key, value in colors.items() if value}


def resolve(deck: dict, template=None) -> dict:
    name = deck.get("preset") or "fluent"
    if name not in presets():
        raise DeckError(f"preset: {name}은(는) 없는 프리셋입니다. {', '.join(presets())} 중에서 고르세요.")
    base = yaml.safe_load((PRESETS / f"{name}.yaml").read_text(encoding="utf-8"))
    theme = deck.get("theme") or {}
    if not isinstance(theme, dict):
        raise DeckError("theme: font, sizes, colors, background 매핑이 필요합니다.")
    unknown = set(theme) - {"font", "sizes", "colors", "background"}
    if unknown:
        raise DeckError(f"theme: {', '.join(sorted(unknown))}은(는) 쓸 수 없습니다. 글꼴은 theme.font 하나만 지정합니다.")
    font = theme.get("font") or (template_font(template) if template is not None else None) or base["font"]
    if not isinstance(font, str) or not font.strip():
        raise DeckError("theme.font: 글꼴 이름 하나가 필요합니다.")
    result = {"font": font, "layout": {"motif": "none", "title": "left", **base["layout"]}}
    for key, limit in (("sizes", "제목·본문·캡션 3단계"), ("colors", "text·muted·accent 3색")):
        section = theme.get(key) or {}
        if not isinstance(section, dict) or set(section) - set(base[key]):
            raise DeckError(f"theme.{key}: {limit}만 지정할 수 있습니다 ({', '.join(base[key])}).")
        inherited = {k: v for k, v in (template_colors(template) if template is not None else {}).items() if k in base[key]}
        merged = {**base[key], **(inherited if key == "colors" else {}), **section}
        for item, value in merged.items():
            if key == "sizes" and (not isinstance(value, (int, float)) or not 6 <= value <= 96):
                raise DeckError(f"theme.sizes.{item}: 6~96 사이 pt 값이 필요합니다.")
            if key == "colors" and not HEX.match(str(value)):
                raise DeckError(f"theme.colors.{item}: 6자리 16진수 색상이 필요합니다.")
        result[key] = {item: str(value).upper() for item, value in merged.items()} if key == "colors" else merged
    template_background = template_colors(template).get("background") if template is not None else None
    background = str(theme.get("background", template_background or base["background"])).upper()
    if not HEX.match(background):
        raise DeckError("theme.background: 6자리 16진수 색상이 필요합니다.")
    result["background"] = background
    for key, choices in LAYOUT.items():
        if result["layout"].get(key) not in choices:
            raise DeckError(f"preset {name}: layout.{key}는 {', '.join(choices)} 중 하나여야 합니다.")
    return result
