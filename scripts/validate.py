import json
import re
import sys
from pathlib import Path

import yaml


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


def validate_skill(folder: Path):
    path = folder / "SKILL.md"
    match = re.fullmatch(r"---[ \t]*\n(.*?)\n---[ \t]*\n(.+)", read(path), re.S)
    if not match or not match[2].strip():
        raise ValueError(f"{path}: YAML 헤더와 본문이 필요합니다.")
    try:
        fields = yaml.safe_load(match[1])
    except yaml.YAMLError as error:
        raise ValueError(f"{path}: {error}") from error
    metadata(fields, ("name", "description"), path)
    if (fields["name"] != folder.name or len(folder.name) > 64
            or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", folder.name)):
        raise ValueError(f"{path}: name과 폴더명을 같은 소문자 kebab-case로 지정하세요.")
    if len(fields["description"]) > 1024:
        raise ValueError(f"{path}: description은 1024자 이하여야 합니다.")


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
                    validate_skill(skill)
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
