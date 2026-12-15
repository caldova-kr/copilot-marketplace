import re
import shutil
import subprocess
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


def to_pdf(pptx: Path, out_dir: Path, soffice: str) -> Path:
    # The user's default LibreOffice profile keeps CJK font fallback; a fresh profile renders Hangul as boxes.
    out_dir.mkdir(parents=True, exist_ok=True)
    pdf = out_dir / f"{Path(pptx).stem}.pdf"
    pdf.unlink(missing_ok=True)
    subprocess.run([soffice, "--headless", "--convert-to", "pdf", "--outdir", str(out_dir), str(pptx)],
                   check=True, capture_output=True, timeout=300)
    if not pdf.is_file():
        raise RuntimeError("PDF가 만들어지지 않았습니다. 열려 있는 LibreOffice 창을 닫고 다시 실행하세요.")
    return pdf


def page_count(pdf: Path) -> int:
    return len(re.findall(rb"/Type\s*/Page(?![a-zA-Z])", Path(pdf).read_bytes()))
