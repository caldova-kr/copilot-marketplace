import re
from pathlib import Path

from .model import DeckError, read_yaml

BUILTIN = Path(__file__).resolve().parents[2] / "rules" / "ko-style.yaml"
LEVELS = ("error", "warn", "off")
SCOPES = ("title", "body", "notes", "all")
# Errors are limited to decks that break or leak internal material; style rules are guidance.
CHECKS = {
    "title-sentence": "warn",
    "title-tail": "warn",
    "title-length": "warn",
    "section-thin": "warn",
    "section-divider": "warn",
    "section-unknown": "warn",
    "section-order": "warn",
    "section-missing": "warn",
    "section-mismatch": "warn",
    "body-sentence": "warn",
    "markdown": "warn",
    "notes-missing": "warn",
    "notes-korean": "warn",
    "notes-label": "warn",
    "notes-repeat": "warn",
    "notes-paragraphs": "warn",
    "term-mix": "warn",
    "glossary": "warn",
    "source-unknown": "error",
    "internal-source": "error",
    "image-missing": "error",
    "image-format": "error",
    "image-source": "warn",
    "diagram-icons": "warn",
}


def _rule_file(path: Path):
    data = read_yaml(path)
    data = {} if data is None else data  # an empty file is fine; an empty list is not a mapping
    if not isinstance(data, dict):
        raise DeckError(f"{path}: rules, glossary, term_sets 매핑이 필요합니다.")
    for key in ("rules", "glossary", "term_sets"):
        if not isinstance(data.get(key, []), list):
            raise DeckError(f"{path}: {key}는 목록이어야 합니다.")
    return data


def load_rules(deck_path: Path, deck: dict) -> dict:
    base = Path(deck_path).resolve().parent
    files = [BUILTIN] + [(base / name).resolve() for name in deck.get("style", [])]
    local = (base / "style.yaml").resolve()
    if local.is_file() and local not in files:
        files.append(local)

    merged, glossary, term_sets = {}, [], []
    for path in files:
        if not path.is_file():
            raise DeckError(f"{path}: style 규칙 파일을 찾을 수 없습니다.")
        data = _rule_file(path)
        for rule in data.get("rules", []):
            if not isinstance(rule, dict) or not isinstance(rule.get("id"), str):
                raise DeckError(f"{path}: 규칙마다 id가 필요합니다.")
            merged[rule["id"]] = {**merged.get(rule["id"], {}), **rule}
        glossary += data.get("glossary", [])
        term_sets += data.get("term_sets", [])
    glossary += deck.get("glossary", [])
    for entry in glossary:
        if (not isinstance(entry, dict) or not isinstance(entry.get("preferred"), str)
                or not isinstance(entry.get("variants", []), list)
                or not all(isinstance(variant, str) for variant in entry.get("variants", []))):
            raise DeckError(f"glossary: preferred(문자열)와 variants(문자열 목록) 매핑이 필요합니다: {entry}")
    for term_set in term_sets:
        if not isinstance(term_set, list) or not all(isinstance(term, str) for term in term_set):
            raise DeckError(f"term_sets: 같은 뜻의 표기를 묶은 문자열 목록이 필요합니다: {term_set}")

    levels, patterns = dict(CHECKS), []
    for rule_id, rule in merged.items():
        level = rule.get("level", "warn")
        if level is False:  # YAML 1.1 reads an unquoted `off` as false
            level = "off"
        if level not in LEVELS:
            raise DeckError(f"규칙 {rule_id}: level은 error, warn, off 중 하나여야 합니다.")
        if "pattern" not in rule:
            if rule_id not in CHECKS:
                raise DeckError(f"규칙 {rule_id}: pattern이 필요합니다.")
            levels[rule_id] = level
            continue
        if rule_id in CHECKS:
            raise DeckError(f"규칙 {rule_id}: 기본 검사와 같은 id입니다. 수준만 바꿀 때는 pattern 없이 level만 적습니다.")
        scope = rule.get("scope", "all")
        scope = [scope] if isinstance(scope, str) else scope
        if not isinstance(scope, list) or not scope or any(item not in SCOPES for item in scope):
            raise DeckError(f"규칙 {rule_id}: scope는 {', '.join(SCOPES)} 중에서 고릅니다.")
        if not isinstance(rule["pattern"], str):
            raise DeckError(f"규칙 {rule_id}: pattern은 정규식 문자열이어야 합니다.")
        try:
            compiled = re.compile(rule["pattern"], re.IGNORECASE if rule.get("ignore_case") else 0)
        except (re.error, OverflowError, RecursionError) as error:  # huge repeats or deep nesting skip re.error
            raise DeckError(f"규칙 {rule_id}: 정규식 오류 - {error}") from error
        patterns.append({**rule, "id": rule_id, "level": level, "scope": scope, "regex": compiled})
    return {"patterns": patterns, "levels": levels, "glossary": glossary, "term_sets": term_sets}
