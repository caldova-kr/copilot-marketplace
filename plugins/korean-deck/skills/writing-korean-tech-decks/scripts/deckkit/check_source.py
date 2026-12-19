import re
from pathlib import Path
from urllib.parse import urlsplit, unquote

from pptx.parts.image import Image

from .model import Finding, text_fields

HANGUL = re.compile("[가-힣]")
KOREAN_SHARE = 0.4  # share of words with Hangul; real Korean notes with English terms stay above 0.8


def _korean(text):
    words = text.split()
    return bool(words) and sum(bool(HANGUL.search(word)) for word in words) / len(words) >= KOREAN_SHARE
IMAGE_TYPES = (".png", ".jpg", ".jpeg", ".gif")
TAIL = re.compile(r"[:：]\s|\s[—–-]\s|→|->")
LABEL = re.compile(r"^\s*\[[^\]\n]{1,20}\]", re.MULTILINE)
MARKDOWN = re.compile(r"\*\*[^*\n]+\*\*|(?<!\w)__[^_\s][^_\n]*__(?!\w)")  # paired markers only, so __consumer_offsets is fine
SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")
WORD_SPLIT = re.compile(r"[·/\-]")
NOUNS_ENDING_LIKE_VERBS = ("어젠다", "아젠다", "레이다", "판다", "람다")
ADJECTIVES = ("좋다", "크다", "작다", "많다", "적다", "같다", "다르다", "빠르다", "느리다", "높다", "낮다", "쉽다", "길다")
PAREN = re.compile(r"\([^)]*\)|（[^）]*）")
TITLE_LIMIT = 20  # in Hangul-character widths
LONG_DECK = 15  # body slides; shorter decks get by with the section name in the header


def _title_width(text: str) -> float:
    """Visual width in Hangul characters: Latin letters, digits and punctuation are about half as wide."""
    return sum(1 if ord(char) >= 0x2E80 else 0.55 for char in text if not char.isspace())

def _internal(url: str) -> bool:
    # Decode %xx first so an encoded host such as %65ng.ms is still recognized.
    host = unquote(urlsplit(url).hostname or "").lower().rstrip(".")
    return host == "eng.ms" or host.endswith(".eng.ms")


def _final_consonant(char: str) -> int:
    code = ord(char) - 0xAC00
    return code % 28 if 0 <= code < 11172 else -1


def is_sentence(text: str) -> bool:
    """True when Korean text ends like a sentence or question rather than a term."""
    raw = text.strip()
    if not HANGUL.search(raw):
        return False
    if raw.rstrip("\"'”’)]").endswith(("?", "？")):
        return True
    core = raw.rstrip(" .!?。…\"'”’)]")
    if not core:
        return False
    word = WORD_SPLIT.split(core.split()[-1])[-1]
    if len(word) < 2 or word.endswith(NOUNS_ENDING_LIKE_VERBS):
        return False
    end, prev = word[-1], word[-2]
    if end == "다":
        # Final ㄴ (한다 · 간다) or ㅆ (갔다 · 끝났다) before 다 makes a predicate.
        if prev in "니이있없었았였했겠는하" or _final_consonant(prev) in (4, 20):
            return True
        # Adjective endings on their own (좋다 · 어렵다 · 크다) read as predicates, unlike nouns such as 바다.
        if word in ADJECTIVES:
            return True
        if word.endswith(("렵다", "롭다", "답다", "스럽다")):
            return True
        # "성능이 좋다": a subject or object particle before a -다 word makes it a predicate, not a noun like 람다.
        words = core.split()
        return len(words) >= 2 and words[-2][-1] in "이가은는을를도"
    if end == "요":
        return prev in "해돼에예어아워세지네군나가까죠"
    if end == "까":
        return prev in "니나" or _final_consonant(prev) == 8
    if end == "가":
        return len(word) > 2 and prev in "인는은던"
    if end == "자":
        # Proposals such as 살펴보자 · 시작하자, while nouns such as 사용자 · 관리자 stay terms.
        return prev in "보하가오되두쓰찾읽알넘만"
    return end == "죠"


def _readable_image(path: Path) -> bool:
    """A file that ends in .png but holds an error page or nothing would crash the build later."""
    try:
        Image.from_file(str(path)).size
        return True
    except Exception:  # Pillow raises many types for broken files
        return False


def _scope(field: str) -> str:
    if field in ("title", "subtitle"):
        return "title"
    return "code" if field == "code" or field.endswith(".code") else "body"


def check(deck: dict, ruleset: dict, base: Path) -> list:
    findings = []
    levels = ruleset["levels"]

    def add(rule, slide_id, field, message, suggest="", level=None):
        level = level or levels.get(rule, "warn")
        if level != "off":
            findings.append(Finding(level, slide_id, field, rule, message, suggest))

    korean_slides = deck["language"]["slides"] == "ko"
    korean_notes = deck["language"]["notes"] == "ko"
    every_field = []
    first_seen = {}

    for slide in deck["slides"]:
        sid = slide["id"]
        fields = text_fields(slide)
        notes = slide.get("notes", "")
        for field, text in fields:
            scope = _scope(field)
            if scope == "code":
                continue
            every_field.append((sid, field, text))
            if MARKDOWN.search(text):
                add("markdown", sid, field, "마크다운 강조 기호가 슬라이드에 그대로 노출됩니다.", "강조는 테마 색으로 처리")
            if korean_slides and scope == "title":
                if is_sentence(text):
                    add("title-sentence", sid, field, f"제목이 문장·질문 형태입니다: {text}", "용어·명사구로 줄이기")
                if TAIL.search(text):
                    add("title-tail", sid, field, f"제목에 설명 꼬리가 붙었습니다: {text}", "핵심 용어만 제목에 남기기")
            if field == "title" and _title_width(text) > TITLE_LIMIT:
                add("title-length", sid, field, f"제목이 {TITLE_LIMIT}자를 넘습니다: {text}", "핵심 용어 한두 개로 줄이기")
            if korean_slides and scope == "body" and is_sentence(text):
                add("body-sentence", sid, field, f"본문이 문장으로 끝납니다: {text}", "`용어 · 핵심 구` 형태로 줄이기")
            for rule in ruleset["patterns"]:
                if ("all" in rule["scope"] or scope in rule["scope"]) and rule["regex"].search(text):
                    add(rule["id"], sid, field, rule.get("reason") or f"규칙 {rule['id']}에 걸리는 표현입니다: {text}",
                        rule.get("suggest", ""), rule["level"])

        if not notes:
            add("notes-missing", sid, "notes", "발표자 노트가 없습니다.")
        else:
            every_field.append((sid, "notes", notes))
            if korean_notes and not _korean(notes):
                add("notes-korean", sid, "notes", "발표자 노트가 한국어가 아닙니다.")
            if LABEL.search(notes):
                add("notes-label", sid, "notes", "노트에 [핵심 메시지] 같은 라벨이 있습니다.", "말하듯 이어지는 문단으로")
            if MARKDOWN.search(notes):
                add("markdown", sid, "notes", "노트에 마크다운 강조 기호가 있습니다.")
            if len(notes) > 300 and "\n\n" not in notes.strip():
                add("notes-paragraphs", sid, "notes", "노트가 한 문단으로 길게 이어집니다.", "2~4문단으로 나누기")
            for rule in ruleset["patterns"]:
                if ("all" in rule["scope"] or "notes" in rule["scope"]) and rule["regex"].search(notes):
                    add(rule["id"], sid, "notes", rule.get("reason") or f"규칙 {rule['id']}에 걸리는 표현이 노트에 있습니다.",
                        rule.get("suggest", ""), rule["level"])
            for sentence in {" ".join(part.split()) for part in SENTENCE_SPLIT.split(notes)}:
                if len(sentence) < 15:
                    continue
                if sentence in first_seen and first_seen[sentence] != sid:
                    add("notes-repeat", sid, "notes", f"{first_seen[sentence]} 노트와 같은 문장이 반복됩니다: {sentence[:40]}")
                first_seen.setdefault(sentence, sid)

        for source in slide.get("sources", []):
            if source not in deck["sources"]:
                add("source-unknown", sid, "sources", f"정의되지 않은 출처 id입니다: {source}", "deck.yaml sources에 추가")
            elif deck["sharing"] != "internal" and _internal(str(deck["sources"][source].get("url", ""))):
                add("internal-source", sid, "sources", f"사내 전용 출처가 외부 공유 덱에 있습니다: {source}",
                    "사내 전용 덱이면 sharing: internal, 아니면 공개 자료로 교체")
        if slide["kind"] == "diagram":
            from . import diagram  # imported late: diagram builds on model, which this module also uses
            architecture = diagram.load(base / slide["diagram"])
            for text in dict.fromkeys(diagram.source_texts(architecture)):
                if MARKDOWN.search(text):
                    add("markdown", sid, "diagram", f"구성도 글자에 마크다운 강조 기호가 있습니다: {text}")
                for rule in ruleset["patterns"]:
                    if ("all" in rule["scope"] or "body" in rule["scope"]) and rule["regex"].search(text):
                        add(rule["id"], sid, "diagram", rule.get("reason") or f"규칙 {rule['id']}에 걸리는 표현입니다: {text}",
                            rule.get("suggest", ""), rule["level"])
            missing = diagram.missing_icons(architecture)
            if missing:
                add("diagram-icons", sid, "diagram", f"공식 아이콘을 찾지 못해 글자 아이콘으로 그립니다: {', '.join(missing[:8])}",
                    "Azure 아키텍처 아이콘을 받아 원고 icons에 폴더 지정(references/architecture-diagrams.md)")
        if slide["kind"] == "image":
            for image in map(Path, slide["image"] if isinstance(slide["image"], list) else [slide["image"]]):
                if image.suffix.lower() not in IMAGE_TYPES:
                    add("image-format", sid, "image", f"PNG, JPG, GIF만 넣을 수 있습니다: {image}", "SVG는 PNG로 변환해 넣기")
                elif not (base / image).is_file():
                    add("image-missing", sid, "image", f"이미지 파일이 없습니다: {image}")
                elif not _readable_image(base / image):
                    add("image-format", sid, "image", f"이미지로 열 수 없는 파일입니다: {image}", "원본 이미지를 다시 받기")
            if not slide.get("sources") and not slide.get("own"):
                add("image-source", sid, "sources", "이미지 출처가 없습니다.", "sources에 출처 id를 넣거나 직접 만든 그림이면 own: true")

    slides = deck["slides"]
    declared, closed, current = deck.get("sections", []), [], None
    labelled = any(slide.get("section") for slide in slides)
    for index, slide in enumerate(slides):
        sid, label = slide["id"], slide.get("section", "")
        if slide["kind"] == "section":
            following = next((later.get("section") for later in slides[index + 1:] if later["kind"] != "section"), None)
            if following and slide["title"] != following:
                add("section-mismatch", sid, "title", f"섹션 구분 제목과 이어지는 상단 제목이 다릅니다: {slide['title']} / {following}",
                    "차례(sections)의 이름 하나로 통일")
            continue
        if slide["kind"] == "cover":
            continue
        if not label:
            if labelled:
                add("section-missing", sid, "section", "상단 섹션 제목이 빠졌습니다.", "차례에 있는 섹션 이름 지정")
            continue
        if declared and label not in declared:
            add("section-unknown", sid, "section", f"차례(sections)에 없는 섹션입니다: {label}", f"{', '.join(declared)} 중 하나 사용")
            continue
        if label != current:
            went_back = current and declared and declared.index(label) < declared.index(current)
            if label in closed or went_back:
                add("section-order", sid, "section", f"섹션 순서가 차례와 맞지 않습니다: {label}", "같은 섹션 슬라이드를 연속으로 배치")
            if current:
                closed.append(current)
            current = label

    for index, slide in enumerate(slides):
        if slide["kind"] != "section":
            continue
        following = 0
        for later in slides[index + 1:]:
            # A divider covers the slides up to the next divider or the next slide labelled with another section.
            if later["kind"] in ("section", "cover") or (later.get("section") and later["section"] != slide["title"]):
                break
            following += 1
        if following < 2:
            add("section-thin", slide["id"], "title", "구분할 슬라이드가 2장 미만인 섹션 구분 슬라이드입니다.",
                "섹션 슬라이드를 지우고 section 필드만 사용")

    if sum(slide["kind"] not in ("cover", "section") for slide in slides) >= LONG_DECK:
        for index, slide in enumerate(slides):
            label = slide.get("section")
            if not label or slide["kind"] in ("cover", "section"):
                continue
            previous = slides[index - 1] if index else None
            if previous and previous["kind"] not in ("section", "cover") and previous.get("section") == label:
                continue
            run = 0
            for later in slides[index:]:
                if later["kind"] in ("section", "cover") or later.get("section") != label:
                    break
                run += 1
            if run >= 2 and not (previous and previous["kind"] == "section"):
                add("section-divider", slide["id"], "section", f"긴 덱인데 {label} 섹션 앞에 구분 슬라이드가 없습니다.",
                    f"이 슬라이드 앞에 kind: section, title: {label} 추가")

    for entry in ruleset["glossary"]:
        preferred = entry.get("preferred", "")
        for variant in entry.get("variants", []):
            for sid, field, text in every_field:
                if _contains(text, variant):
                    add("glossary", sid, field, f"용어집과 다른 표기입니다: {variant}", preferred)

    for term_set in ruleset["term_sets"]:
        first = None
        for sid, field, text in every_field:
            plain = PAREN.sub("", text)
            found = [term for term in term_set if _contains(plain, term)]
            if not found:
                continue
            first = first or found[0]
            for term in found:
                if term != first:
                    add("term-mix", sid, field, f"'{first}'와 '{term}'를 섞어 씁니다.", f"{first}로 통일")
    return findings


def _contains(text: str, term: str) -> bool:
    if term.isascii():
        # Inside identifiers (AI2, AI_client) is not the term; Korean particles right after it (AI를) are fine.
        return re.search(rf"(?<![A-Za-z0-9_]){re.escape(term)}(?![A-Za-z0-9_])", text) is not None
    return term in text
