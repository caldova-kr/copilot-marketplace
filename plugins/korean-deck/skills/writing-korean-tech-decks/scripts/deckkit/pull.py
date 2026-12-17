from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.oxml.ns import qn

from .model import DeckError, Finding, text_fields

VISUALS = (MSO_SHAPE_TYPE.PICTURE, MSO_SHAPE_TYPE.CHART, MSO_SHAPE_TYPE.MEDIA, MSO_SHAPE_TYPE.LINKED_PICTURE)
from .shapes import all_shapes, read_fields, split_name


@dataclass(frozen=True)
class Change:
    slide_id: str
    field: str
    before: str
    after: str
    kind: str  # changed | added | removed | moved


def _norm(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\v", "\n").strip()


def _norm_field(field: str, text: str) -> str:
    """Code keeps its indentation; only line endings and trailing blank lines are normalized."""
    if field == "code" or field.endswith(".code"):
        return text.replace("\r\n", "\n").replace("\v", "\n").rstrip("\n")
    return _norm(text)


def _shape_text(shape, field=None) -> str:
    if field is None:
        parts = split_name(shape.name)
        field = parts[1] if parts else ""  # code shapes keep their indentation
    if shape.has_text_frame:
        return _norm_field(field, shape.text_frame.text)
    if getattr(shape, "has_table", False) and shape.has_table:
        rows = ["\t".join(cell.text_frame.text for cell in row.cells) for row in shape.table.rows]
        return _norm("\n".join(rows))
    return ""


def stamp(slide):
    """(deck slide id, whether this is the slide the builder made). The builder writes `id@slide-ID` into the
    slide name; PowerPoint's Duplicate Slide copies the name but gives the copy a new slide ID."""
    name = slide._element.cSld.get("name") or ""
    sid, _, made = name.partition("@")
    return sid, (not made or made == str(slide.slide_id))


def _slide_id(slide, known):
    # The builder stamps each slide with its id; copied shapes from other slides can't change it.
    stamped, _ = stamp(slide)
    if stamped in known:
        return stamped
    names = [split_name(shape.name) for shape in all_shapes(slide.shapes)]
    counts = Counter(parts[0] for parts in names if parts and parts[0] in known)
    return counts.most_common(1)[0][0] if counts else None


def _diagram_changes(slide, sid, spec, deck, base):
    """Diagram text comes from architecture.yaml: redraw it and compare each numbered text (`_diagram.t<n>`)."""
    import re

    from . import diagram  # imported late: diagram builds on modules this one shares
    from .theme import resolve

    expected = [_norm(text) for text in diagram.expected_texts(base, spec, resolve(deck))]
    actual = {}
    for shape in all_shapes(slide.shapes):
        parts = split_name(shape.name)
        match = parts and parts[0] == sid and re.fullmatch(r"_diagram\.t(\d+)", parts[1])
        if match and shape.has_text_frame:
            actual.setdefault(int(match.group(1)), []).append(_norm(shape.text_frame.text))
    field = f"diagram ({spec['diagram']})"
    changes = []
    for number, before in enumerate(expected, start=1):
        shown = actual.pop(number, [])
        if not shown:
            changes.append(Change(sid, field, before, "", "removed"))
            continue
        # PowerPoint copies keep the name; the one still showing the source text is the original, whatever the order.
        original = shown.pop(shown.index(before)) if before in shown else shown.pop(0)
        if original != before:
            changes.append(Change(sid, field, before, original, "changed"))
        changes += [Change(sid, field, "", extra, "added") for extra in shown if extra]  # emptied copies add nothing
    changes += [Change(sid, field, "", text, "added") for number in sorted(actual) for text in actual[number]]
    return changes


def diff(pptx_path: Path, deck: dict, base=None) -> list:
    """Compare an edited pptx with deck.yaml; report what to copy back into the source.
    base: the deck folder; with it, diagram slides are compared with their architecture.yaml too."""
    try:
        prs = Presentation(str(pptx_path))
    except Exception as error:  # python-pptx raises several types for broken packages
        raise DeckError(f"{pptx_path}: PPT 파일을 열 수 없습니다 ({error})") from error
    specs = {spec["id"]: spec for spec in deck["slides"]}
    changes, positions = [], {}
    # The slide the builder made owns its id; copies (unstamped or PowerPoint duplicates) can't take it, wherever
    # they sit in the deck.
    owners = {sid for sid, made in map(stamp, prs.slides) if made} & set(specs)

    for number, slide in enumerate(prs.slides, start=1):
        name, made = stamp(slide)
        # Reference slides are generated; older files without a stamp count only when all their text is generated.
        texts = [shape for shape in all_shapes(slide.shapes) if _shape_text(shape)]
        if name == "_references" or (name not in specs and texts and all(
                shape.name.startswith("_references:") for shape in texts)):
            continue
        sid = _slide_id(slide, specs)
        copied = sid in owners and not (name == sid and made)
        if sid in positions or sid is None or copied:
            text = "\n".join(filter(None, (_shape_text(shape) for shape in all_shapes(slide.shapes))))
            visuals = [shape for shape in all_shapes(slide.shapes)
                       if shape.shape_type in VISUALS or shape._element.tag == qn("p:pic")]
            if visuals:
                # Pictures, charts and media can't be written back to the source, but the user should know.
                text = "\n".join(filter(None, [text, f"[그림·차트 등 {len(visuals)}개]"]))
            notes = _norm(slide.notes_slide.notes_text_frame.text) if slide.has_notes_slide else ""
            if not text and not notes and sid is None:
                continue  # an empty new slide has nothing to copy back
            changes.append(Change(f"slide{number}", "", "", f"[{sid} 복제] {text}" if sid else text, "added"))
            if notes:
                changes.append(Change(f"slide{number}", "notes", "", notes, "added"))
            continue
        positions[sid] = number
        expected = {field: _norm_field(field, text) for field, text in text_fields(specs[sid])}
        expected["notes"] = _norm(specs[sid].get("notes", ""))
        label = next((shape for shape in all_shapes(slide.shapes) if shape.name == f"{sid}:_section"), None)
        # Covers and dividers never show the section label, so only content slides are compared.
        if specs[sid].get("section") and specs[sid]["kind"] not in ("cover", "section"):
            expected["section"] = _norm(specs[sid]["section"])
        actual = {}
        for owner, field, text in read_fields(slide):
            if owner == sid:
                actual.setdefault(field, _norm_field(field, text))  # the first shape owns the field
        if "section" in expected and label is not None and label.has_text_frame:
            actual["section"] = _norm(label.text_frame.text)
        actual["notes"] = _norm(slide.notes_slide.notes_text_frame.text) if slide.has_notes_slide else ""
        for field in list(expected) + [field for field in actual if field not in expected]:
            before, after = expected.get(field), actual.get(field)
            if before is None:
                changes.append(Change(sid, field, "", after, "added"))
            elif after is None:
                changes.append(Change(sid, field, before, "", "removed"))
            elif before != after:
                changes.append(Change(sid, field, before, after, "changed"))
        seen, pictures = set(), 0
        for shape in all_shapes(slide.shapes):
            parts = split_name(shape.name)
            # Generated shapes (owner "_references" and the like) and decorations carry no source text.
            foreign = parts and parts[0] != sid and not parts[0].startswith("_") and not parts[1].startswith("_")
            # A copy of a managed shape adds text; the first one keeps the field.
            duplicate = parts and parts[0] == sid and not parts[1].startswith("_") and shape.name in seen
            seen.add(shape.name)
            if parts and parts[0] == sid and parts[1].startswith("_diagram."):
                continue  # compared as a whole below
            if not parts or foreign or duplicate:
                text = _shape_text(shape, parts[1] if parts else "")
                if text:
                    changes.append(Change(sid, shape.name, "", text, "added"))
                # Pictures in picture placeholders report a placeholder type, so look at the p:pic tag too.
                pictures += shape.shape_type in VISUALS or shape._element.tag == qn("p:pic")
        if pictures:
            # Pictures and charts can't be written back to the source, but the user should know.
            changes.append(Change(sid, "visuals", "", f"[그림·차트 등 {pictures}개]", "added"))
        if specs[sid]["kind"] == "diagram" and base is not None:
            changes += _diagram_changes(slide, sid, specs[sid], deck, base)

    for spec in deck["slides"]:
        if spec["id"] not in positions:
            changes.append(Change(spec["id"], "", spec["title"], "", "removed"))
    deck_position = {spec["id"]: index for index, spec in enumerate(deck["slides"], start=1)}
    remaining = [spec["id"] for spec in deck["slides"] if spec["id"] in positions]
    # Order is compared among known slides only; added slides don't shift the reported position.
    for rank, (expected_id, sid) in enumerate(zip(remaining, positions), start=1):
        if expected_id != sid:
            changes.append(Change(sid, "order", str(deck_position[sid]), str(rank), "moved"))
    return changes


def roundtrip(pptx_path: Path, deck: dict, base=None) -> list:
    """Findings for source text that a freshly built deck doesn't show (body, notes, whole slides)."""
    findings = []
    for change in diff(pptx_path, deck, base):
        where = change.field or "slide"
        message = {"removed": "원고의 내용이 생성된 PPT에 없습니다.",
                   "changed": "생성된 PPT의 내용이 원고와 다릅니다.",
                   "added": "원고에 없는 내용이 생성된 PPT에 있습니다.",
                   "moved": "슬라이드 순서가 원고와 다릅니다."}[change.kind]
        findings.append(Finding("error", change.slide_id, where, "content-missing", message, "빌더 문제로 보고 사용자에게 알리기"))
    return findings
