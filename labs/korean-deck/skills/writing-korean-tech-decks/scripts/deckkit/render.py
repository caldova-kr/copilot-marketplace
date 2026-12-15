import re
import shutil
import subprocess
import tempfile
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
    """Convert with a throwaway LibreOffice profile so a running LibreOffice does not block conversion."""
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as profile:
        subprocess.run([soffice, f"-env:UserInstallation={Path(profile).as_uri()}", "--headless",
                        "--convert-to", "pdf", "--outdir", str(out_dir), str(pptx)],
                       check=True, capture_output=True, timeout=300)
    return out_dir / f"{Path(pptx).stem}.pdf"


def page_count(pdf: Path) -> int:
    return len(re.findall(rb"/Type\s*/Page(?![a-zA-Z])", Path(pdf).read_bytes()))
