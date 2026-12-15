import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

CANDIDATES = (
    "soffice",
    "/Applications/LibreOffice.app/Contents/MacOS/soffice",
    r"C:\Program Files\LibreOffice\program\soffice.exe",
)


def find_soffice():
    for candidate in CANDIDATES:
        found = shutil.which(candidate) or (candidate if Path(candidate).is_file() else None)
        if found:
            return found
    return None


def _families() -> str:
    found = ""
    if shutil.which("fc-list"):
        found = subprocess.run(["fc-list", ":", "family"], capture_output=True, text=True).stdout
    # LibreOffice also loads fonts from its own user profile, which fc-list and the OS folders don't cover.
    folders = [Path("/Library/Fonts"), Path.home() / "Library" / "Fonts",
               Path.home() / "Library" / "Application Support" / "LibreOffice" / "4" / "user" / "fonts",
               Path.home() / ".config" / "libreoffice" / "4" / "user" / "fonts"]
    return found + " " + " ".join(path.stem for folder in folders if folder.is_dir() for path in folder.iterdir())


def preview_font():
    """A gothic font LibreOffice can see when Malgun Gothic (bundled with Office, not the OS) is missing."""
    if sys.platform == "win32":
        return None
    families = _families().replace(" ", "").lower()
    if "malgun" in families:
        return None
    # Apple SD Gothic Neo is left out: LibreOffice on macOS doesn't resolve it and falls back to a serif for Latin text.
    for name in ("NanumGothic", "Noto Sans CJK KR"):
        if name.replace(" ", "").lower() in families:
            return name
    return None


def _with_font(pptx: Path, folder: Path, font: str) -> Path:
    copy = folder / Path(pptx).name
    with zipfile.ZipFile(pptx) as source, zipfile.ZipFile(copy, "w", zipfile.ZIP_DEFLATED) as target:
        for item in source.infolist():
            data = source.read(item.filename)
            if item.filename.endswith(".xml"):
                data = data.replace(b'typeface="Malgun Gothic"', f'typeface="{font}"'.encode("utf-8"))
            target.writestr(item, data)
    return copy


def to_pdf(pptx: Path, out_dir: Path, soffice: str) -> Path:
    # The user's default LibreOffice profile keeps CJK font fallback; a fresh profile renders Hangul as boxes.
    out_dir.mkdir(parents=True, exist_ok=True)
    pdf = out_dir / f"{Path(pptx).stem}.pdf"
    pdf.unlink(missing_ok=True)
    font = preview_font()
    with tempfile.TemporaryDirectory() as folder:
        source = _with_font(Path(pptx), Path(folder), font) if font else pptx
        subprocess.run([soffice, "--headless", "--convert-to", "pdf", "--outdir", str(out_dir), str(source)],
                       check=True, capture_output=True, timeout=300)
    if not pdf.is_file():
        raise RuntimeError("PDF가 만들어지지 않았습니다. 열려 있는 LibreOffice 창을 닫고 다시 실행하세요.")
    return pdf


def page_count(pdf: Path) -> int:
    """Leaf count of the page tree root (/Type /Pages without a /Parent), as LibreOffice writes it."""
    data = Path(pdf).read_bytes()
    for body in re.findall(rb"<<((?:(?!>>).)*?/Type\s*/Pages\b.*?)>>", data, re.S):
        if b"/Parent" not in body:
            found = re.search(rb"/Count\s+(\d+)", body)
            if found:
                return int(found.group(1))
    raise RuntimeError(f"{pdf}: PDF 페이지 트리를 찾지 못했습니다.")
