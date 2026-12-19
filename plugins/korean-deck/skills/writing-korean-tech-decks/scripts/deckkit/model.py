import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

import yaml

SLIDE_KINDS = ("cover", "section", "points", "cards", "compare", "steps", "image", "table", "code", "diagram")
LANGUAGES = ("ko", "en")
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
DECK_FIELDS = ("id", "title", "version", "audience", "language", "sharing", "sections", "preset", "template",
               "style", "layouts", "theme", "sources", "glossary", "slides")
UNKNOWN = "스킬이 읽지 않는 필드"
SOURCE_FIELDS = ("title", "url", "license", "group")
SLIDE_FIELDS = ("id", "kind", "title", "section", "notes", "sources")
KIND_FIELDS = {
    "cover": ("subtitle",), "section": (), "points": ("items",), "cards": ("cards",), "compare": ("columns",),
    "steps": ("steps",), "image": ("image", "caption", "items", "highlights", "own"), "table": ("table",),
    "code": ("code", "panels", "lang", "items"), "diagram": ("diagram", "regions", "flows"),
}


class DeckError(Exception):
    def __init__(self, messages):
        self.messages = [messages] if isinstance(messages, str) else list(messages)
        super().__init__("\n".join(self.messages))


@dataclass(frozen=True)
class Finding:
    level: str
    slide_id: str
    field: str
    rule: str
    message: str
    suggest: str = ""


def _absolute_url(url: str) -> bool:
    if re.search(r"\s", url):
        return False
    try:
        parts = urlsplit(url)
        parts.port  # raises ValueError for a malformed port
        return parts.scheme in ("http", "https") and bool(parts.hostname)
    except ValueError:
        return False


def read_yaml(path: Path):
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as error:
        raise DeckError(f"{path}: 파일을 읽을 수 없습니다 ({error.strerror})") from error
    except UnicodeError as error:
        raise DeckError(f"{path}: UTF-8 텍스트가 아닙니다. UTF-8로 다시 저장하세요.") from error
    try:
        return yaml.safe_load(text)
    except yaml.YAMLError as error:
        raise DeckError(f"{path}: YAML 형식 오류 - {error}") from error


def _text(value, where, errors, required=True):
    if value is None and not required:
        return None
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        errors.append(f"{where}: 문자열이 필요합니다.")
        return ""
    value = str(value).strip()
    if required and not value:
        errors.append(f"{where}: 값이 비어 있습니다.")
    return value


def _texts(values, where, errors, minimum=1, maximum=None):
    if not isinstance(values, list) or len(values) < minimum or (maximum and len(values) > maximum):
        limit = f"{minimum}~{maximum}개" if maximum else f"{minimum}개 이상"
        errors.append(f"{where}: 항목 {limit}의 목록이 필요합니다.")
        return []
    return [_text(value, f"{where}[{index}]", errors) for index, value in enumerate(values)]


def _mapping(value, where, errors):
    if not isinstance(value, dict):
        errors.append(f"{where}: 항목마다 title 등의 키가 필요합니다.")
        return {}
    return value



def _unknown(mapping, allowed, where, errors, skip=()):
    """Fields the builder never reads would silently vanish from the PPT, so they are rejected."""
    extra = [str(key) for key in mapping if key not in allowed and key not in skip]
    if extra:
        errors.append(f"{where}: {UNKNOWN} {', '.join(extra)} (쓸 수 있는 필드: {', '.join(allowed)})")


def _highlights(slide, where, errors):
    """Marks on an image: {box: [x, y, w, h]} as fractions of the image, image index for pairs,
    style box (outline) or underline, and an optional short label such as a number."""
    highlights = slide.get("highlights", [])
    if not isinstance(highlights, list) or len(highlights) > 3:
        errors.append(f"{where}.highlights: 강조 상자는 3개 이하의 목록이어야 합니다.")
        return []
    count = len(slide["image"]) if isinstance(slide.get("image"), list) else 1
    result = []
    for index, item in enumerate(highlights):
        spot = f"{where}.highlights[{index}]"
        item = _mapping(item, spot, errors)
        _unknown(item, ("image", "box", "style", "label"), spot, errors)
        box, image = item.get("box"), item.get("image", 0)
        if not isinstance(image, int) or isinstance(image, bool) or not 0 <= image < count:
            errors.append(f"{spot}.image: 0부터 {count - 1}까지의 이미지 번호가 필요합니다.")
            continue
        if (not isinstance(box, list) or len(box) != 4
                or not all(isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 1 for v in box)
                or box[2] <= 0 or box[3] <= 0 or box[0] + box[2] > 1 or box[1] + box[3] > 1):
            errors.append(f"{spot}.box: 이미지 안의 [x, y, 너비, 높이]를 0~1 비율로 적습니다.")
            continue
        style = item.get("style", "box")
        if style not in ("box", "underline"):
            errors.append(f"{spot}.style: box(테두리) 또는 underline(밑줄)이어야 합니다.")
            continue
        label = item.get("label")
        if label is not None and (not isinstance(label, (str, int)) or isinstance(label, bool)
                                  or not 0 < len(str(label).strip()) <= 3):
            errors.append(f"{spot}.label: 번호 같은 3자 이하의 짧은 표시가 필요합니다.")
            continue
        result.append({"image": image, "box": [float(v) for v in box], "style": style,
                       "label": str(label).strip() if label is not None else None})
    return result

def _validate_slide(slide, where, errors):
    kind = slide.get("kind")
    if kind not in SLIDE_KINDS:
        errors.append(f"{where}: kind는 {', '.join(SLIDE_KINDS)} 중 하나여야 합니다.")
        return
    # A subtitle outside the cover gets its own, more specific message below.
    _unknown(slide, SLIDE_FIELDS + KIND_FIELDS[kind], where, errors, skip=("subtitle",))
    slide["title"] = _text(slide.get("title"), f"{where}.title", errors)
    for key in ("subtitle", "section", "notes", "caption", "lang"):
        if key in slide:
            slide[key] = _text(slide[key], f"{where}.{key}", errors, required=False) or ""
    if slide.get("subtitle") and kind != "cover":
        errors.append(f"{where}.subtitle: 부제는 표지(kind: cover)에만 씁니다. 필요한 내용은 본문이나 노트로 옮기세요.")
    if "sources" in slide:
        slide["sources"] = _texts(slide["sources"], f"{where}.sources", errors, minimum=0)
    if kind == "points":
        items = slide.get("items")
        if not isinstance(items, list) or not items:
            errors.append(f"{where}.items: 항목 1개 이상의 목록이 필요합니다.")
        else:
            for index, item in enumerate(items):
                spot = f"{where}.items[{index}]"
                if isinstance(item, dict):
                    _unknown(item, ("term", "text"), spot, errors)
                    item["term"] = _text(item.get("term"), f"{spot}.term", errors)
                    item["text"] = _text(item.get("text"), f"{spot}.text", errors, required=False) or ""
                else:
                    items[index] = _text(item, spot, errors)
    elif kind == "cards":
        cards = slide.get("cards")
        if not isinstance(cards, list) or not 2 <= len(cards) <= 4:
            errors.append(f"{where}.cards: 카드 2~4개가 필요합니다.")
        else:
            for index, card in enumerate(cards):
                card = _mapping(card, f"{where}.cards[{index}]", errors)
                _unknown(card, ("title", "text", "items"), f"{where}.cards[{index}]", errors)
                card["title"] = _text(card.get("title"), f"{where}.cards[{index}].title", errors)
                card["text"] = _text(card.get("text"), f"{where}.cards[{index}].text", errors, required=False) or ""
                if "items" in card:
                    card["items"] = _texts(card["items"], f"{where}.cards[{index}].items", errors)
    elif kind == "compare":
        columns = slide.get("columns")
        if not isinstance(columns, list) or len(columns) != 2:
            errors.append(f"{where}.columns: 비교할 열 2개가 필요합니다.")
        else:
            for index, column in enumerate(columns):
                column = _mapping(column, f"{where}.columns[{index}]", errors)
                _unknown(column, ("title", "items"), f"{where}.columns[{index}]", errors)
                column["title"] = _text(column.get("title"), f"{where}.columns[{index}].title", errors)
                column["items"] = _texts(column.get("items"), f"{where}.columns[{index}].items", errors)
    elif kind == "steps":
        steps = slide.get("steps")
        if not isinstance(steps, list) or len(steps) < 2:
            errors.append(f"{where}.steps: 단계 2개 이상이 필요합니다.")
        else:
            for index, step in enumerate(steps):
                step = _mapping(step, f"{where}.steps[{index}]", errors)
                _unknown(step, ("title", "text"), f"{where}.steps[{index}]", errors)
                step["title"] = _text(step.get("title"), f"{where}.steps[{index}].title", errors)
                step["text"] = _text(step.get("text"), f"{where}.steps[{index}].text", errors, required=False) or ""
    elif kind == "image":
        if isinstance(slide.get("image"), list):
            # Two images side by side; the slide has no room for an item list then.
            slide["image"] = _texts(slide["image"], f"{where}.image", errors, minimum=2, maximum=2)
            if "items" in slide:
                errors.append(f"{where}.items: 이미지 두 장을 나란히 둘 때는 items를 쓸 수 없습니다.")
        else:
            slide["image"] = _text(slide.get("image"), f"{where}.image", errors)
        if "items" in slide and not isinstance(slide.get("image"), list):
            slide["items"] = _texts(slide["items"], f"{where}.items", errors, maximum=5)
        slide["highlights"] = _highlights(slide, where, errors)
    elif kind == "table":
        table = slide.get("table")
        if not isinstance(table, dict):
            errors.append(f"{where}.table: header와 rows가 필요합니다.")
        else:
            _unknown(table, ("header", "rows"), f"{where}.table", errors)
            table["header"] = _texts(table.get("header"), f"{where}.table.header", errors)
            rows = table.get("rows")
            if not isinstance(rows, list) or not rows:
                errors.append(f"{where}.table.rows: 행 1개 이상이 필요합니다.")
            else:
                for index, row in enumerate(rows):
                    rows[index] = _texts(row, f"{where}.table.rows[{index}]", errors)
                    if len(rows[index]) != len(table["header"]):
                        errors.append(f"{where}.table.rows[{index}]: 열 수가 header와 다릅니다. "
                                      "쉼표가 들어간 값(1,024 등)은 따옴표로 감싸세요.")
    elif kind == "diagram":
        slide["diagram"] = _text(slide.get("diagram"), f"{where}.diagram", errors)
        if "regions" in slide:
            slide["regions"] = _texts(slide["regions"], f"{where}.regions", errors)
        if "flows" in slide and slide["flows"] not in ("all", "cross"):
            errors.append(f"{where}.flows: all(리전 안 흐름까지) 또는 cross(리전 사이 흐름만)여야 합니다.")
    elif kind == "code" and "panels" in slide:
        panels = slide.get("panels")
        if not isinstance(panels, list) or len(panels) != 2:
            errors.append(f"{where}.panels: title과 code를 가진 패널 2개가 필요합니다.")
        else:
            for index, panel in enumerate(panels):
                panel = panels[index] = _mapping(panel, f"{where}.panels[{index}]", errors)
                _unknown(panel, ("title", "code"), f"{where}.panels[{index}]", errors)
                panel["title"] = _text(panel.get("title"), f"{where}.panels[{index}].title", errors)
                code = panel.get("code")
                if not isinstance(code, str) or not code.strip():
                    errors.append(f"{where}.panels[{index}].code: 코드 문자열이 필요합니다.")
                else:
                    panel["code"] = code.replace("\r\n", "\n").rstrip("\n")
        if "items" in slide:
            errors.append(f"{where}.items: 코드 패널 두 개를 나란히 둘 때는 items를 쓸 수 없습니다.")
    elif kind == "code":
        code = slide.get("code")
        if not isinstance(code, str) or not code.strip():
            errors.append(f"{where}.code: 코드 문자열이 필요합니다.")
        else:
            slide["code"] = code.replace("\r\n", "\n").rstrip("\n")
        if "items" in slide:
            slide["items"] = _texts(slide["items"], f"{where}.items", errors, maximum=3)


def _given(deck: dict, key: str, default):
    """Only a missing or null key falls back to the default; other wrong types still fail validation."""
    value = deck.get(key)
    return default if value is None else value


def load_deck(path: Path) -> dict:
    path = Path(path)
    deck = read_yaml(path)
    if not isinstance(deck, dict):
        raise DeckError(f"{path}: 최상위는 id, title, slides를 가진 매핑이어야 합니다.")
    errors = []
    _unknown(deck, DECK_FIELDS, "최상위", errors)
    for key in ("id", "title"):
        deck[key] = _text(deck.get(key), key, errors)
    if deck["id"] and not ID_RE.fullmatch(deck["id"]):
        errors.append("id: 출력 파일 이름에 쓰이므로 영문, 숫자, -, _ 만 쓸 수 있습니다.")
    deck["version"] = _text(deck.get("version", "0.1.0"), "version", errors)
    language = _given(deck, "language", {})
    if not isinstance(language, dict):
        errors.append("language: slides, notes 매핑이 필요합니다.")
        language = {}
    _unknown(language, ("slides", "notes"), "language", errors)
    deck["language"] = {
        "slides": language.get("slides", "ko"),
        "notes": language.get("notes", "ko"),
    }
    for key, value in deck["language"].items():
        if value not in LANGUAGES:
            errors.append(f"language.{key}: ko 또는 en이어야 합니다.")
    deck["preset"] = _text(deck.get("preset", "fluent"), "preset", errors)
    layouts = _given(deck, "layouts", {})
    if not isinstance(layouts, dict) or any(kind not in SLIDE_KINDS or not isinstance(name, str) or not name.strip()
                                            for kind, name in layouts.items()):
        errors.append(f"layouts: 슬라이드 종류({', '.join(SLIDE_KINDS)})별 템플릿 레이아웃 이름 매핑이 필요합니다.")
        layouts = {}
    else:
        layouts = {kind: name.strip() for kind, name in layouts.items()}
    if layouts and not deck.get("template"):
        errors.append("layouts: template과 함께 씁니다.")
    deck["layouts"] = layouts
    deck["sharing"] = deck.get("sharing", "external")
    if deck["sharing"] not in ("internal", "external"):
        errors.append("sharing: internal(사내 전용) 또는 external(외부 공유)이어야 합니다.")
    sources = _given(deck, "sources", {})
    if not isinstance(sources, dict):
        errors.append("sources: 출처 id별 title, url 매핑이 필요합니다.")
        sources = {}
    normalized = {}
    for key, source in sources.items():
        if not isinstance(source, dict):
            errors.append(f"sources.{key}: title, url 매핑이 필요합니다.")
            continue
        # Copy before normalizing: a YAML alias can make a source the very mapping being iterated.
        source = normalized[key] = dict(source)
        _unknown(source, SOURCE_FIELDS, f"sources.{key}", errors)
        source["title"] = _text(source.get("title"), f"sources.{key}.title", errors)
        source["url"] = _text(source.get("url"), f"sources.{key}.url", errors)
        if source["url"] and not _absolute_url(source["url"]):
            errors.append(f"sources.{key}.url: http:// 또는 https://로 시작하는 전체 주소가 필요합니다.")
        if "group" in source:
            source["group"] = _text(source.get("group"), f"sources.{key}.group", errors)
    deck["sources"] = normalized
    deck["sections"] = _texts(_given(deck, "sections", []), "sections", errors, minimum=0)
    if len(set(deck["sections"])) != len(deck["sections"]):
        errors.append("sections: 같은 섹션 이름이 중복됩니다.")
    style = _given(deck, "style", [])
    deck["style"] = _texts(style, "style", errors, minimum=0)
    glossary = _given(deck, "glossary", [])
    if not isinstance(glossary, list):
        errors.append("glossary: 목록이 필요합니다.")
        glossary = []
    deck["glossary"] = glossary
    slides = deck.get("slides")
    if not isinstance(slides, list) or not slides:
        errors.append("slides: 슬라이드 1장 이상이 필요합니다.")
        slides = []
    seen = set()
    for index, slide in enumerate(slides):
        where = f"slides[{index}]"
        if not isinstance(slide, dict):
            errors.append(f"{where}: 매핑이 필요합니다.")
            continue
        slide_id = slide.get("id")
        if not isinstance(slide_id, str) or not ID_RE.fullmatch(slide_id):
            errors.append(f"{where}.id: 영문, 숫자, -, _ 로 된 id가 필요합니다.")
        elif slide_id in seen:
            errors.append(f"{where}.id: 중복된 id {slide_id}")
        else:
            seen.add(slide_id)
            where = f"slides[{slide_id}]"
        _validate_slide(slide, where, errors)
        if slide.get("kind") == "diagram" and slide.get("diagram"):
            from . import diagram  # imported late: diagram builds on this module
            try:
                diagram.load(path.resolve().parent / slide["diagram"])
            except DeckError as error:
                errors.extend(f"{where}.diagram: {message}" for message in error.messages)
    if errors:
        if any(UNKNOWN in message for message in errors):
            errors.append(f"{UNKNOWN}는 PPT에 나오지 않습니다. 내용은 쓸 수 있는 필드나 노트로 옮기고, 지원하지 않는 기능은 "
                          "생성된 PPT를 후처리해 만들지 말고 사용자에게 알리세요.")
        raise DeckError([f"{path}: {message}" for message in errors])
    return deck


def text_fields(slide: dict) -> list:
    """Visible text of a slide as (field, text); field names double as pptx shape names."""
    fields = [("title", slide["title"])]
    if slide.get("subtitle"):
        fields.append(("subtitle", slide["subtitle"]))
    for index, item in enumerate(slide.get("items") or []):
        if isinstance(item, dict):
            fields.append((f"items.{index}.term", item["term"]))
            if item.get("text"):
                fields.append((f"items.{index}.text", item["text"]))
        else:
            fields.append((f"items.{index}", item))
    for index, card in enumerate(slide.get("cards") or []):
        fields.append((f"cards.{index}.title", card["title"]))
        if card.get("text"):
            fields.append((f"cards.{index}.text", card["text"]))
        fields.extend((f"cards.{index}.items.{n}", text) for n, text in enumerate(card.get("items") or []))
    for index, column in enumerate(slide.get("columns") or []):
        fields.append((f"columns.{index}.title", column["title"]))
        fields.extend((f"columns.{index}.items.{n}", text) for n, text in enumerate(column["items"]))
    for index, step in enumerate(slide.get("steps") or []):
        fields.append((f"steps.{index}.title", step["title"]))
        if step.get("text"):
            fields.append((f"steps.{index}.text", step["text"]))
    if slide.get("caption"):
        fields.append(("caption", slide["caption"]))
    table = slide.get("table")
    if table:
        fields.extend((f"table.header.{n}", text) for n, text in enumerate(table["header"]))
        for row_index, row in enumerate(table["rows"]):
            fields.extend((f"table.rows.{row_index}.{n}", text) for n, text in enumerate(row))
    if slide.get("code"):
        fields.append(("code", slide["code"]))
    for index, panel in enumerate(slide.get("panels") or []):
        fields.extend(((f"panels.{index}.title", panel["title"]), (f"panels.{index}.code", panel["code"])))
    return fields
