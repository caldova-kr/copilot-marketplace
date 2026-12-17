#!/usr/bin/env python3
"""deck.yaml 원고로 한국어 PPT를 만들고 검사한다: new / build / check / pull / render."""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from deckkit import build, check_pptx, check_source, model, pull, render, rules, theme  # noqa: E402

EXAMPLE = Path(__file__).resolve().parents[1] / "assets" / "example-deck.yaml"

def report(findings) -> int:
    errors = sum(1 for finding in findings if finding.level == "error")
    for finding in sorted(findings, key=lambda item: item.level):
        line = f"[{finding.level}] {finding.slide_id} {finding.field}: {finding.message}"
        print(line + (f" → {finding.suggest}" if finding.suggest else ""))
    print(f"오류 {errors}건, 주의 {len(findings) - errors}건")
    return 1 if errors else 0


def load(path):
    deck_path = Path(path)
    deck = model.load_deck(deck_path)
    theme.resolve(deck)  # preset and theme errors surface at check time, not only at build
    return deck_path, deck, rules.load_rules(deck_path, deck)


def cmd_new(args) -> int:
    folder = Path(args.folder)
    target = folder / "deck.yaml"
    data = EXAMPLE.read_bytes()
    (folder / "assets").mkdir(parents=True, exist_ok=True)
    # Write a complete temp file, then publish it without replacing anything: link (or rename on Windows)
    # fails when deck.yaml exists, even as a dangling symlink, so a crash never leaves a partial deck.yaml.
    handle, temp = tempfile.mkstemp(dir=folder, prefix=".deck-", suffix=".yaml")
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        try:
            os.link(temp, target)
        except FileExistsError:
            print(f"{target}: 이미 있어 덮어쓰지 않습니다.", file=sys.stderr)
            return 2
        except OSError:
            if os.name != "nt":
                raise
            try:
                os.rename(temp, target)
            except FileExistsError:
                print(f"{target}: 이미 있어 덮어쓰지 않습니다.", file=sys.stderr)
                return 2
    finally:
        if os.path.exists(temp):
            os.unlink(temp)
    print(f"예시 원고를 만들었습니다: {target}")
    return 0


def cmd_check(args) -> int:
    deck_path, deck, ruleset = load(args.deck)
    findings = check_source.check(deck, ruleset, deck_path.resolve().parent)
    if args.pptx:
        findings += check_pptx.check(Path(args.pptx), deck)
    return report(findings)


def cmd_build(args) -> int:
    deck_path, deck, ruleset = load(args.deck)
    findings = check_source.check(deck, ruleset, deck_path.resolve().parent)
    if any(finding.level == "error" for finding in findings):
        print("원고 오류를 먼저 고치세요. PPT를 만들지 않았습니다.")
        return report(findings)
    out = Path(args.output) if args.output else deck_path.resolve().parent / "out" / f"{deck['id']}.pptx"
    build.build(deck, deck_path, out)
    print(f"생성: {out}")
    # Read the built deck back and compare it with the source, so dropped body text or notes can't pass silently.
    return report(findings + check_pptx.check(out, deck) + pull.roundtrip(out, deck, deck_path.resolve().parent))


def cmd_pull(args) -> int:
    _, deck, _ = load(args.deck)
    changes = pull.diff(Path(args.pptx), deck, Path(args.deck).resolve().parent)
    if not changes:
        print("원고와 차이가 없습니다.")
    for change in changes:
        print(f"[{change.kind}] {change.slide_id} {change.field}: {change.before} → {change.after}")
    return 0


def publish(scratch: Path, out_dir: Path, pdf_name: str) -> None:
    """Swap the previous images and PDF for the new ones; on any failure the previous ones come back."""
    backup = scratch / "_previous"
    backup.mkdir(exist_ok=True)
    # render/ holds only generated files, so a PDF left by a differently named deck goes too.
    previous = sorted(set(out_dir.glob("slide-*.png")) | set(out_dir.glob("*.pdf")))
    made = [item for item in scratch.iterdir() if item != backup]
    moved_old, moved_new = [], []
    try:
        for old in previous:
            old.replace(backup / old.name)
            moved_old.append(old)
        for item in made:
            item.replace(out_dir / item.name)
            moved_new.append(out_dir / item.name)
    except OSError:
        for new in moved_new:
            new.unlink(missing_ok=True)
        for old in moved_old:
            (backup / old.name).replace(old)
        raise


def cmd_render(args) -> int:
    pptx = Path(args.pptx).resolve()
    soffice = render.find_soffice()
    if soffice is None:
        print("LibreOffice가 없어 렌더링하지 못했습니다. PowerPoint에서 직접 확인하세요.", file=sys.stderr)
        return 2
    out_dir = pptx.parent / "render"
    out_dir.mkdir(exist_ok=True)
    # Convert into a scratch folder so a failed run keeps the previous images.
    with tempfile.TemporaryDirectory(dir=out_dir) as scratch:
        pdf = render.to_pdf(pptx, Path(scratch), soffice)
        if shutil.which("pdftoppm"):
            subprocess.run(["pdftoppm", "-png", "-r", "80", str(pdf), str(Path(scratch) / "slide")], check=True)
        publish(Path(scratch), out_dir, pdf.name)
    if shutil.which("pdftoppm"):
        print(f"슬라이드 이미지: {out_dir}")
    else:
        print(f"PDF: {out_dir / pdf.name}")
    print("참고: LibreOffice에 없는 글꼴은 다른 글꼴로 대체되어 보일 수 있습니다.")
    return 0


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(prog="deck.py", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    new = commands.add_parser("new", help="예시 deck.yaml로 새 덱 폴더 만들기")
    new.add_argument("folder")
    check = commands.add_parser("check", help="원고 규칙 검사(--pptx로 PPT도 검사)")
    check.add_argument("deck")
    check.add_argument("--pptx")
    make = commands.add_parser("build", help="원고 검사 후 PPT 생성과 생성물 검사")
    make.add_argument("deck")
    make.add_argument("-o", "--output")
    diff = commands.add_parser("pull", help="PowerPoint에서 고친 내용과 원고 비교")
    diff.add_argument("pptx")
    diff.add_argument("deck")
    render = commands.add_parser("render", help="LibreOffice로 PDF·슬라이드 이미지 만들기")
    render.add_argument("pptx")
    args = parser.parse_args(argv)
    handlers = {"new": cmd_new, "check": cmd_check, "build": cmd_build, "pull": cmd_pull, "render": cmd_render}
    try:
        return handlers[args.command](args)
    except model.DeckError as error:
        print("\n".join(error.messages), file=sys.stderr)
        return 2
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, RuntimeError) as error:
        print(f"렌더링 실패: {error}", file=sys.stderr)
        return 2
    except OSError as error:
        print(f"파일 작업 실패: {error.filename or ''} ({error.strerror or error})", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
