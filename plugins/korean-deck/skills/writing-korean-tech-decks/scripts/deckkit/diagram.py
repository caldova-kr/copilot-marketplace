"""Editable Azure architecture diagrams for `kind: diagram` slides.

The slide points to an architecture file (YAML). Every region gets the same block (subscription > region > resource
group > VNet > subnets, then PaaS groups), drawn side by side with PowerPoint shapes, official SVG icons and
orthogonal connectors. Shapes are named `<slide id>:_diagram.<n>` so deck checks skip the theme's color and size
rules for them; overlaps are still checked, and `crossings` finds connectors running over unrelated icons or names.
"""
import io
import ipaddress
import re
import string
import struct
import zlib
from pathlib import Path
from xml.etree import ElementTree

from lxml import etree
from pptx.dml.color import RGBColor
from pptx.enum.dml import MSO_LINE
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.opc.package import Part
from pptx.opc.packuri import PackURI
from pptx.oxml.ns import qn
from pptx.util import Emu, Pt

from .check_pptx import _width, wrap
from .model import DeckError, read_yaml

FIELD = "_diagram"
SVG_EXT = "{96DAC541-7B7A-43D3-8B79-37D633B846F1}"
ASVG = "http://schemas.microsoft.com/office/drawing/2016/SVG/main"
EMU = 914400

# Learn reference-architecture palette; meaning colors are the diagram's exception to the deck's three colors.
PALETTE = {
    "vnet": "0078D4", "subnet": "5B9BD5", "subnet_fill": "F4F9FE", "sub_fill": "EBF3FC", "rg": "7F7F7F",
    "rg_fill": "FAFAFA", "group": "F2F2F2", "api": "DDEBF7", "worker": "E2F0D9", "strip": "F2F2F2",
    "public": "ED7D31", "region": "5B9BD5", "white": "FFFFFF", "cluster": "326CE5", "pool": "A6A6A6",
    "pool_fill": "F7F7F7", "egress": "7F7F7F",
}
LINKS = {  # type: (color, dash, both ends, legend)
    "inbound": ("2E75B6", None, False, "Inbound"),
    "outbound": ("C00000", None, False, "Outbound"),
    "both": ("1F1F1F", None, True, "양방향"),
    "data": ("2E75B6", MSO_LINE.DASH, False, "데이터"),
    "private": ("7F7F7F", MSO_LINE.DASH, False, "Private Link"),
    "telemetry": ("7030A0", MSO_LINE.ROUND_DOT, False, "로그·메트릭"),
}
GROUP_STYLES = ("plain", "api", "worker")
# Small icons drawn right of an item's icon, in this order: flag -> (icon, legend).
BADGES = {"pe": ("private-endpoints", "PE"), "waf": ("web-application-firewall-policies-waf", "WAF")}
FLOW = "inbound"  # line type for flows inside a group
# The diagram draws on its own light backgrounds, so its text colors don't follow (possibly dark) deck themes.
INK = {"text": "1F1F1F", "muted": "595959", "accent": "0F6CBD"}
NAMING_FIELDS = {"type", "workload", "environment", "location"}
# Minimum sizes Azure requires for reserved or delegated subnets.
MIN_PREFIX = {"AzureFirewallSubnet": 26, "AzureFirewallManagementSubnet": 26, "AzureBastionSubnet": 26,
              "GatewaySubnet": 27}
ICON_MIN_PREFIX = {"application-gateway-containers": 24}
# Short names for common icons; any other name matches the icon file name (e.g. `azure-cosmos-db`).
ALIASES = {
    "front-door": "front-door-and-cdn-profiles", "afd": "front-door-and-cdn-profiles", "dns": "dns-zones",
    "agc": "application-gateway-containers", "waf": "web-application-firewall-policies-waf",
    "aks": "kubernetes-services", "firewall": "firewalls", "bastion": "bastions", "key-vault": "key-vaults",
    "storage": "storage-accounts", "acr": "container-registries", "log-analytics": "log-analytics-workspaces",
    "private-endpoint": "private-endpoints", "pe": "private-endpoints", "vnet": "virtual-networks",
    "resource-group": "resource-groups", "subscription": "subscriptions", "vmss": "vm-scale-sets",
    "documentdb": "azure-documentdb", "managed-redis": "azure-managed-redis", "databricks": "azure-databricks",
    "entra-id": "microsoft-entra-id-color-icon", "route-table": "route-tables", "udr": "route-tables",
    "managed-grafana": "azure-managed-grafana", "grafana": "azure-managed-grafana",
    "nsg": "network-security-groups", "dns-private-resolver": "dns-private-resolver",
    "k8s-service": "svc", "k8s-pod": "pod", "k8s-deployment": "deploy", "k8s-ingress": "ing",
}
LABEL_RE = re.compile(r"^\d+-icon-service-")
ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")


# -- loading ------------------------------------------------------------------
def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def _texts(value, where, errors, required=True):
    if value is None and not required:
        return ""
    if not isinstance(value, (str, int, float)) or not str(value).strip():
        errors.append(f"{where}: 글자가 필요합니다.")
        return ""
    return str(value).strip()


def _item(raw, where, errors, ids):
    if not isinstance(raw, dict):
        errors.append(f"{where}: icon, name을 가진 매핑이 필요합니다.")
        return None
    item = {"kind": "item", "icon": _norm(_texts(raw.get("icon"), f"{where}.icon", errors)),
            "name": _texts(raw.get("name"), f"{where}.name", errors), "id": raw.get("id"),
            **{key: _flag(raw, key, where, errors) for key in (*BADGES, "public", "proposed")}}
    if not item["icon"] and isinstance(raw.get("icon"), str) and raw["icon"].strip():
        errors.append(f"{where}.icon: 영문 아이콘 이름이나 별칭이 필요합니다(예: event-hubs): {raw['icon']}")
    _register(item, where, errors, ids)
    return item


def _items(raw_items, where, errors, ids):
    """Valid icon items only; the failures are already in errors."""
    return [item for item in (_item(raw, f"{where}.items[{n}]", errors, ids) for n, raw in enumerate(raw_items))
            if item]


def _integer(value):
    return isinstance(value, int) and not isinstance(value, bool)  # YAML true is an int in Python


def _listed(raw, key):
    """Missing means empty; any other value is kept so the list check that follows reports it."""
    value = raw.get(key)
    return [] if value is None else value


def _pairs(data, key, errors):
    """Mappings of a top-level list; anything else is reported."""
    raw = _listed(data, key)
    if not isinstance(raw, list):
        errors.append(f"{key}: from, to 매핑의 목록이 필요합니다.")
        return []
    kept = []
    for n, entry in enumerate(raw):
        if isinstance(entry, dict):
            kept.append(entry)
        else:
            errors.append(f"{key}[{n}]: from 매핑이 필요합니다.")
    return kept


def _flag(raw, key, where, errors):
    """true/false only; a quoted "false" would otherwise read as true."""
    value = raw.get(key, False)
    if not isinstance(value, bool):
        errors.append(f"{where}.{key}: true 또는 false여야 합니다.")
        return False
    return value


def _register(entry, where, errors, ids):
    key = entry.get("id")
    if key is None:
        return
    if not isinstance(key, str) or not ID_RE.fullmatch(key):
        errors.append(f"{where}.id: 영문, 숫자, -, _ 로 된 id가 필요합니다.")
        entry["id"] = None  # keep later reference checks away from unhashable values
    elif key in ids:
        errors.append(f"{where}.id: 중복된 id {key}")
    else:
        ids.add(key)


def _entry(raw, where, errors, ids):
    """One entry inside a subnet: item, group of items, node pool, or a vertical stack of those."""
    if isinstance(raw, list):
        stack = [_entry(part, f"{where}[{n}]", errors, ids) for n, part in enumerate(raw)]
        stack = [part for part in stack if part]
        if not stack:
            errors.append(f"{where}: 위아래로 쌓을 항목이 1개 이상 필요합니다.")
            return None
        return {"kind": "stack", "entries": stack}
    if isinstance(raw, dict) and "group" in raw:
        style = raw.get("style", "plain")
        if style not in GROUP_STYLES:
            errors.append(f"{where}.style: {', '.join(GROUP_STYLES)} 중 하나여야 합니다.")
        items = raw.get("items")
        if not isinstance(items, list) or not items:
            errors.append(f"{where}.items: 아이콘 1개 이상이 필요합니다.")
            items = []
        group = {"kind": "group", "name": _texts(raw.get("group"), f"{where}.group", errors), "style": style,
                 "id": raw.get("id"), "items": _items(items, where, errors, ids)}
        _register(group, where, errors, ids)
        return group
    if isinstance(raw, dict) and "pool" in raw:
        errors.append(f"{where}: pool은 cluster의 pools 안에 둡니다(예: {{cluster: AKS, pools: [{{pool: System, items: [...]}}]}}).")
        return None
    if isinstance(raw, dict) and "cluster" in raw:
        return _cluster(raw, where, errors, ids)
    return _item(raw, where, errors, ids)


def _cluster(raw, where, errors, ids):
    """AKS cluster box holding node pools side by side; each pool holds pods (items) or groups of them."""
    raw_pools = raw.get("pools")
    if not isinstance(raw_pools, list) or not raw_pools:
        errors.append(f"{where}.pools: 노드 풀 1개 이상이 필요합니다.")
        raw_pools = []
    pools = []
    for p, raw_pool in enumerate(raw_pools):
        at = f"{where}.pools[{p}]"
        if not isinstance(raw_pool, dict) or "pool" not in raw_pool:
            errors.append(f"{at}: pool, items 매핑이 필요합니다.")
            continue
        items = raw_pool.get("items")
        if not isinstance(items, list) or not items:
            errors.append(f"{at}.items: 파드 1개 이상이 필요합니다.")
            items = []
        entries = []
        for n, raw_entry in enumerate(items):
            entry = _entry(raw_entry, f"{at}.items[{n}]", errors, ids)
            if entry and entry["kind"] not in ("item", "group"):
                errors.append(f"{at}.items[{n}]: 노드 풀 안에는 아이콘 항목이나 group만 둡니다.")
            elif entry:
                entries.append(entry)
        pool = {"kind": "pool", "name": _texts(raw_pool.get("pool"), f"{at}.pool", errors), "id": raw_pool.get("id"),
                "entries": entries}
        _register(pool, at, errors, ids)
        pools.append(pool)
    icon = _texts(raw.get("icon", "aks"), f"{where}.icon", errors)
    cluster = {"kind": "cluster", "name": _texts(raw.get("cluster"), f"{where}.cluster", errors),
               "icon": _norm(icon) or "aks", "id": raw.get("id"), "pools": pools}
    if icon and not _norm(icon):  # same rule as icon items
        errors.append(f"{where}.icon: 영문 아이콘 이름이나 별칭이 필요합니다(예: aks): {icon}")
    _register(cluster, where, errors, ids)
    return cluster


def _walk_items(entries):
    for entry in entries:
        if entry["kind"] == "stack":
            yield from _walk_items(entry["entries"])
        elif entry["kind"] == "group":
            yield entry
            yield from entry["items"]
        elif entry["kind"] == "cluster":
            yield entry
            for pool in entry["pools"]:
                yield pool
                yield from _walk_items(pool["entries"])
        else:
            yield entry


def load(path: Path) -> dict:
    """Read and validate an architecture file; raises DeckError with every problem found."""
    path = Path(path)
    data = read_yaml(path)
    errors, ids = [], set()
    if not isinstance(data, dict):
        raise DeckError(f"{path}: 최상위는 regions, vnet을 가진 매핑이어야 합니다.")
    arch = {
        "workload": _texts(data.get("workload"), "workload", errors),
        "environment": _texts(data.get("environment", "prod"), "environment", errors),
        "naming": _texts(data.get("naming", "{type}-{workload}-{environment}-{location}-001"), "naming", errors),
        "subscription": _texts(data.get("subscription"), "subscription", errors, required=False),
        "base": path.resolve().parent,
    }
    try:
        fields = [(name, spec, conversion) for _, name, spec, conversion in string.Formatter().parse(arch["naming"])
                  if name is not None]
        valid = all(name in NAMING_FIELDS and not spec and not conversion for name, spec, conversion in fields)
    except ValueError:
        valid = False
    if not valid:
        errors.append("naming: {type}, {workload}, {environment}, {location}만 쓰는 이름 형식이어야 합니다.")
        arch["naming"] = "{type}-{workload}-{environment}-{location}-001"
    icons = data.get("icons", [])
    if isinstance(icons, str):
        icons = [icons]
    if not isinstance(icons, list) or not all(isinstance(entry, str) for entry in icons):
        errors.append("icons: 아이콘 폴더 경로 목록이 필요합니다.")
        icons = []
    arch["icons"] = []
    for entry in icons:
        try:
            folder = Path(entry).expanduser()
        except RuntimeError:  # ~user that doesn't exist
            errors.append(f"icons: 홈 폴더를 찾을 수 없는 경로입니다: {entry}")
            continue
        arch["icons"].append(folder if folder.is_absolute() else arch["base"] / folder)

    raw_global = _listed(data, "global")
    if not isinstance(raw_global, list):
        errors.append("global: 항목 목록이 필요합니다.")
        raw_global = []
    arch["global"] = [item for item in (_item(raw, f"global[{n}]", errors, ids) for n, raw in enumerate(raw_global))
                      if item]

    regions, seen_regions = [], set()
    raw_regions = data.get("regions")
    if not isinstance(raw_regions, list) or not raw_regions:
        errors.append("regions: 리전 1개 이상이 필요합니다.")
        raw_regions = []
    for n, raw in enumerate(raw_regions):
        where = f"regions[{n}]"
        if not isinstance(raw, dict):
            errors.append(f"{where}: id, location, label, cidr 매핑이 필요합니다.")
            continue
        region = {"id": _texts(raw.get("id"), f"{where}.id", errors),
                  "location": _texts(raw.get("location"), f"{where}.location", errors),
                  "label": _texts(raw.get("label"), f"{where}.label", errors),
                  "tag": _texts(raw.get("tag"), f"{where}.tag", errors, required=False),
                  "highlight": _flag(raw, "highlight", where, errors)}
        if region["id"] in seen_regions:
            errors.append(f"{where}.id: 중복된 리전 id {region['id']}")
        seen_regions.add(region["id"])
        try:
            region["cidr"] = ipaddress.IPv4Network(str(raw.get("cidr")))  # VNet address plans here are IPv4
        except ValueError:
            errors.append(f"{where}.cidr: 10.1.0.0/20 같은 IPv4 네트워크 주소가 필요합니다.")
            region["cidr"] = None
        regions.append(region)
    arch["regions"] = regions
    for index, region in enumerate(regions):
        for other in regions[:index]:
            if region["cidr"] and other["cidr"] and region["cidr"].overlaps(other["cidr"]):
                errors.append(f"regions: {other['id']} {other['cidr']}와 {region['id']} {region['cidr']} 주소가 겹칩니다.")

    vnet = data.get("vnet")
    rows = vnet.get("rows") if isinstance(vnet, dict) else None
    if not isinstance(rows, list) or not rows or not all(isinstance(row, list) and row for row in rows):
        errors.append("vnet.rows: 서브넷 목록의 목록(줄마다 서브넷 1개 이상)이 필요합니다.")
        rows = []
    arch["vnet_id"] = vnet.get("id") if isinstance(vnet, dict) else None
    holder = {"id": arch["vnet_id"]}
    _register(holder, "vnet", errors, ids)
    arch["vnet_id"] = holder["id"]
    subnets = []
    arch["rows"] = []
    for r, row in enumerate(rows):
        parsed = []
        for c, raw in enumerate(row):
            where = f"vnet.rows[{r}][{c}]"
            if not isinstance(raw, dict):
                errors.append(f"{where}: name, size, at, items 매핑이 필요합니다.")
                continue
            subnet = {"kind": "subnet", "name": _texts(raw.get("name"), f"{where}.name", errors),
                      "id": raw.get("id", raw.get("name")), "proposed": _flag(raw, "proposed", where, errors),
                      "udr": _flag(raw, "udr", where, errors), "width": raw.get("width", 1)}
            if (isinstance(subnet["width"], bool) or not isinstance(subnet["width"], (int, float))
                    or not 0 < subnet["width"] <= 100):  # also rejects inf and nan
                errors.append(f"{where}.width: 0보다 크고 100 이하인 숫자여야 합니다.")
                subnet["width"] = 1
            size, at = raw.get("size"), raw.get("at")
            if not _integer(size) or not 8 <= size <= 29 or not _integer(at) or at < 0:
                errors.append(f"{where}: size(접두사 길이, 예: 24)와 at(그 크기 블록의 순번, 0부터)이 필요합니다.")
                size, at = 24, 0
            subnet["size"], subnet["at"] = size, at
            _register(subnet, where, errors, ids)
            entries = raw.get("items")
            if not isinstance(entries, list) or not entries:
                errors.append(f"{where}.items: 항목 1개 이상이 필요합니다.")
                entries = []
            subnet["entries"] = [e for e in (_entry(raw_entry, f"{where}.items[{n}]", errors, ids)
                                             for n, raw_entry in enumerate(entries)) if e]
            minimum = MIN_PREFIX.get(subnet["name"])
            for item in _walk_items(subnet["entries"]):
                icon = ALIASES.get(item.get("icon", ""), item.get("icon", ""))
                if item["kind"] == "item" and icon in ICON_MIN_PREFIX:
                    minimum = min(minimum or 32, ICON_MIN_PREFIX[icon])
            if minimum and size > minimum:
                errors.append(f"{where}: {subnet['name']}는 /{minimum} 이상이어야 합니다(지금 /{size}).")
            parsed.append(subnet)
            subnets.append(subnet)
        arch["rows"].append(parsed)
    for region in regions:
        if not region["cidr"]:
            continue
        placed = []
        for subnet in subnets:
            cidr = subnet_cidr(region, subnet)
            if cidr is None:
                errors.append(f"vnet: {subnet['name']}(/{subnet['size']} {subnet['at']}번째)가 "
                              f"{region['id']} {region['cidr']} 범위 밖입니다.")
                continue
            for other, other_cidr in placed:
                if cidr.overlaps(other_cidr):
                    errors.append(f"vnet: {region['id']}에서 {other['name']} {other_cidr}와 "
                                  f"{subnet['name']} {cidr} 주소가 겹칩니다.")
            placed.append((subnet, cidr))

    groups = []
    raw_groups = _listed(data, "groups")
    if not isinstance(raw_groups, list):
        errors.append("groups: 묶음 목록(줄마다 묶음 1개 이상)이 필요합니다.")
        raw_groups = []
    for r, raw_row in enumerate(raw_groups):
        row = raw_row if isinstance(raw_row, list) else [raw_row]
        parsed = []
        for c, raw in enumerate(row):
            where = f"groups[{r}]" + (f"[{c}]" if isinstance(raw_row, list) else "")
            if not isinstance(raw, dict):
                errors.append(f"{where}: name, items 매핑이 필요합니다.")
                continue
            items = raw.get("items")
            if not isinstance(items, list) or not items:
                errors.append(f"{where}.items: 아이콘 1개 이상이 필요합니다.")
                items = []
            group = {"kind": "group", "style": "plain",
                     "name": _texts(raw.get("name"), f"{where}.name", errors, required=False),
                     "id": raw.get("id"), "items": _items(items, where, errors, ids),
                     "only": [] if raw.get("only") is None else raw.get("only"), "flows": _listed(raw, "flows")}
            _register(group, where, errors, ids)
            if not isinstance(group["only"], list) or ("only" in raw and not group["only"]) or any(
                    not isinstance(key, str) or key not in seen_regions for key in group["only"]):
                errors.append(f"{where}.only: regions의 id 목록이어야 합니다.")
                group["only"] = []
            parsed.append(group)
        groups.append(parsed)
    arch["groups"] = groups

    # Regions where each id is drawn: VNet ids everywhere, ids in an `only` group just in those regions.
    everywhere = {region["id"] for region in regions}
    present = {}
    for row in groups:
        for group in row:
            where_drawn = set(group["only"]) or everywhere
            for key in [group.get("id")] + [item.get("id") for item in group["items"]]:
                if key:
                    present[key] = where_drawn
    arch["routes"], arch["links"] = [], []
    global_ids = {item["id"] for item in arch["global"] if item.get("id")}
    for key in ("routes", "links"):
        raw_links = _listed(data, key)
        if not isinstance(raw_links, list):
            errors.append(f"{key}: from, to 매핑의 목록이 필요합니다.")
            raw_links = []
        for n, raw in enumerate(raw_links):
            where = f"{key}[{n}]"
            if not isinstance(raw, dict):
                errors.append(f"{where}: from, to 매핑이 필요합니다.")
                continue
            link = {"from": raw.get("from"), "to": raw.get("to"), "type": raw.get("type", "inbound")}
            if not all(isinstance(link[end], str) for end in ("from", "to", "type")):
                errors.append(f"{where}: from, to, type은 글자 하나씩이어야 합니다.")
                continue
            valid = True
            for end in ("from", "to"):
                if link[end] not in ids:
                    errors.append(f"{where}.{end}: 정의되지 않은 id입니다: {link[end]}")
                    valid = False
            if link["type"] not in LINKS:
                errors.append(f"{where}.type: {', '.join(LINKS)} 중 하나여야 합니다.")
                valid = False
            # routes start in the Global strip and end in a region; links stay inside a region.
            if valid and key == "routes" and (link["from"] not in global_ids or link["to"] in global_ids):
                errors.append(f"{where}: routes는 global 항목에서 리전 항목으로 연결합니다: {link['from']} → {link['to']}")
                valid = False
            if valid and key == "links" and (link["from"] in global_ids or link["to"] in global_ids):
                errors.append(f"{where}: links는 리전 안 항목끼리 연결합니다. global 연결은 routes에 적으세요.")
                valid = False
            if valid and key == "links" and not (present.get(link["from"], everywhere) & present.get(link["to"], everywhere)):
                errors.append(f"{where}: {link['from']}와 {link['to']}가 함께 그려지는 리전이 없습니다(only 확인).")
                valid = False
            if valid:
                arch[key].append(link)
    for group_row in groups:
        for group in group_row:
            names = {item["id"] for item in group["items"] if item and item.get("id")}
            flows = group["flows"] if isinstance(group["flows"], list) else [group["flows"]]
            group["flows"] = []
            for flow in flows:
                if isinstance(flow, list) and len(flow) == 2 and all(isinstance(end, str) and end in names
                                                                     for end in flow):
                    group["flows"].append(flow)
                else:
                    errors.append(f"groups.{group['name'] or group.get('id') or '이름 없는 묶음'}.flows: "
                                  f"같은 묶음 안 항목 id 두 개를 [from, to]로 적습니다: {flow}")
    # Egress leaves straight out of the block's right side, so it starts in a row's last subnet.
    corner = set()
    for row in arch["rows"]:
        if row:
            corner |= {row[-1].get("id")} | {item.get("id") for item in _walk_items(row[-1]["entries"])}
    arch["egress"] = None
    raw = data.get("egress")
    if raw is not None:
        if not isinstance(raw, dict):
            errors.append("egress: from, name 매핑이 필요합니다(예: {from: fw, name: Internet}).")
        else:
            name = _texts(raw.get("name", "Internet"), "egress.name", errors)
            if not isinstance(raw.get("from"), str) or raw["from"] not in corner:
                errors.append("egress.from: VNet 줄의 마지막 서브넷(또는 그 안 항목) id여야 오른쪽으로 나가는 "
                              f"경로가 다른 도형을 지나지 않습니다: {raw.get('from')}")
            elif name:
                arch["egress"] = {"from": raw["from"], "name": name}
    # Collected paths leave each block through its bottom, so both ends sit in the last row of groups; the target is
    # drawn in exactly one region (the central place).
    bottom = {}
    if groups and groups[-1]:
        for group in groups[-1]:
            for key in [group.get("id")] + [item.get("id") for item in group["items"]]:
                if key:
                    bottom[key] = group
    arch["collect"] = []
    for n, raw in enumerate(_pairs(data, "collect", errors)):
        where = f"collect[{n}]"
        ends = [raw.get("from"), raw.get("to")]
        if not all(isinstance(end, str) and end in bottom for end in ends):
            errors.append(f"{where}: from, to 모두 groups 마지막 줄의 묶음(또는 그 안 항목) id여야 합니다: {ends}")
        elif len(bottom[ends[1]]["only"]) != 1:
            errors.append(f"{where}.to: 모이는 곳은 only로 리전 1곳에만 그리는 묶음이어야 합니다: {ends[1]}")
        elif bottom[ends[0]] is bottom[ends[1]]:
            errors.append(f"{where}: from과 to가 같은 묶음 안에 있습니다. 묶음 안 연결은 flows에 적으세요.")
        else:
            arch["collect"].append({"from": ends[0], "to": ends[1], "region": bottom[ends[1]]["only"][0]})
    # Routes come in from the region's left edge, so their targets must sit in the first subnet or group of a row;
    # anything further right would put the path over the shapes in front of it.
    entry_points = set()
    for row in arch["rows"]:
        if row:
            entry_points.add(row[0].get("id"))
            entry_points.update(item.get("id") for item in _walk_items(row[0]["entries"]))
    for row in groups:
        if row:
            entry_points.add(row[0].get("id"))
            entry_points.update(item.get("id") for item in row[0]["items"])
    for route in arch["routes"]:
        if route["to"] not in entry_points:
            errors.append(f"routes: {route['to']}는 줄의 첫 서브넷(또는 첫 묶음)에 두어야 경로가 다른 도형을 지나지 않습니다.")
    if errors:
        raise DeckError([f"{path}: {message}" for message in errors])
    return arch


def subnet_cidr(region, subnet):
    """The `at`-th /size block inside the region CIDR, computed directly (no enumeration), or None if outside."""
    network, size, at = region["cidr"], subnet["size"], subnet["at"]
    if size < network.prefixlen or size > network.max_prefixlen or at >= 2 ** (size - network.prefixlen):
        return None
    start = int(network.network_address) + at * 2 ** (network.max_prefixlen - size)
    return ipaddress.IPv4Network((start, size))


def resource_name(arch, kind, region):
    return arch["naming"].format(type=kind, workload=arch["workload"], environment=arch["environment"],
                                 location=region["location"])


# -- icons --------------------------------------------------------------------
def _png(width: int, height: int) -> bytes:
    """Transparent PNG fallback with the icon's ratio; PowerPoint and LibreOffice draw the SVG on top."""
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    raw = zlib.compress((b"\x00" + b"\x00\x00\x00\x00" * width) * height)
    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", raw) + chunk(b"IEND", b"")


def _ratio(svg: bytes) -> float:
    try:
        root = ElementTree.fromstring(svg)
    except ElementTree.ParseError:
        return 1.0
    ratio = 1.0
    try:
        parts = [float(v) for v in re.split(r"[\s,]+", (root.get("viewBox") or "").strip()) if v]
        if len(parts) == 4 and parts[2] > 0 and parts[3] > 0:
            ratio = parts[2] / parts[3]
        else:
            width = float(re.sub(r"[a-z%]+$", "", root.get("width", "")))
            height = float(re.sub(r"[a-z%]+$", "", root.get("height", "")))
            ratio = width / height if width > 0 and height > 0 else 1.0
    except (ValueError, OverflowError):
        ratio = 1.0
    return min(max(ratio, 0.25), 4.0)  # icons are near square; clamp odd files so the fallback stays tiny


class Icons:
    def __init__(self, folders):
        self.index = {}
        for folder in folders:
            if not folder.is_dir():
                continue
            for svg in sorted(folder.rglob("*.svg")):
                key = _norm(LABEL_RE.sub("", svg.stem))
                self.index.setdefault(key, svg)
        self.parts = {}

    def find(self, name):
        return self.index.get(ALIASES.get(name, name)) or self.index.get(name)

    def missing(self, names):
        return sorted({name for name in names if not self.find(name)})


# -- drawing ------------------------------------------------------------------
class Canvas:
    def __init__(self, slide, sid, theme, icons, scale):
        self.slide, self.sid, self.theme, self.icons, self.k = slide, sid, theme, icons, scale
        self.count = self.source_count = 0
        self.font = theme["font"]
        self.colors = INK
        self.sources = []

    def name(self, shape, source=False):
        """Text from architecture.yaml gets a `t` so `pull` can compare it with a fresh drawing."""
        # Source text has its own numbering, so the same architecture always gives the same t-numbers whatever the
        # scale or legend placement; `pull` compares by that number.
        if source:
            self.source_count += 1
            shape.name = f"{self.sid}:{FIELD}.t{self.source_count}"
        else:
            self.count += 1
            shape.name = f"{self.sid}:{FIELD}.{self.count}"
        return shape

    @staticmethod
    def emu(value):
        return Emu(int(round(value * EMU)))

    def size(self, base):
        return round(base * self.k * 2) / 2  # half points keep sizes tidy

    def line_height(self, base):
        return self.size(base) * 1.2 / 72

    def lines(self, text, base, width):
        return len(wrap(text, Pt(self.size(base)), self.emu(max(width, 0.05))))

    def width(self, text, base):
        """Rendered width in inches, by the same estimate the deck check uses."""
        return max(_width(line, Pt(self.size(base))) for line in text.split("\n")) / EMU

    def text_height(self, text, base, width):
        return self.lines(text, base, width) * self.line_height(base) + 0.02

    def text(self, x, y, w, text, base=6.5, bold=False, color=None, align=PP_ALIGN.LEFT, source=False):
        """source: text from architecture.yaml, which `pull` compares with a fresh drawing."""
        h = self.text_height(text, base, w)
        shape = self.name(self.slide.shapes.add_textbox(self.emu(x), self.emu(y), self.emu(w), self.emu(h)), source)
        if source:
            self.sources.append(text)
        frame = shape.text_frame
        frame.word_wrap = True
        frame.auto_size = MSO_AUTO_SIZE.NONE
        frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
        for index, part in enumerate(text.split("\n")):
            paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
            paragraph.alignment = align
            run = paragraph.add_run()
            run.text = part
            font = run.font
            font.name, font.size, font.bold = self.font, Pt(self.size(base)), bold
            font.color.rgb = RGBColor.from_string(color or self.colors["text"])
            rpr = run._r.get_or_add_rPr()
            ea = rpr.find(qn("a:ea"))
            if ea is None:
                ea = etree.SubElement(rpr, qn("a:ea"))
            ea.set("typeface", self.font)
        return h

    def box(self, x, y, w, h, fill=None, line=None, width=1.0, dash=None, round_=True):
        shape = self.name(self.slide.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE if round_ else MSO_SHAPE.RECTANGLE,
            self.emu(x), self.emu(y), self.emu(w), self.emu(h)))
        if round_:
            shape.adjustments[0] = min(0.5, 0.05 / max(min(w, h), 0.01))
        shape.shadow.inherit = False
        if fill:
            shape.fill.solid()
            shape.fill.fore_color.rgb = RGBColor.from_string(fill)
        else:
            shape.fill.background()
        if line:
            shape.line.color.rgb = RGBColor.from_string(line)
            shape.line.width = Pt(width)
            if dash:
                shape.line.dash_style = dash
        else:
            shape.line.fill.background()
        return shape

    def pill(self, x, y, text, color, filled=False, source=False):
        w = self.width(text, 6) + 0.14
        h = self.line_height(6) + 0.04
        self.box(x, y, w, h, fill=color if filled else PALETTE["white"], line=color, width=0.75)
        self.text(x, y + 0.02, w, text, 6, True, "FFFFFF" if filled else color, PP_ALIGN.CENTER, source=source)
        return w

    def icon(self, name, cx, y, size, alt=None):
        """alt: alt text, the name the source gives the item; badges and other marks use the service name."""
        path = self.icons.find(name)
        if path is None:  # readable stand-in until the official icon folder is set
            shape = self.box(cx - size / 2, y, size, size, fill=PALETTE["white"], line=self.colors["accent"], width=0.75)
            frame = shape.text_frame
            frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
            frame.vertical_anchor = MSO_ANCHOR.MIDDLE
            run = frame.paragraphs[0].add_run()
            run.text = "".join(part[0] for part in name.split("-")[:2] if part).upper() or "?"
            run.font.size, run.font.bold, run.font.name = Pt(max(5, size * 20)), True, self.font
            run.font.color.rgb = RGBColor.from_string(self.colors["accent"])
            frame.paragraphs[0].alignment = PP_ALIGN.CENTER
            # The letters stand for the service; alt text names it in full, as the official icon would.
            readable = " ".join(word.capitalize() for word in ALIASES.get(name, name).split("-"))
            shape._element.nvSpPr.cNvPr.set("descr", alt or readable)
            return (cx - size / 2, y, size, size)
        svg = path.read_bytes()
        ratio = _ratio(svg)
        width = size * ratio if ratio <= 1 else size
        height = size if ratio <= 1 else size / ratio
        picture = self.name(self.slide.shapes.add_picture(
            # 256 px tall keeps the rounding of the ratio well inside the deck check's 2 % image-ratio limit.
            io.BytesIO(_png(min(1024, max(1, round(256 * width / height))), 256)), self.emu(cx - width / 2),
            self.emu(y + (size - height) / 2), self.emu(width), self.emu(height)))
        picture._element.nvPicPr.cNvPr.set("descr", alt or LABEL_RE.sub("", path.stem).replace("-", " "))
        part = self.icons.parts.get(path)
        package = self.slide.part.package
        if part is None or part.package is not package:
            partname = package.next_partname("/ppt/media/image%d.svg")
            part = self.icons.parts[path] = Part(partname, "image/svg+xml", package, svg)
        rid = self.slide.part.relate_to(part, RT.IMAGE)
        blip = picture._element.xpath(".//a:blip")[0]
        ext = etree.SubElement(etree.SubElement(blip, qn("a:extLst")), qn("a:ext"))
        ext.set("uri", SVG_EXT)
        etree.SubElement(ext, f"{{{ASVG}}}svgBlip", nsmap={"asvg": ASVG}).set(qn("r:embed"), rid)
        return (cx - width / 2, y + (size - height) / 2, width, height)

    def path(self, points, kind="inbound", width=1.25, arrow=True):
        color, dash, both, _ = LINKS[kind]
        builder = self.slide.shapes.build_freeform(round(points[0][0] * 100), round(points[0][1] * 100),
                                                   scale=EMU / 100)
        builder.add_line_segments([(round(x * 100), round(y * 100)) for x, y in points[1:]], close=False)
        shape = self.name(builder.convert_to_shape())
        shape.fill.background()
        shape.shadow.inherit = False
        shape.line.color.rgb = RGBColor.from_string(color)
        shape.line.width = Pt(width)
        if dash:
            shape.line.dash_style = dash
        ln = shape.line._get_or_add_ln()
        for tag, on in (("a:headEnd", both and arrow), ("a:tailEnd", arrow)):
            if on:
                etree.SubElement(ln, qn(tag)).set("type", "triangle")
        return shape


def elbow(a, b):
    """Orthogonal path between two boxes (x, y, w, h): straight when they share a row or column."""
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    gap = 0.03
    top, bottom = max(ay, by), min(ay + ah, by + bh)
    if bx >= ax + aw or bx + bw <= ax:
        right = bx >= ax + aw
        sx, ex = (ax + aw + gap, bx - gap) if right else (ax - gap, bx + bw + gap)
        if bottom - top > 0.05:
            y = (top + bottom) / 2
            return [(sx, y), (ex, y)]
        sy, ey = ay + ah / 2, by + bh / 2
        mid = (sx + ex) / 2
        return [(sx, sy), (mid, sy), (mid, ey), (ex, ey)]
    left, right_edge = max(ax, bx), min(ax + aw, bx + bw)
    down = by >= ay + ah
    sy, ey = (ay + ah + gap, by - gap) if down else (ay - gap, by + bh + gap)
    if right_edge - left > 0.05:
        x = (left + right_edge) / 2
        return [(x, sy), (x, ey)]
    sx, ex = ax + aw / 2, bx + bw / 2
    mid = (sy + ey) / 2
    return [(sx, sy), (sx, mid), (ex, mid), (ex, ey)]


class Layout:
    """Measures and draws one region block; heights depend only on width, so every region lines up."""

    BADGE = 0.15  # badge (PE, WAF) size in inches at scale 1
    # Room under the VNet and between groups, so links crossing them show as arrows, not just arrowheads.
    OUTSIDE = 0.18
    GROUP_GAP = 0.18

    def __init__(self, canvas, arch, inner=True):
        """inner: draw flows inside each region too; overviews of several regions show only flows between them."""
        self.c, self.arch, self.k, self.inner = canvas, arch, canvas.k, inner
        # Links between subnet rows need a visible stretch of line, not just an arrowhead.
        self.row_gap = 0.16 if inner else 0.06
        self.rects = {}
        self.parents = {}  # item id -> box of the subnet holding it; routes end at that edge
        # Link ends keep their name under the icon, so connectors leaving sideways don't cross it.
        self.linked = set()
        if inner:
            self.linked = {end for link in arch["links"] for end in (link["from"], link["to"])}
            if arch["egress"]:
                self.linked.add(arch["egress"]["from"])
        # Groups without a name have no box; a link into one ends at a bracket over the row.
        self.bare = {group["id"] for row in arch["groups"] for group in row if group.get("id") and not group["name"]}

    # sizes in inches at the current scale
    def s(self, value):
        return value * self.k

    def label_lines(self, text, width, base=6.5):
        return self.c.text_height(text, base, width)

    def heading(self, texts, base, width):
        """Height of a container title; the longest region's text decides so every block lines up."""
        return max(self.c.text_height(text, base, width) for text in texts) + 0.06

    def subnet_titles(self, subnet):
        return [f"{subnet['name']}  {subnet_cidr(region, subnet)}" for region in self.arch["regions"]]

    def title_width(self, subnet, width):
        """Room for the subnet title; a route table icon takes the top right corner."""
        return width - 0.25 - (self.s(0.13) + 0.04 if subnet["udr"] else 0)

    def names(self, kind, suffix=""):
        return [resource_name(self.arch, kind, region) + (f"  {region['cidr']}" if suffix else "")
                for region in self.arch["regions"]]

    # -- measuring -----------------------------------------------------------
    # inner: a pod inside a node pool, drawn at the group icon size.
    def natural(self, entry, inner=False):
        k = self.k
        if entry["kind"] == "stack":
            return max(self.natural(part) for part in entry["entries"])
        if entry["kind"] == "group":
            slots = max(max(self.c.width(item["name"], 5.5) for item in entry["items"]) + 0.06, 0.3 * k)
            return max(self.c.width(entry["name"], 6), len(entry["items"]) * slots) + 0.12
        if entry["kind"] == "cluster":
            pools = sum(self.natural(pool) for pool in entry["pools"]) + self.s(0.05) * (len(entry["pools"]) - 1)
            return max(self.c.width(entry["name"], 6.5) + self.s(0.16) + 0.08, pools) + 0.1
        if entry["kind"] == "pool":
            inside = sum(self.natural(part, True) for part in entry["entries"])
            return max(self.c.width(entry["name"], 5.5), inside + self.s(0.04) * (len(entry["entries"]) - 1)) + 0.08
        if inner:
            return max(min(self.c.width(entry["name"], 5.5), 0.9 * k) + 0.04, self.slot(entry, 0.2))
        return max(min(self.c.width(entry["name"], 6.5), 1.1 * k), 0.4 * k) + 0.1

    def cluster_title(self, cluster, width):
        return max(self.s(0.16), self.c.text_height(cluster["name"], 6.5, width - 0.12 - self.s(0.16))) + 0.06

    def pool_title(self, pool, width):
        return self.c.text_height(pool["name"], 5.5, width - 0.08) + 0.03

    def entry_height(self, entry, width, inner=False):
        k = self.k
        if entry["kind"] == "stack":
            return sum(self.entry_height(part, width) for part in entry["entries"]) + 0.05 * k * (len(entry["entries"]) - 1)
        if entry["kind"] == "group":
            slot = width / max(len(entry["items"]), 1)
            label = max(self.label_lines(item["name"], slot, 5.5) for item in entry["items"])
            return self.group_title(entry, width, 6) + self.public(entry) + self.s(0.2) + label + 0.04
        if entry["kind"] == "cluster":
            widths = self.split(entry["pools"], width - 0.1, self.s(0.05))
            return (self.cluster_title(entry, width) + max(self.entry_height(pool, w) for pool, w in zip(entry["pools"], widths))
                    + 0.05)
        if entry["kind"] == "pool":
            widths = self.split(entry["entries"], width - 0.08, self.s(0.04), True)
            return (self.pool_title(entry, width)
                    + max(self.entry_height(part, w, True) for part, w in zip(entry["entries"], widths)) + 0.04)
        public = self.s(0.12) if entry["public"] else 0
        if inner:
            return self.s(0.2) + 0.03 + self.label_lines(entry["name"], width, 5.5) + public
        return self.s(0.26) + 0.03 + self.label_lines(entry["name"], width) + public

    def slot(self, item, size):
        """Width one icon needs in a row of equal slots: the icon and its badges, centred together."""
        return self.s(size) + self.badge_width(item) + 0.06

    def least(self, entry, inner=False):
        """Narrowest column that still holds the entry's icons side by side."""
        if entry["kind"] == "stack":
            return max(self.least(part) for part in entry["entries"])
        if entry["kind"] == "group":
            return sum(self.slot(item, 0.2) for item in entry["items"]) + 0.06
        if entry["kind"] == "cluster":
            return sum(self.least(pool) for pool in entry["pools"]) + self.s(0.05) * (len(entry["pools"]) - 1) + 0.1
        if entry["kind"] == "pool":
            return (sum(self.least(part, True) for part in entry["entries"])
                    + self.s(0.04) * (len(entry["entries"]) - 1) + 0.08)
        if inner:
            return self.slot(entry, 0.2)
        return self.s(0.26) + 0.06 + self.badge_width(entry)

    def split(self, entries, width, gap, inner=False):
        """Every column gets its least width first; the rest follows the natural (name) widths."""
        room = width - gap * (len(entries) - 1)
        least = [self.least(entry, inner) for entry in entries]
        spare = room - sum(least)
        if spare <= 0:
            return [room * value / sum(least) for value in least]
        wants = [max(self.natural(entry, inner) - low, 0) for entry, low in zip(entries, least)]
        total = sum(wants)
        return [low + (spare * want / total if total else spare / len(entries)) for low, want in zip(least, wants)]

    def columns(self, subnet, width):
        return self.split(subnet["entries"], width, 0.06 * self.k)

    def single(self, subnet, width):
        """One icon with its name beside it; a narrow subnet puts the name under the icon instead."""
        if len(subnet["entries"]) != 1 or subnet["entries"][0]["kind"] != "item":
            return False
        item = subnet["entries"][0]
        if item.get("id") in self.linked:
            return False
        badge = self.badge_width(item)
        room = width - 0.12 - self.s(0.26) - badge - 0.12
        return room >= min(self.c.width(item["name"], 6.5) + 0.02, 0.6)

    def cramped(self, region, width):
        """True when some icon slot is narrower than its icon; the caller tries a smaller scale or stops."""
        def tight(entry, w):
            return w + 0.005 < self.least(entry)

        inner = width - 0.4
        for row in self.arch["rows"]:
            for subnet, sw in zip(row, self.row_widths(row, inner)):
                if not self.single(subnet, sw) and any(tight(entry, w) for entry, w in zip(subnet["entries"], self.columns(subnet, sw - 0.12))):
                    return True
        for row in self.group_rows(region):
            widths = self.group_widths(row, width - 0.24)
            if any(slot < self.slot(item, 0.26) for group, w in zip(row, widths)
                   for item, slot in zip(group["items"], self.item_widths(group, w))):
                return True
        return False

    def subnet_height(self, subnet, width):
        inner = width - 0.12
        head = self.heading(self.subnet_titles(subnet), 6.5, self.title_width(subnet, width))
        if self.single(subnet, width):
            item = subnet["entries"][0]
            badge = self.badge_width(item)
            label = self.label_lines(item["name"], inner - self.s(0.26) - badge - 0.12)
            return head + max(self.s(0.26), label) + (self.s(0.12) if item["public"] else 0) + 0.06
        body = max(self.entry_height(entry, w) for entry, w in zip(subnet["entries"], self.columns(subnet, inner)))
        return head + body + 0.05

    def row_widths(self, row, width, gap=0.06):
        total = sum(subnet["width"] for subnet in row)
        return [(width - gap * (len(row) - 1)) * subnet["width"] / total for subnet in row]

    def group_widths(self, row, width):
        """Shares follow what each group needs without breaking a word: per icon its slot or its longest word, and
        room for the group title."""
        def need(group):
            icons = sum(self.item_need(item) for item in group["items"])
            title = max((self.c.width(word, 6.5) for word in group["name"].split()), default=0) + 0.12
            return max(icons, title)
        return self.row_widths([{"width": need(group)} for group in row], width, self.GROUP_GAP)

    def group_rows(self, region):
        rows = []
        for row in self.arch["groups"]:
            kept = [group for group in row if not group["only"] or region["id"] in group["only"]]
            if kept:
                rows.append(kept)
        return rows

    def group_title(self, group, width, base):
        """Title block height; long names wrap, so icons start below the real title. No name, no title."""
        return self.c.text_height(group["name"], base, width - 0.12) + 0.01 if group["name"] else 0.02

    def public(self, group):
        return self.s(0.12) if any(item["public"] for item in group["items"]) else 0

    def item_need(self, item):
        """An icon slot, or the longest word of the name when that is wider."""
        return max(self.slot(item, 0.26), max(self.c.width(word, 6.5) for word in item["name"].split()) + 0.12)

    def item_widths(self, group, width):
        """Each icon gets its slot first; the rest goes to the names that want more."""
        least = [self.slot(item, 0.26) for item in group["items"]]
        spare = width - sum(least)
        if spare <= 0:
            return [width * value / sum(least) for value in least]
        wants = [self.item_need(item) - low for item, low in zip(group["items"], least)]
        if sum(wants) <= spare:  # everything fits: share what is left equally
            return [low + want + (spare - sum(wants)) / len(least) for low, want in zip(least, wants)]
        return [low + spare * want / sum(wants) for low, want in zip(least, wants)]

    def group_height(self, group, width):
        label = max(self.label_lines(item["name"], slot)
                    for item, slot in zip(group["items"], self.item_widths(group, width)))
        return self.group_title(group, width, 6.5) + 0.01 + self.public(group) + self.s(0.26) + 0.03 + label + 0.05

    def egress_margin(self):
        """Room right of each block for the egress tag, when this drawing shows egress."""
        out = self.arch["egress"]
        return self.c.width(out["name"], 6) + 0.14 + 0.14 if out and self.inner else 0

    def tag_below(self, width):
        """Tags move under the region name in every block when one of them doesn't fit beside its name."""
        return any(region["tag"] and self.c.width(region["label"], 8.5) + 0.24 + self.c.width(region["tag"], 6) + 0.14
                   > width - 0.08 for region in self.arch["regions"])

    def region_head(self, width):
        return self.c.line_height(8.5) + 0.06 + (self.c.line_height(6) + 0.08 if self.tag_below(width) else 0)

    def block_height(self, region, width):
        head = self.region_head(width)
        rg_head = self.heading(self.names("rg"), 7, width - 0.12 - 0.3) + 0.02
        vnet_head = self.heading(self.names("vnet", "cidr"), 6.5, width - 0.24 - 0.3) + 0.02
        vnet_inner = width - 0.12 - 0.12 - 0.16
        rows = sum(max(self.subnet_height(subnet, w) for subnet, w in zip(row, self.row_widths(row, vnet_inner)))
                   for row in self.arch["rows"]) + self.row_gap * (len(self.arch["rows"]) - 1)
        vnet = vnet_head + rows + 0.08
        groups = 0
        for row in self.group_rows(region):
            widths = self.group_widths(row, width - 0.24)
            groups += max(self.group_height(group, w) for group, w in zip(row, widths)) + 0.06
        return head + rg_head + vnet + self.OUTSIDE + groups + 0.04

    def badge_width(self, item):
        return sum(item.get(flag, False) for flag in BADGES) * (self.s(self.BADGE) + 0.01)

    def badge(self, icon, top, item):
        """Badges (PE, WAF) just right of the icon, in the icon row: they touch neither the icon nor the title above.
        Returns the icon box widened by the badges, so connectors start and end outside them."""
        size = self.s(self.BADGE)
        x, y, w, h = icon
        for flag, (name, _) in BADGES.items():
            if item.get(flag):
                self.c.icon(name, x + w + 0.01 + size / 2, top, size)
                w += 0.01 + size
        return (x, y, w, h)

    # -- drawing -------------------------------------------------------------
    def draw_item(self, item, cx, y, width, size=0.26, base=6.5, region=None):
        c = self.c
        top = y
        if item["public"]:
            c.pill(cx - 0.05, y, "Public", PALETTE["public"], filled=True)
            top += self.s(0.12)
        box = c.icon(item["icon"], cx - self.badge_width(item) / 2, top, self.s(size), item["name"])
        box = self.badge(box, top, item)
        c.text(cx - width / 2, top + self.s(size) + 0.03, width, item["name"], base,
               color=self.c.colors["accent"] if item["proposed"] else None, align=PP_ALIGN.CENTER, source=True)
        if item.get("id"):
            self.rects[item["id"]] = box
        return box

    def draw_entry(self, entry, x, y, width, region):
        c, k = self.c, self.k
        if entry["kind"] == "stack":
            for part in entry["entries"]:
                h = self.entry_height(part, width)
                self.draw_entry(part, x, y, width, region)
                y += h + 0.05 * k
            return
        if entry["kind"] == "group":
            h = self.entry_height(entry, width)
            c.box(x, y, width, h, fill=PALETTE[entry["style"]] if entry["style"] != "plain" else PALETTE["group"])
            c.text(x + 0.05, y + 0.02, width - 0.1, entry["name"], 6, True, source=True)
            slot = width / len(entry["items"])
            for n, item in enumerate(entry["items"]):
                self.draw_item(item, x + slot * (n + 0.5), y + self.group_title(entry, width, 6), slot, 0.2, 5.5)
            if entry.get("id"):
                self.rects[entry["id"]] = (x, y, width, h)
            return
        if entry["kind"] == "cluster":
            h = self.entry_height(entry, width)
            c.box(x, y, width, h, fill=PALETTE["white"], line=PALETTE["cluster"], width=1.0)
            size = self.s(0.16)
            c.icon(entry["icon"], x + 0.05 + size / 2, y + 0.03, size, entry["name"])
            name_w = width - 0.12 - size
            c.text(x + 0.09 + size, y + 0.03 + max(0, (size - c.text_height(entry["name"], 6.5, name_w)) / 2), name_w,
                   entry["name"], 6.5, True, source=True)
            top = y + self.cluster_title(entry, width)
            gap = self.s(0.05)
            px = x + 0.05
            for pool, pw in zip(entry["pools"], self.split(entry["pools"], width - 0.1, gap)):
                self.draw_pool(pool, px, top, pw, y + h - 0.05 - top, region)
                px += pw + gap
            if entry.get("id"):
                self.rects[entry["id"]] = (x, y, width, h)
            return
        self.draw_item(entry, x + width / 2, y, width, region=region)

    def draw_pool(self, pool, x, y, w, h, region):
        """Dashed node pool with its pods side by side (Learn draws pools inside the cluster, pods inside pools)."""
        c = self.c
        c.box(x, y, w, h, fill=PALETTE["pool_fill"], line=PALETTE["pool"], width=0.75, dash=MSO_LINE.DASH)
        c.text(x + 0.04, y + 0.02, w - 0.08, pool["name"], 5.5, True, c.colors["muted"], source=True)
        top = y + self.pool_title(pool, w)
        gap = self.s(0.04)
        ex = x + 0.04
        for part, pw in zip(pool["entries"], self.split(pool["entries"], w - 0.08, gap, True)):
            if part["kind"] == "group":
                self.draw_entry(part, ex, top, pw, region)
            else:
                self.draw_item(part, ex + pw / 2, top, pw, 0.2, 5.5)
            ex += pw + gap
        if pool.get("id"):
            self.rects[pool["id"]] = (x, y, w, h)

    def draw_subnet(self, subnet, region, x, y, w, h):
        c = self.c
        c.box(x, y, w, h, fill=PALETTE["subnet_fill"], line=PALETTE["subnet"], width=1.0, dash=MSO_LINE.DASH)
        c.icon("subnet", x + 0.1, y + 0.04, self.s(0.13))
        if subnet["udr"]:
            c.icon("route-tables", x + w - 0.06 - self.s(0.13) / 2, y + 0.04, self.s(0.13))
        cidr = subnet_cidr(region, subnet)
        c.text(x + 0.2, y + 0.04, self.title_width(subnet, w), f"{subnet['name']}  {cidr}", 6.5, True,
               color=c.colors["accent"] if subnet["proposed"] else None, source=True)
        inner_x, inner_w = x + 0.06, w - 0.12
        top = y + self.heading(self.subnet_titles(subnet), 6.5, self.title_width(subnet, w))
        if self.single(subnet, w):
            item = subnet["entries"][0]
            if item["public"]:
                c.pill(inner_x, top, "Public", PALETTE["public"], filled=True)
                top += self.s(0.12)
            size = self.s(0.26)
            icon = c.icon(item["icon"], inner_x + size / 2 + 0.04, top, size, item["name"])
            icon = self.badge(icon, top, item)
            # The name starts after the icon's full slot and its badges, also when a narrow icon leaves room.
            label_x = inner_x + 0.04 + size + self.badge_width(item) + 0.06
            label_w = inner_w - size - self.badge_width(item) - 0.12
            label_h = c.text_height(item["name"], 6.5, label_w)
            c.text(label_x, top + max(0, (size - label_h) / 2), label_w, item["name"], 6.5,
                   color=c.colors["accent"] if item["proposed"] else None, source=True)
            if item.get("id"):
                self.rects[item["id"]] = icon
                self.parents[item["id"]] = (x, y, w, h)
            if subnet.get("id"):
                self.rects[subnet["id"]] = (x, y, w, h)
            return
        for entry, width in zip(subnet["entries"], self.columns(subnet, inner_w)):
            self.draw_entry(entry, inner_x, top, width, region)
            inner_x += width + 0.06 * self.k
        if subnet.get("id"):
            self.rects[subnet["id"]] = (x, y, w, h)
        for item in _walk_items(subnet["entries"]):
            if item.get("id"):
                self.parents[item["id"]] = (x, y, w, h)

    def draw_block(self, region, x, y, w, h):
        c = self.c
        self.rects, self.parents = {}, {}
        c.box(x, y, w, h, line=PALETTE["region"], width=1.25, dash=MSO_LINE.ROUND_DOT)
        title_w = min(c.width(region["label"], 8.5) + 0.04, w - 0.16)
        c.text(x + 0.08, y + 0.03, title_w, region["label"], 8.5, True, PALETTE["vnet"], source=True)
        if region["tag"]:
            below = self.tag_below(w)
            c.pill(x + 0.08 if below else x + 0.08 + title_w + 0.1,
                   y + c.line_height(8.5) + 0.05 if below else y + 0.04, region["tag"],
                   "C00000" if region["highlight"] else PALETTE["vnet"], source=True)
        top = y + self.region_head(w)
        rg_x, rg_w = x + 0.06, w - 0.12
        c.box(rg_x, top, rg_w, y + h - 0.06 - top, fill=PALETTE["rg_fill"], line=PALETTE["rg"], width=1.0)
        c.icon("resource-groups", rg_x + 0.12, top + 0.04, self.s(0.15))
        c.text(rg_x + 0.24, top + 0.04, rg_w - 0.3, resource_name(self.arch, "rg", region), 7, True, source=True)
        top += self.heading(self.names("rg"), 7, rg_w - 0.3) + 0.02
        vx, vw = rg_x + 0.06, rg_w - 0.12
        inner = vw - 0.16
        row_heights = []
        for row in self.arch["rows"]:
            row_heights.append(max(self.subnet_height(subnet, sw) for subnet, sw in zip(row, self.row_widths(row, inner))))
        vnet_head = self.heading(self.names("vnet", "cidr"), 6.5, vw - 0.3) + 0.02
        vnet_h = vnet_head + sum(row_heights) + self.row_gap * (len(row_heights) - 1) + 0.08
        c.box(vx, top, vw, vnet_h, fill=PALETTE["white"], line=PALETTE["vnet"], width=2.0)
        if self.arch["vnet_id"]:
            self.rects[self.arch["vnet_id"]] = (vx, top, vw, vnet_h)
        c.icon("virtual-networks", vx + 0.12, top + 0.04, self.s(0.15))
        c.text(vx + 0.24, top + 0.04, vw - 0.3, f"{resource_name(self.arch, 'vnet', region)}  {region['cidr']}", 6.5, True,
               source=True)
        ry = top + vnet_head
        for row, row_h in zip(self.arch["rows"], row_heights):
            sx = vx + 0.08
            for subnet, sw in zip(row, self.row_widths(row, inner)):
                self.draw_subnet(subnet, region, sx, ry, sw, row_h)
                sx += sw + 0.06
            ry += row_h + self.row_gap
        top += vnet_h + self.OUTSIDE
        for row in self.group_rows(region):
            widths = self.group_widths(row, rg_w - 0.12)
            row_h = max(self.group_height(group, gw) for group, gw in zip(row, widths))
            gx = rg_x + 0.06
            for group, gw in zip(row, widths):
                if group["name"]:  # without a name the services just sit in the RG, as on Learn diagrams
                    c.box(gx, top, gw, row_h, fill=PALETTE["group"])
                    c.text(gx + 0.06, top + 0.03, gw - 0.12, group["name"], 6.5, True, c.colors["muted"], source=True)
                ix = gx
                for item, slot in zip(group["items"], self.item_widths(group, gw)):
                    self.draw_item(item, ix + slot / 2, top + self.group_title(group, gw, 6.5) + 0.01, slot,
                                   region=region)
                    ix += slot
                for start, end in group["flows"] if self.inner else []:
                    a, b = self.rects[start], self.rects[end]
                    c.path(elbow(a, b), FLOW, 1.0)
                if group.get("id"):
                    self.rects[group["id"]] = (gx, top, gw, row_h)
                for item in group["items"]:
                    if item.get("id"):
                        self.parents[item["id"]] = (gx, top, gw, row_h)
                gx += gw + self.GROUP_GAP
            top += row_h + 0.06
        links = [dict(link, type="telemetry") for link in self.arch["collect"]]
        if self.inner:
            links = self.arch["links"] + links
        for link in links:
            if link["from"] in self.rects and link["to"] in self.rects:
                a, b = self.rects[link["from"]], self.rects[link["to"]]
                if link["to"] in self.bare and b[1] >= a[1] + a[3]:
                    # Bracket over the whole row, so the arrow plainly means every service in it.
                    bx, by, bw, _ = b
                    c.path([(bx, by + 0.06), (bx, by), (bx + bw, by), (bx + bw, by + 0.06)], link["type"], 0.75,
                           arrow=False)
                    b = (bx, by - 0.01, bw, b[3])
                c.path(elbow(a, b), link["type"])
        # Egress: straight out of the right side, through the subnet, VNet, RG and region borders, to a tag beside
        # the block; the caller keeps room for it (egress_margin).
        out = self.arch["egress"]
        if self.inner and out and out["from"] in self.rects:
            icon = self.rects[out["from"]]
            tag_h = c.line_height(6) + 0.04
            cy = icon[1] + icon[3] / 2
            c.pill(x + w + 0.07, cy - tag_h / 2, out["name"], PALETTE["egress"], source=True)
            c.path([(icon[0] + icon[2] + 0.03, cy), (x + w + 0.05, cy)], "outbound")
        return dict(self.rects), dict(self.parents)


def legend(c, arch, used, items, x=0.0, y=0.0, draw=True):
    """Only the marks the drawing uses (links in `used`, flags of `items`), from x; returns the width so callers
    can place it before drawing."""
    boxes = [("VNet", dict(fill=PALETTE["white"], line=PALETTE["vnet"], width=1.5)),
             ("Subnet", dict(fill=PALETTE["subnet_fill"], line=PALETTE["subnet"], dash=MSO_LINE.DASH)),
             ("RG", dict(fill=PALETTE["rg_fill"], line=PALETTE["rg"]))]
    if arch["subscription"]:
        boxes.append(("구독", dict(fill=PALETTE["sub_fill"])))
    box_w = 0.55 * c.k
    cursor = x
    for text, style in boxes:
        if draw:
            c.box(cursor, y, box_w, c.line_height(6.5) + 0.06, **style)
            c.text(cursor, y + 0.03, box_w, text, 6.5, True, align=PP_ALIGN.CENTER)
        cursor += box_w + 0.06
    for kind in (kind for kind in LINKS if kind in used):
        label_w = c.width(LINKS[kind][3], 6.5) + 0.04
        if draw:
            c.path([(cursor, y + 0.09), (cursor + 0.25 * c.k, y + 0.09)], kind, 1.0)
            c.text(cursor + 0.28 * c.k, y + 0.02, label_w, LINKS[kind][3], 6.5)
        cursor += 0.32 * c.k + label_w
    if any(item.get("public") for item in items):
        pill_w = c.width("Public", 6) + 0.14
        if draw:
            c.pill(cursor, y + 0.02, "Public", PALETTE["public"], filled=True)
        cursor += pill_w + 0.08
    for flag, (name, label) in BADGES.items():
        if any(item.get(flag) for item in items):
            if draw:
                c.icon(name, cursor + 0.08, y + 0.01, 0.15 * c.k)
                c.text(cursor + 0.18 * c.k, y + 0.02, c.width(label, 6.5) + 0.04, label, 6.5)
            cursor += 0.22 * c.k + c.width(label, 6.5) + 0.08
    if any(item.get("udr") for item in items):
        if draw:
            c.icon("route-tables", cursor + 0.08, y + 0.01, 0.15 * c.k)
            c.text(cursor + 0.18 * c.k, y + 0.02, c.width("UDR", 6.5) + 0.04, "UDR", 6.5)
        cursor += 0.22 * c.k + c.width("UDR", 6.5) + 0.08
    if any(item.get("proposed") for item in items):
        text = "파란 글자=제안"
        if draw:
            c.text(cursor, y + 0.02, c.width(text, 6.5) + 0.04, text, 6.5, color=c.colors["accent"])
        cursor += c.width(text, 6.5) + 0.04
    return cursor - x


def global_item_width(c, item):
    """Advance for one Global item (icon, name, optional Public tag, gap); drawing and measuring share it."""
    badges = sum(item[flag] for flag in BADGES)
    width = 0.4 * c.k + c.width(item["name"], 7) + 0.04 + 0.25 * c.k + badges * (c.k * Layout.BADGE + 0.02)
    return width + (c.width("Public", 6) + 0.18 if item["public"] else 0)


def global_width(c, arch):
    return 0.2 + c.width("Internet · Global", 6.5) + sum(global_item_width(c, item) for item in arch["global"])


def region_items(arch, region):
    """Subnets, groups and items one region block draws (groups with `only` appear only in their regions)."""
    items = [{"kind": "vnet", "id": arch["vnet_id"]}] if arch["vnet_id"] else []
    for row in arch["rows"]:
        for subnet in row:
            items.append(subnet)
            items += [entry for entry in _walk_items(subnet["entries"]) if entry["kind"] != "stack"]
    for row in arch["groups"]:
        for group in row:
            if not group["only"] or region["id"] in group["only"]:
                items.append(group)
                items += group["items"]
    return items


def _all_items(arch):
    yield from (item for item in arch["global"] if item)
    for row in arch["rows"]:
        for subnet in row:
            yield from (item for item in _walk_items(subnet["entries"]) if item["kind"] == "item")
    for row in arch["groups"]:
        for group in row:
            yield from (item for item in group["items"] if item)


def source_texts(arch):
    """Every name the diagram shows from architecture.yaml, for the deck's wording rules."""
    yield from (region[key] for region in arch["regions"] for key in ("label", "tag") if region[key])
    if arch["subscription"]:
        yield arch["subscription"]
    yield from (item["name"] for item in _all_items(arch))
    for row in arch["rows"]:
        for subnet in row:
            yield subnet["name"]
            yield from (entry["name"] for entry in _walk_items(subnet["entries"])
                        if entry["kind"] in ("group", "cluster", "pool"))
    yield from (group["name"] for row in arch["groups"] for group in row if group["name"])
    if arch["egress"]:
        yield arch["egress"]["name"]


def icon_names(arch):
    names = {item["icon"] for item in _all_items(arch)}
    names.update(icon for flag, (icon, _) in BADGES.items() if any(item[flag] for item in _all_items(arch)))
    for row in arch["rows"]:
        for subnet in row:
            names.update(entry["icon"] for entry in _walk_items(subnet["entries"]) if entry["kind"] == "cluster")
            if subnet["udr"]:
                names.add("route-tables")
    return names


def missing_icons(arch):
    icons = Icons(arch["icons"])
    return icons.missing(icon_names(arch))


SCALE = {1: 1.35, 2: 1.15}
LANE = 0.05


def render(painter, slide, spec, box):
    """Draw the diagram inside box (EMU tuple); raises DeckError when it can't fit at the readable size."""
    arch = load(painter.base / spec["diagram"])
    wanted = spec.get("regions") or [region["id"] for region in arch["regions"]]
    regions = [region for region in arch["regions"] if region["id"] in wanted]
    unknown = sorted(set(wanted) - {region["id"] for region in regions})
    if unknown:
        raise DeckError(f"{spec['id']}.regions: 원고에 없는 리전입니다: {', '.join(unknown)}")
    x, y, w, h = (value / EMU for value in box)
    icons = Icons(arch["icons"])
    gap = 0.1
    # The legend lists only what the chosen regions draw: groups limited by `only` may be left out.
    # Several regions side by side repeat the same inside flows three times; by default they show only the flows
    # between regions (Global routes, collected paths) and leave the inside flows to a one-region slide.
    inner = spec.get("flows", "cross" if len(regions) > 1 else "all") == "all"
    visible = [region_items(arch, region) for region in regions]
    ids = [{item["id"] for item in items if item.get("id")} for items in visible]
    used = {route["type"] for route in arch["routes"] if any(route["to"] in seen for seen in ids)}
    if inner:
        used |= {link["type"] for link in arch["links"]
                 if any(link["from"] in seen and link["to"] in seen for seen in ids)}
        if any(item["kind"] == "group" and item.get("flows") for items in visible for item in items):
            used.add(FLOW)
        if arch["egress"] and any(arch["egress"]["from"] in seen for seen in ids):
            used.add("outbound")
    # Collected paths: the target's region draws its own link; other regions need it drawn too to have a path.
    drawn_regions = {region["id"] for region in regions}
    gathers = [(c, source) for c in arch["collect"] if c["region"] in drawn_regions
               for source in regions if c["from"] in ids[regions.index(source)]]
    below = [(c, source) for c, source in gathers if source["id"] != c["region"]]
    if below:
        used.add("telemetry")
    shown = list(arch["global"]) + [item for items in visible for item in items if item["kind"] in ("item", "subnet")]
    ceiling = SCALE.get(len(regions), 1.0)
    # Start from the size the region count allows and step down to the base size before giving up.
    for k in sorted({ceiling, *(step for step in (1.25, 1.15, 1.1, 1.05, 1.0) if step <= ceiling)}, reverse=True):
        canvas = Canvas(slide, spec["id"], painter.theme, icons, k)
        layout = Layout(canvas, arch, inner)
        strip_h = (0.26 * k + 0.12) if arch["global"] else 0
        # The legend sits at the right of the Global strip when both fit, otherwise on its own row above it.
        legend_w = legend(canvas, arch, used, shown, draw=False)
        inline = bool(strip_h) and global_width(canvas, arch) + legend_w + 0.25 <= w
        legend_h = 0 if inline else canvas.line_height(6.5) + 0.06 + 0.08
        lanes = sum(route["to"] in seen for route in arch["routes"] for seen in ids)  # only routes that are drawn
        top = y + legend_h + strip_h + (LANE * lanes + 0.08 if lanes else 0.06)
        outer = canvas.line_height(7.5) + 0.1 if arch["subscription"] else 0
        inset = 0.12 if outer else 0
        col_w = (w - inset - gap * (len(regions) - 1)) / len(regions)
        block_w = col_w - layout.egress_margin()
        heights = [layout.block_height(region, block_w) for region in regions]
        block_h = max(heights)
        under = LANE * len(below) + 0.06 if below else 0
        needed = (top - y) + outer + block_h + under + (0.08 if outer else 0)
        wide = max(global_width(canvas, arch) if strip_h else 0, legend_w + 0.16)
        cramped = any(layout.cramped(region, block_w) for region in regions)
        if needed <= h + 0.01 and wide <= w + 0.01 and not cramped:
            break
    else:
        raise DeckError(f"{spec['id']}: 구성도가 슬라이드 본문에 들어가지 않습니다(높이 {needed:.1f}/{h:.1f}in, "
                        f"너비 {wide:.1f}/{w:.1f}in{', 아이콘 칸 부족' if cramped else ''}). "
                        "regions로 리전을 나눠 그리거나 항목·묶음·global 항목을 줄이세요.")

    # Legend, then the Internet · Global strip
    globals_ = {}
    if not inline:
        legend(canvas, arch, used, shown, x + w - legend_w - 0.08, y)
    y += legend_h
    if strip_h:
        canvas.box(x, y, w, strip_h, fill=PALETTE["strip"])
        mid = y + strip_h / 2
        tag = "Internet · Global"
        canvas.text(x + 0.08, mid - canvas.line_height(6.5) / 2, canvas.width(tag, 6.5) + 0.04, tag, 6.5, True,
                    canvas.colors["muted"])
        cursor = x + 0.2 + canvas.width(tag, 6.5)
        for item in arch["global"]:
            width = canvas.width(item["name"], 7) + 0.04
            icon = canvas.icon(item["icon"], cursor + 0.15 * k, mid - 0.13 * k, 0.26 * k, item["name"])
            name_x = cursor + 0.32 * k
            layout.badge(icon, mid - 0.13 * k, item)
            name_x += sum(item[flag] for flag in BADGES) * (k * Layout.BADGE + 0.02)
            canvas.text(name_x, mid - canvas.line_height(7) / 2, width, item["name"], 7, True,
                        canvas.colors["accent"] if item["proposed"] else None, source=True)
            if item["public"]:
                canvas.pill(name_x + width + 0.04, mid - canvas.line_height(6) / 2 - 0.02, "Public",
                            PALETTE["public"], filled=True)
            if item.get("id"):
                globals_[item["id"]] = icon
            cursor += global_item_width(canvas, item)
        if inline:
            legend(canvas, arch, used, shown, x + w - legend_w - 0.08, mid - (canvas.line_height(6.5) + 0.06) / 2)
    if outer:
        canvas.box(x, top, w, outer + block_h + under + 0.08, fill=PALETTE["sub_fill"])
        # Inset past the first region's route edge so the incoming path doesn't cross the icon.
        canvas.icon("subscriptions", x + 0.24, top + 0.04, 0.17 * k)
        canvas.text(x + 0.38, top + 0.05, w - 0.5, arch["subscription"], 7.5, True, source=True)
    bx = x + (0.06 if outer else 0)
    region_rects = []
    for region, height in zip(regions, heights):
        rects, parents = layout.draw_block(region, bx, top + outer, block_w, block_h)
        region_rects.append((region, bx, rects, parents))
        bx += col_w + gap

    # Global routes: one separate path per region (residency routing, not load balancing). Every route and region
    # pair gets its own lane, and the path stops at the edge of the subnet holding the target, so it never runs
    # over the icons in front of it.
    lane_base = 0
    for route in arch["routes"]:
        source = globals_.get(route["from"])
        if source is None:
            continue
        sx0, sy0, sw0, sh0 = source
        center = sx0 + sw0 / 2
        targets = [(left, rects[route["to"]], parents.get(route["to"], rects[route["to"]]))
                   for _, left, rects, parents in region_rects if route["to"] in rects]
        lefts = sorted([t for t in targets if t[0] + 0.04 < center], key=lambda t: t[0])
        rights = sorted([t for t in targets if t[0] + 0.04 >= center], key=lambda t: -t[0])
        spread = min(0.12 * k, max(sw0, 0.2) / (len(targets) + 1))
        for side, group in ((-1, lefts), (1, rights)):
            for lane, (left, target, holder) in enumerate(group):
                start = center + side * spread * (len(group) - lane) * 0.5
                lane_y = y + strip_h + 0.05 + LANE * (lane_base + lane)
                edge = left + 0.035
                ty = target[1] + target[3] / 2
                canvas.path([(start, sy0 + sh0 + 0.02), (start, lane_y), (edge, lane_y), (edge, ty),
                             (holder[0] - 0.02, ty)], route["type"])
        lane_base += max(len(lefts), len(rights))

    # Collected paths: down out of each region, along a lane under the blocks, up into the one central place.
    # Arrivals spread across the target's bottom edge, in the order their sources sit left to right.
    rects_of = {region["id"]: rects for region, _, rects, _ in region_rects}
    # An item's box leaves out its name below; vertical ends use the bottom of the group holding it.
    parents_of = {region["id"]: parents for region, _, _, parents in region_rects}

    def bottom(region_id, key):
        x0, y0, w0, h0 = rects_of[region_id][key]
        holder = parents_of[region_id].get(key, (x0, y0, w0, h0))
        return holder[1] + holder[3]

    block_bottom = top + outer + block_h
    arrivals = {}
    for c, source in below:
        arrivals.setdefault((c["region"], c["to"]), []).append((c, source))
    lane = 0
    for (region_id, target_id), group in arrivals.items():
        tx, _, tw, _ = rects_of[region_id][target_id]
        target_bottom = bottom(region_id, target_id)
        group.sort(key=lambda pair: rects_of[pair[1]["id"]][pair[0]["from"]][0])
        for n, (c, source) in enumerate(group):
            sx, _, sw, _ = rects_of[source["id"]][c["from"]]
            lane_y = block_bottom + 0.04 + LANE * lane
            ex = tx + tw * (n + 1) / (len(group) + 1)
            canvas.path([(sx + sw / 2, bottom(source["id"], c["from"]) + 0.02), (sx + sw / 2, lane_y), (ex, lane_y),
                         (ex, target_bottom + 0.02)], "telemetry")
            lane += 1
    return canvas.sources


def expected_texts(base, spec, theme):
    """Text a fresh drawing of the slide shows from architecture.yaml; `pull` compares edited slides with it."""
    from pptx import Presentation

    class _Painter:
        pass

    painter = _Painter()
    painter.base, painter.theme = Path(base), theme
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    return render(painter, slide, spec, (0, 0, Emu(int(100 * EMU)), Emu(int(100 * EMU))))
