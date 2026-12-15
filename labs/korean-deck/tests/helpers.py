import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills" / "korean-tech-deck" / "scripts"
sys.path.insert(0, str(SCRIPTS))


def write_png(path: Path, width: int, height: int) -> Path:
    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    row = b"\x00" + b"\x80\x80\x80" * width
    raw = zlib.compress(row * height)
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", raw) + chunk(b"IEND", b""))
    return path


def base_deck(*slides, **top):
    deck = {
        "id": "demo",
        "title": "데모 덱",
        "version": "0.1.0",
        "language": {"slides": "ko", "notes": "ko"},
        "sources": {"aca": {"title": "Azure Container Apps 개요", "url": "https://learn.microsoft.com/ko-kr/azure/container-apps/overview"}},
        "slides": list(slides) or [points("s01", "주요 기능")],
    }
    deck.update(top)
    return deck


def points(slide_id, title, items=None, notes="Container Apps의 주요 기능을 소개합니다.", **extra):
    slide = {"id": slide_id, "kind": "points", "title": title,
             "items": items or [{"term": "자동 확장", "text": "KEDA 기반"}], "notes": notes}
    slide.update(extra)
    return slide


class DeckCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name) / "내 발표 자료"
        self.dir.mkdir()

    def write(self, deck, name="deck.yaml", newline="\n") -> Path:
        path = self.dir / name
        text = yaml.safe_dump(deck, allow_unicode=True, sort_keys=False)
        path.write_bytes(text.replace("\n", newline).encode("utf-8"))
        return path
