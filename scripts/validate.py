import json
import re
import sys
import unicodedata
from pathlib import Path

import yaml


def _xml_name(text):
    """XML 1.0 Name: a letter, '_' or ':' first, then letters, digits, combining marks, '-', '.', ':' or '·'."""
    def start(char):
        return char in "_:" or unicodedata.category(char).startswith("L") or unicodedata.category(char) == "Nl"

    def rest(char):
        return start(char) or char in "-.\u00b7" or unicodedata.category(char)[0] in "MN" or char in "\u203f\u2040"

    return bool(text) and start(text[0]) and all(rest(char) for char in text[1:])


def _has_xml_tag(text):
    # "1 < 2 > 0" is not a tag: the text after "<" must be an XML name ending at whitespace, "/" or ">".
    for match in re.finditer(r"<(/?)([^\s<>/]+)(\s[^<>]*)?/?>", text):
        if _xml_name(match[2]):
            return True
    return False


def read(path: Path) -> str:
    if not path.is_file():
        raise ValueError(f"{path}: 필수 파일이 없습니다.")
    text = path.read_text(encoding="utf-8")
    if not text.strip():
        raise ValueError(f"{path}: 빈 파일입니다.")
    return text


def metadata(data, fields, location):
    if not isinstance(data, dict):
        raise ValueError(f"{location}: 객체가 필요합니다.")
    for key in fields:
        if not isinstance(data.get(key), str) or not data[key].strip():
            raise ValueError(f"{location}: {key} 문자열이 필요합니다.")


def validate_evals(folder: Path, name: str, required: bool):
    path = folder / "evals" / "evals.json"
    if not path.exists():
        if required:
            raise ValueError(f"{path}: 정식 플러그인 스킬은 evals/evals.json이 필요합니다.")
        return
    try:
        data = json.loads(read(path))
    except json.JSONDecodeError as error:
        raise ValueError(f"{path}: evals JSON 형식 오류 - {error}") from error
    if not isinstance(data, dict) or data.get("skill_name") != name:
        raise ValueError(f"{path}: evals의 skill_name은 {name}이어야 합니다.")
    cases = data.get("evals")
    if not isinstance(cases, list) or not cases:
        raise ValueError(f"{path}: evals 목록에 평가 예시가 1개 이상 필요합니다.")
    for case in cases:
        if not isinstance(case, dict) or not isinstance(case.get("prompt"), str) or not case["prompt"].strip():
            raise ValueError(f"{path}: evals 항목마다 prompt가 필요합니다.")


def validate_skill(folder: Path, require_evals=False):
    path = folder / "SKILL.md"
    match = re.fullmatch(r"---[ \t]*\n(.*?)\n---[ \t]*\n(.+)", read(path), re.S)
    if not match or not match[2].strip():
        raise ValueError(f"{path}: YAML 헤더와 본문이 필요합니다.")
    try:
        fields = yaml.safe_load(match[1])
    except yaml.YAMLError as error:
        raise ValueError(f"{path}: {error}") from error
    metadata(fields, ("name", "description"), path)
    name, description = fields["name"], fields["description"]
    if (name != folder.name or len(folder.name) > 64
            or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", folder.name)):
        raise ValueError(f"{path}: name과 폴더명을 같은 소문자 kebab-case로 지정하세요.")
    if re.search(r"anthropic|claude", name):
        raise ValueError(f"{path}: name에 예약어(anthropic, claude)를 쓸 수 없습니다.")
    if len(description) > 1024:
        raise ValueError(f"{path}: description은 1024자 이하여야 합니다.")
    if _has_xml_tag(name + description):
        raise ValueError(f"{path}: name과 description에 XML 태그를 쓸 수 없습니다.")
    if "compatibility" in fields and (not isinstance(fields["compatibility"], str)
                                      or not 0 < len(fields["compatibility"]) <= 500):
        raise ValueError(f"{path}: compatibility는 1~500자 문자열이어야 합니다.")
    meta = fields.get("metadata", {})
    if not isinstance(meta, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in meta.items()):
        raise ValueError(f"{path}: metadata는 문자열 키와 문자열 값의 매핑이어야 합니다.")
    if len(match[2].splitlines()) > 500:
        raise ValueError(f"{path}: SKILL.md 본문은 500줄 이하로 유지하고 상세 내용은 references로 나누세요.")
    validate_evals(folder, name, require_evals)


def validate(root: Path):
    root = root.resolve()
    path = root / ".github/plugin/marketplace.json"
    catalog = json.loads(read(path))
    metadata(catalog, ("name",), path)
    metadata(catalog.get("owner"), ("name",), f"{path}: owner")
    if not isinstance(catalog.get("plugins"), list):
        raise ValueError(f"{path}: plugins 배열이 필요합니다.")

    names = set()
    listed = set()
    for index, entry in enumerate(catalog["plugins"]):
        location = f"{path}: plugins[{index}]"
        metadata(entry, ("name", "source", "version", "description"), location)
        name, source = entry["name"], entry["source"]
        if name in names:
            raise ValueError(f"{location}: 중복 이름 {name}")
        names.add(name)
        if len(name) > 64 or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name):
            raise ValueError(f"{location}: 잘못된 플러그인 이름 {name}")
        if not re.fullmatch(r"\./(labs|plugins)/[a-z0-9]+(?:-[a-z0-9]+)*", source):
            raise ValueError(f"{location}: 잘못된 source {source}")
        folder = root / source
        if not folder.is_dir() or folder.resolve() != folder:
            raise ValueError(f"{location}: source 폴더를 확인하세요: {source}")
        if source.startswith("./labs/") != name.startswith("lab-"):
            raise ValueError(f"{location}: labs 플러그인만 lab- 접두사를 사용하세요.")
        listed.add(folder)
        manifest_path = folder / "plugin.json"
        manifest = json.loads(read(manifest_path))
        metadata(manifest, ("$schema", "name", "version", "description"), manifest_path)
        if manifest["$schema"] != "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json":
            raise ValueError(f"{manifest_path}: Agent Plugins 1.0 스키마를 지정하세요.")
        for key in ("name", "version"):
            if entry[key] != manifest[key]:
                raise ValueError(f"{manifest_path}: 카탈로그와 {key} 값이 다릅니다.")
        read(folder / "README.md")
        skills = folder / "skills"
        if skills.exists():
            for skill in sorted(skills.iterdir()):
                if skill.is_dir():
                    validate_skill(skill, require_evals=source.startswith("./plugins/"))
                elif skill.name == "SKILL.md":
                    raise ValueError(f"{skill}: 스킬별 하위 폴더가 필요합니다.")

    for area in ("labs", "plugins"):
        for folder in sorted((root / area).glob("*")):
            if folder.is_dir() and folder not in listed:
                raise ValueError(f"{folder}: 카탈로그 미등록 플러그인입니다.")


if __name__ == "__main__":
    # Windows runners can default to cp1252 when output is redirected.
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    try:
        validate(Path(__file__).resolve().parents[1])
    except (OSError, ValueError) as error:
        raise SystemExit(f"검증 실패: {error}") from error
    print("마켓플레이스 검증 통과")
