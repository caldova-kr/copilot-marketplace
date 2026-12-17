import colorsys
import re
from pathlib import Path

import yaml
from lxml import etree
from pptx.opc.constants import RELATIONSHIP_TYPE as RT

from .model import DeckError

PRESETS = Path(__file__).resolve().parents[2] / "assets" / "styles"
LAYOUT = {"cover": ("bar", "dark"), "dividers": ("light", "dark"), "panels": ("filled", "outlined", "grid"),
          "section_label": ("text", "tag"), "frame": ("none", "bars")}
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
    # Korean text uses the theme's Hangul script font when there is one, then East Asian, then Latin.
    for element in (node.find(f"{A}font[@script='Hang']"), node.find(f"{A}ea"), node.find(f"{A}latin")):
        if element is not None and element.get("typeface"):
            return element.get("typeface")
    return None


def _color_hex(value):
    """RGB hex of a DrawingML color choice used in theme color slots."""
    tag = value.tag.split("}")[1]
    if tag == "srgbClr":
        return value.get("val")
    if tag == "sysClr":
        return value.get("lastClr")
    if tag == "scrgbClr":
        def encode(linear):
            return 12.92 * linear if linear <= 0.0031308 else 1.055 * linear ** (1 / 2.4) - 0.055
        # Extended-gamut channels may fall outside 0~100%; clamp them to the 8-bit range.
        return "".join(f"{round(min(max(encode(int(value.get(key)) / 100000), 0), 1) * 255):02X}" for key in "rgb")
    if tag == "hslClr":
        red, green, blue = colorsys.hls_to_rgb(int(value.get("hue")) / 21600000, int(value.get("lum")) / 100000,
                                               int(value.get("sat")) / 100000)
        return "".join(f"{round(channel * 255):02X}" for channel in (red, green, blue))
    raise DeckError(f"템플릿 테마 색 형식({tag})을 읽을 수 없습니다. theme.colors와 theme.background로 지정하세요.")


def template_colors(prs, wanted=("text", "muted", "accent", "background")):
    """Text, muted, accent and background from the template theme, following the master color map."""
    master = prs.slide_masters[0]
    scheme = etree.fromstring(master.part.part_related_by(RT.THEME).blob).find(f".//{A}clrScheme")
    clr_map = master._element.find("{http://schemas.openxmlformats.org/presentationml/2006/main}clrMap")
    if scheme is None or clr_map is None:
        return {}

    def slot(name):
        node = scheme.find(f"{A}{clr_map.get(name, name)}")
        # Skip XML comments and processing instructions; take the first color element.
        value = next((child for child in node if isinstance(child.tag, str)), None) if node is not None else None
        if value is None:
            return None
        found = _color_hex(value)
        return found.upper() if found and HEX.match(found) else None

    slots = {"text": "tx1", "muted": "tx2", "accent": "accent1", "background": "bg1"}
    colors = {key: slot(slots[key]) for key in wanted}
    return {key: value for key, value in colors.items() if value}


def resolve(deck: dict, template=None) -> dict:
    name = deck.get("preset") or "fluent"
    if name not in presets():
        raise DeckError(f"preset: {name}은(는) 없는 프리셋입니다. {', '.join(presets())} 중에서 고르세요.")
    base = yaml.safe_load((PRESETS / f"{name}.yaml").read_text(encoding="utf-8"))
    theme = {} if deck.get("theme") is None else deck["theme"]
    if not isinstance(theme, dict):
        raise DeckError("theme: font, sizes, colors, background 매핑이 필요합니다.")
    unknown = set(theme) - {"font", "sizes", "colors", "background"}
    if unknown:
        raise DeckError(f"theme: {', '.join(sorted(map(str, unknown)))}은(는) 쓸 수 없습니다. 글꼴은 theme.font 하나만 지정합니다.")
    if "font" in theme:
        font = theme["font"]
    else:
        font = (template_font(template) if template is not None else None) or base["font"]
    if not isinstance(font, str) or not font.strip():
        raise DeckError("theme.font: 글꼴 이름 하나가 필요합니다.")
    result = {"font": font, "layout": {"frame": "none", **base["layout"]}}
    for key, limit in (("sizes", "제목·본문·캡션 3단계"), ("colors", "text·muted·accent 3색")):
        section = {} if theme.get(key) is None else theme[key]
        if not isinstance(section, dict) or set(section) - set(base[key]):
            raise DeckError(f"theme.{key}: {limit}만 지정할 수 있습니다 ({', '.join(base[key])}).")
        # Template slots are read only for colors the deck leaves unset, so explicit colors bypass unreadable slots.
        needed = [k for k in base[key] if k not in section] if key == "colors" and template is not None else []
        inherited = template_colors(template, needed) if needed else {}
        merged = {**base[key], **(inherited if key == "colors" else {}), **section}
        for item, value in merged.items():
            if key == "sizes" and (not isinstance(value, (int, float)) or not 6 <= value <= 96):
                raise DeckError(f"theme.sizes.{item}: 6~96 사이 pt 값이 필요합니다.")
            if key == "colors" and not HEX.match(str(value)):
                raise DeckError(f"theme.colors.{item}: 6자리 16진수 색상이 필요합니다.")
        result[key] = {item: str(value).upper() for item, value in merged.items()} if key == "colors" else merged
    template_background = (template_colors(template, ["background"]).get("background")
                           if template is not None and "background" not in theme else None)
    background = str(theme.get("background", template_background or base["background"])).upper()
    if not HEX.match(background):
        raise DeckError("theme.background: 6자리 16진수 색상이 필요합니다.")
    result["background"] = background
    result["background_set"] = "background" in theme
    for key, choices in LAYOUT.items():
        if result["layout"].get(key) not in choices:
            raise DeckError(f"preset {name}: layout.{key}는 {', '.join(choices)} 중 하나여야 합니다.")
    return result
