import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills" / "writing-korean-tech-decks" / "scripts"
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
             "items": items if items is not None else [{"term": "자동 확장", "text": "KEDA 기반"}], "notes": notes}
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


ARCHITECTURE = {
    "workload": "demo", "environment": "prod", "subscription": "구독 1개", "icons": ["icons"],
    "global": [{"id": "afd", "icon": "front-door", "name": "Azure Front Door"}],
    "regions": [{"id": "kr", "location": "koreacentral", "label": "Korea Central", "cidr": "10.65.0.0/20",
                 "tag": "한국 계정"},
                {"id": "us", "location": "eastus2", "label": "East US 2", "cidr": "10.33.0.0/20", "highlight": True}],
    "vnet": {"id": "vnet", "rows": [
        [{"name": "snet-agc", "size": 24, "at": 0,
          "items": [{"id": "agc", "icon": "agc", "name": "AGC", "public": True, "waf": True}]},
         {"name": "snet-aks", "size": 22, "at": 1, "width": 2, "udr": True,
          "items": [{"id": "aks", "cluster": "AKS", "pools": [
              {"id": "apps", "pool": "User", "items": [
                  {"id": "api", "group": "API", "style": "api", "items": [{"icon": "k8s-service", "name": "Query"}]},
                  {"group": "Worker", "style": "worker", "items": [{"icon": "k8s-deployment", "name": "Consumer"}]}]},
              {"pool": "System", "items": [{"icon": "k8s-pod", "name": "ALB"}]}]}]}],
        [{"id": "pe", "name": "snet-pe", "size": 24, "at": 1, "items": [{"icon": "pe", "name": "Private Endpoint"}]},
         {"id": "fwsubnet", "name": "AzureFirewallSubnet", "size": 26, "at": 8, "proposed": True,
          "items": [{"id": "fw", "icon": "firewall", "name": "Firewall", "proposed": True}]}]]},
    "groups": [[{"id": "data", "name": "데이터", "items": [{"id": "evh", "icon": "event-hubs", "name": "Event Hubs", "pe": True},
                                                       {"id": "st", "icon": "storage", "name": "Storage", "pe": True}],
                 "flows": [["evh", "st"]]},
                {"id": "mon", "name": "모니터링", "only": ["us"], "items": [{"icon": "log-analytics", "name": "Logs"}]},
                {"id": "hub", "name": "통합", "only": ["kr"], "items": [{"icon": "log-analytics", "name": "Logs"}]}]],
    "routes": [{"from": "afd", "to": "agc"}],
    "links": [{"from": "agc", "to": "api"}, {"from": "pe", "to": "data", "type": "private"},
              {"from": "aks", "to": "fwsubnet", "type": "outbound"}, {"from": "vnet", "to": "hub", "type": "telemetry"}],
    "egress": {"from": "fw", "name": "Internet"},
    "collect": [{"from": "mon", "to": "hub"}],
}


def all_kinds_deck(directory: Path, **top):
    write_png(directory / "assets" / "arch.png", 400, 200)
    write_png(directory / "assets" / "flow.png", 300, 300)
    # Two stand-in SVG icons so builds, Office validation and renders cover embedded SVG; the rest fall back to text.
    for name in ("10073-icon-service-Front-Door-and-CDN-Profiles", "03328-icon-service-Application-Gateway-Containers"):
        (directory / "assets" / "icons").mkdir(parents=True, exist_ok=True)
        (directory / "assets" / "icons" / f"{name}.svg").write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 18 18"><rect width="18" height="18" rx="3" fill="#0078d4"/></svg>',
            encoding="utf-8")
    (directory / "assets" / "architecture.yaml").write_text(
        yaml.safe_dump(ARCHITECTURE, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return base_deck(
        {"id": "cover", "kind": "cover", "title": "Azure Container Apps", "subtitle": "개발자 교육",
         "notes": "오늘은 Container Apps의 구조와 배포 방식을 다룹니다."},
        {"id": "sec", "kind": "section", "title": "핵심 개념", "notes": "먼저 핵심 개념입니다."},
        points("pts", "주요 기능", [{"term": "자동 확장", "text": "KEDA 기반"}, "Scale to Zero"],
               section="개요", sources=["aca"]),
        {"id": "crd", "kind": "cards", "title": "구성 요소", "section": "개요", "notes": "구성 요소 네 가지입니다.",
         "cards": [{"title": "Environment", "text": "네트워크·로그 경계"},
                   {"title": "Revision", "items": ["불변 스냅샷", "트래픽 분할"]}]},
        {"id": "cmp", "kind": "compare", "title": "AKS 비교", "notes": "선택 기준을 비교합니다.",
         "columns": [{"title": "Container Apps", "items": ["클러스터 관리 없음"]},
                     {"title": "AKS", "items": ["Kubernetes API 전체", "노드 풀 제어"]}]},
        {"id": "stp", "kind": "steps", "title": "배포 흐름", "notes": "배포는 세 단계로 진행합니다.",
         "steps": [{"title": "빌드", "text": "ACR Tasks"}, {"title": "배포", "text": "az containerapp up"},
                   {"title": "확인", "text": "Log Analytics"}]},
        {"id": "img", "kind": "image", "title": "아키텍처", "image": "assets/arch.png", "caption": "Environment 구성",
         "items": ["VNet 통합", "내부 Ingress"], "sources": ["aca"], "notes": "구성도를 보며 설명합니다.",
         "highlights": [{"box": [0.1, 0.2, 0.5, 0.3], "label": 1}, {"box": [0.1, 0.6, 0.5, 0.1], "style": "underline", "label": 2}]},
        {"id": "tbl", "kind": "table", "title": "요금 플랜", "notes": "요금 플랜 두 가지입니다.",
         "table": {"header": ["플랜", "과금"], "rows": [["Consumption", "사용량 기반"], ["Dedicated", "워크로드 프로필"]]}},
        {"id": "cod", "kind": "code", "title": "배포 명령", "lang": "bash", "notes": "명령 한 줄로 배포합니다.",
         "code": "az containerapp up \\\n  --name hello \\\n  --image mcr.microsoft.com/k8se/quickstart:latest",
         "items": ["리소스 그룹 자동 생성"]},
        {"id": "pair", "kind": "image", "title": "구성 비교", "image": ["assets/arch.png", "assets/flow.png"],
         "caption": "왼쪽 환경 · 오른쪽 흐름", "sources": ["aca"], "notes": "두 그림을 나란히 봅니다."},
        {"id": "dgm", "kind": "diagram", "title": "리전 구성", "diagram": "assets/architecture.yaml",
         "notes": "리전마다 같은 구성을 둡니다."},
        {"id": "pan", "kind": "code", "title": "클라이언트 비교", "notes": "두 방식을 나란히 비교합니다.",
         "panels": [{"title": "CLI", "code": "az containerapp up \\\n  --name hello"},
                    {"title": "Bicep", "code": "param name string = 'hello'\nparam image string"}]},
        **{"sources": {"aca": {"title": "Azure Container Apps 개요", "group": "Container Apps 문서",
                               "url": "https://learn.microsoft.com/ko-kr/azure/container-apps/overview"}}, **top},
    )
