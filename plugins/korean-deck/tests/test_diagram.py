import copy
import re
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import yaml
from pptx import Presentation

from helpers import ARCHITECTURE, DeckCase, base_deck

from deckkit import build, check_pptx, model, pull

SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 18 12"><rect width="18" height="12" fill="#0078d4"/></svg>'


def diagram_slide(**extra):
    return {"id": "dgm", "kind": "diagram", "title": "리전 구성", "diagram": "architecture.yaml",
            "notes": "리전마다 같은 구성을 둡니다.", **extra}


class DiagramTest(DeckCase):
    """kind: diagram builds editable shapes with official SVG icons, and bad input stops with a deck error."""

    def deck(self, architecture, **slide):
        (self.dir / "architecture.yaml").write_text(yaml.safe_dump(architecture, allow_unicode=True), encoding="utf-8")
        return self.write(base_deck(diagram_slide(**slide)))

    def test_icon_folder_embeds_svg_and_deck_stays_clean(self):
        icons = self.dir / "아이콘 폴더" / "networking"
        icons.mkdir(parents=True)
        (icons / "10073-icon-service-Front-Door-and-CDN-Profiles.svg").write_text(SVG, encoding="utf-8")
        # A narrow icon: the transparent fallback PNG must keep the ratio within the deck check's limit.
        (icons / "03328-icon-service-Application-Gateway-Containers.svg").write_text(
            SVG.replace('viewBox="0 0 18 12"', 'viewBox="0 0 13 50"'), encoding="utf-8")
        architecture = {**copy.deepcopy(ARCHITECTURE), "icons": ["아이콘 폴더"]}
        path = self.deck(architecture)
        deck = model.load_deck(path)
        out = build.build(deck, path, self.dir / "out" / "demo.pptx")
        with zipfile.ZipFile(out) as package:
            svgs = {package.read(name) for name in package.namelist() if name.endswith(".svg")}
        self.assertEqual({b'viewBox="0 0 18 12"' in svg or b'viewBox="0 0 13 50"' in svg for svg in svgs}, {True})
        self.assertEqual(len(svgs), 2)  # both folder icons, each embedded once
        self.assertEqual([f for f in check_pptx.check(out, deck) if f.level == "error"], [])
        self.assertEqual(pull.roundtrip(out, deck), [])

    def test_diagram_overlaps_are_checked(self):
        path = self.deck(copy.deepcopy(ARCHITECTURE))
        deck = model.load_deck(path)

        def moved(mover, target_of):
            """Fresh build, move one shape onto another, return the overlap findings naming that pair."""
            out = build.build(deck, path, self.dir / "out" / "demo.pptx")
            prs = Presentation(str(out))
            slide = next(slide for slide in prs.slides if any(shape.name == "dgm:title" for shape in slide.shapes))
            shapes = list(slide.shapes)
            first = next(shape for shape in shapes if mover(shape))
            second = next(shape for shape in shapes if target_of(shape, first.name))
            first.left, first.top = second.left, second.top
            prs.save(str(out))
            pair = {first.name, second.name}
            # The finding must name exactly the moved pair: its own field and the other shape in the message.
            return [f for f in check_pptx.check(out, deck) if f.rule == "overlap" and f"dgm:{f.field}" in pair
                    and f"'{(pair - {f'dgm:{f.field}'}).pop()}'" in f.message]

        def label(shape):
            return shape.name.startswith("dgm:_diagram.t")

        def icon(shape):  # without icon files each icon is a small box with letters
            return re.fullmatch(r"dgm:_diagram\.\d+", shape.name) and shape.has_text_frame and shape.text_frame.text

        self.assertTrue(moved(label, lambda shape, _: shape.name == "dgm:title"))  # over the slide title
        self.assertTrue(moved(label, lambda shape, first: label(shape) and shape.name != first))  # label on label
        self.assertTrue(moved(icon, lambda shape, _: label(shape)))  # an icon over a label

    def test_invalid_network_or_reference_is_a_deck_error(self):
        broken = copy.deepcopy(ARCHITECTURE)
        broken["vnet"]["rows"][1][1]["size"] = 27  # AzureFirewallSubnet needs /26
        broken["vnet"]["rows"][0][1]["at"] = 9  # /22 block outside the /20 VNet
        broken["links"].append({"from": "agc", "to": "없는-id"})
        broken["vnet"]["rows"][0][1]["items"].append([])  # empty stack
        broken["vnet"]["rows"][0][1]["items"][0]["pools"][0]["items"][0]["items"].append(None)  # null item in a group
        broken["vnet"]["rows"][1][0]["at"] = 10 ** 12  # far outside; computed, not enumerated
        broken["naming"] = "{type}-{workload.foo}"
        broken["global"][0]["id"] = ["afd"]  # a list where an id belongs
        broken["links"].append({"from": ["agc"], "to": "api"})
        broken["groups"][0][0]["flows"].append([["evh"], "st"])
        broken["groups"][0][0]["only"] = [["kr"]]
        with self.assertRaises(model.DeckError) as caught:
            model.load_deck(self.deck(broken))
        text = str(caught.exception)
        for expected in ("/26", "snet-aks(/22 9번째)", "snet-pe(/24 1000000000000번째)", "없는-id", "쌓을 항목",
                         "icon, name", "naming", "global[0].id", "글자 하나씩", "flows", "only"):
            self.assertIn(expected, text)

        misplaced = copy.deepcopy(ARCHITECTURE)
        misplaced["links"].append({"from": "afd", "to": "agc"})  # Global connections belong in routes
        with self.assertRaises(model.DeckError) as caught:
            model.load_deck(self.deck(misplaced))
        self.assertIn("routes에 적으세요", str(caught.exception))

        alias = copy.deepcopy(ARCHITECTURE)
        alias["vnet"]["rows"][0][0]["size"] = 25  # icon: agc is Application Gateway for Containers, needs /24
        with self.assertRaises(model.DeckError) as caught:
            model.load_deck(self.deck(alias))
        self.assertIn("/24", str(caught.exception))

    def test_route_entry_list_shape_and_icon_name_are_checked(self):
        cases = {
            "groups: 묶음 목록": {"groups": 1},
            "첫 서브넷": {"routes": [{"from": "afd", "to": "api"}]},  # api sits in the second subnet of its row
            "영문 아이콘": {"global": [{"id": "afd", "icon": "저장소", "name": "Azure Front Door"}]},
            "true 또는 false": {"global": [{"id": "afd", "icon": "front-door", "name": "AFD", "public": "false"}]},
            "global: 항목 목록": {"global": {}},
            "IPv4": {"regions": [dict(ARCHITECTURE["regions"][0], cidr="::/20")]},
            "width: 0보다 크고": {"vnet": {"rows": [[dict(ARCHITECTURE["vnet"]["rows"][0][0], width=10 ** 400)]]},
                               "links": [], "routes": [{"from": "afd", "to": "agc"}]},
            "함께 그려지는 리전": {"groups": [[{"id": "a", "name": "A", "only": ["kr"], "items": [{"icon": "storage", "name": "S"}]},
                                       {"id": "b", "name": "B", "only": ["us"], "items": [{"icon": "storage", "name": "S"}]}]],
                            "links": [{"from": "a", "to": "b"}]},
            "highlight: true 또는 false": {"regions": [dict(ARCHITECTURE["regions"][0], highlight="false")]},
            "size(접두사 길이": {"vnet": {"rows": [[dict(ARCHITECTURE["vnet"]["rows"][0][0], at=True)]]},
                              "links": [], "routes": [{"from": "afd", "to": "agc"}]},
            "only": {"groups": [[{"name": "데이터", "only": False, "items": [{"icon": "storage", "name": "Storage"}]}]],
                     "links": [{"from": "agc", "to": "api"}], "collect": []},
            "cluster의 pools": {"vnet": {"rows": [[dict(ARCHITECTURE["vnet"]["rows"][0][1], items=[{"pool": "User"}])]]},
                               "links": [], "routes": [], "egress": None},
            "pools: 노드 풀": {"vnet": {"rows": [[dict(ARCHITECTURE["vnet"]["rows"][0][1],
                                                     items=[{"cluster": "AKS", "pools": None}])]]},
                            "links": [], "routes": [], "egress": None},
            "egress: from, name": {"egress": ["fw"]},
            "(예: aks)": {"vnet": {"rows": [[dict(ARCHITECTURE["vnet"]["rows"][0][1],
                                          items=[{"cluster": "AKS", "icon": "쿠버네티스",
                                                  "pools": [{"pool": "U", "items": [{"icon": "k8s-pod", "name": "P"}]}]}])]]},
                    "links": [], "routes": [], "egress": None, "collect": []},
            "egress.from": {"egress": {"from": "agc"}},  # first subnet of a row: the path would cross the row
            "egress.from: VNet": {"egress": {}},
            "egress.from: VNet ": {"egress": {"from": ["fw"]}},
            "모이는 곳은": {"collect": [{"from": "mon", "to": "data"}]},  # data is drawn in every region
            "collect: from, to 매핑": {"collect": {"from": "mon"}},
        }
        for expected, change in cases.items():
            with self.subTest(expected=expected), self.assertRaises(model.DeckError) as caught:
                model.load_deck(self.deck({**copy.deepcopy(ARCHITECTURE), **change}))
            self.assertIn(expected, str(caught.exception))

        # ~user that can't be resolved: Path.expanduser raises RuntimeError on macOS and Linux.
        with mock.patch.object(Path, "expanduser", side_effect=RuntimeError("no home")), \
                self.assertRaises(model.DeckError) as caught:
            model.load_deck(self.deck({**copy.deepcopy(ARCHITECTURE), "icons": ["~someone/icons"]}))
        self.assertIn("홈 폴더", str(caught.exception))

    def test_pull_reports_diagram_text_edited_in_powerpoint(self):
        path = self.deck(copy.deepcopy(ARCHITECTURE))
        deck = model.load_deck(path)
        out = build.build(deck, path, self.dir / "out" / "demo.pptx")
        prs = Presentation(str(out))
        self.assertEqual(pull.roundtrip(out, deck, self.dir), [])
        texts = [shape for slide in prs.slides for shape in slide.shapes if shape.has_text_frame]
        next(shape for shape in texts if shape.text_frame.text == "Event Hubs").text_frame.paragraphs[0].runs[0].text = \
            "Event Hubs Premium"
        deleted = next(shape for shape in texts if shape.text_frame.text == "Storage")
        deleted._element.getparent().remove(deleted._element)
        prs.save(str(out))
        changes = [(c.kind, c.before, c.after) for c in pull.diff(out, deck, self.dir) if c.field.startswith("diagram")]
        self.assertIn(("changed", "Event Hubs", "Event Hubs Premium"), changes)
        self.assertIn(("removed", "Storage", ""), changes)

        # Swapping two labels keeps the same set of words; numbered comparison still reports both.
        prs = Presentation(str(out))
        texts = [shape for slide in prs.slides for shape in slide.shapes if shape.has_text_frame]
        query = next(shape for shape in texts if shape.text_frame.text == "Query")
        consumer = next(shape for shape in texts if shape.text_frame.text == "Consumer")
        query.text_frame.paragraphs[0].runs[0].text, consumer.text_frame.paragraphs[0].runs[0].text = "Consumer", "Query"
        prs.save(str(out))
        changes = [(c.before, c.after) for c in pull.diff(out, deck, self.dir) if c.kind == "changed"]
        self.assertIn(("Query", "Consumer"), changes)
        self.assertIn(("Consumer", "Query"), changes)

        # A diagram label copied from another slide keeps that slide's id and doesn't stand in for this slide's text.
        prs = Presentation(str(out))
        slide = next(slide for slide in prs.slides if any(shape.name.startswith("dgm:_diagram.t") for shape in slide.shapes))
        stray = slide.shapes.add_textbox(0, 0, 914400, 228600)
        stray.name, stray.text_frame.text = "other:_diagram.t1", "복사된 글자"
        prs.save(str(out))
        diagram_changes = [(c.kind, c.before, c.after) for c in pull.diff(out, deck, self.dir)
                           if c.field.startswith("diagram")]
        self.assertNotIn("복사된 글자", [after for _, _, after in diagram_changes])
        for kept in (("changed", "Event Hubs", "Event Hubs Premium"), ("removed", "Storage", ""),
                     ("changed", "Query", "Consumer"), ("changed", "Consumer", "Query")):
            self.assertIn(kept, diagram_changes)

    def test_pull_treats_an_earlier_copy_as_added(self):
        path = self.deck(copy.deepcopy(ARCHITECTURE))
        deck = model.load_deck(path)
        out = build.build(deck, path, self.dir / "out" / "demo.pptx")
        prs = Presentation(str(out))
        slide = next(slide for slide in prs.slides if any(shape.name.startswith("dgm:_diagram.t") for shape in slide.shapes))
        original = next(shape for shape in slide.shapes if shape.has_text_frame and shape.text_frame.text == "Event Hubs")
        copy_ = copy.deepcopy(original._element)
        original._element.addprevious(copy_)  # the copy comes first in shape order, as after a paste and reorder
        copy_.xpath(".//a:t")[0].text = "Event Hubs 복사"
        prs.save(str(out))
        changes = [(c.kind, c.before, c.after) for c in pull.diff(out, deck, self.dir) if c.field.startswith("diagram")]
        self.assertEqual(changes, [("added", "", "Event Hubs 복사")])

        copy_.xpath(".//a:t")[0].text = ""  # an emptied copy adds no text
        prs.save(str(out))
        self.assertEqual([c for c in pull.diff(out, deck, self.dir) if c.field.startswith("diagram")], [])

    def test_global_private_endpoint_gets_its_badge(self):
        architecture = copy.deepcopy(ARCHITECTURE)
        architecture["global"].append({"id": "dns", "icon": "dns", "name": "Azure DNS", "pe": True})
        architecture["vnet"]["rows"][1][1]["items"][0]["pe"] = True  # single-item subnet: name moves past the badge
        path = self.deck(architecture)
        deck = model.load_deck(path)
        out = build.build(deck, path, self.dir / "out" / "demo.pptx")
        self.assertEqual([f for f in check_pptx.check(out, deck) if f.level == "error"], [])
        # Without icon files every icon is a letter box; the PE badge reads "PE".
        texts = [shape.text_frame.text for slide in Presentation(str(out)).slides for shape in slide.shapes
                 if shape.has_text_frame]
        with_badge = copy.deepcopy(architecture)
        with_badge["global"][-1]["pe"] = False
        path = self.deck(with_badge)
        plain = build.build(model.load_deck(path), path, self.dir / "out" / "plain.pptx")
        plain_texts = [shape.text_frame.text for slide in Presentation(str(plain)).slides for shape in slide.shapes
                       if shape.has_text_frame]
        self.assertEqual(texts.count("PE"), plain_texts.count("PE") + 1)

    def test_inside_flows_build_cleanly_and_bad_flows_is_a_deck_error(self):
        # Several regions draw only flows between them by default; `all` adds links, egress and the bracket.
        path = self.deck(copy.deepcopy(ARCHITECTURE), flows="all")
        deck = model.load_deck(path)
        out = build.build(deck, path, self.dir / "out" / "demo.pptx")
        self.assertEqual([f for f in check_pptx.check(out, deck) if f.level == "error"], [])
        with self.assertRaises(model.DeckError) as caught:
            model.load_deck(self.deck(copy.deepcopy(ARCHITECTURE), flows="some"))
        self.assertIn("flows", str(caught.exception))

    def test_legend_is_drawn_without_global_strip(self):
        architecture = copy.deepcopy(ARCHITECTURE)
        architecture.pop("global")
        architecture.pop("routes")
        path = self.deck(architecture)
        out = build.build(model.load_deck(path), path, self.dir / "out" / "demo.pptx")
        texts = {shape.text_frame.text for slide in Presentation(str(out)).slides for shape in slide.shapes
                 if shape.has_text_frame}
        self.assertTrue({"VNet", "Subnet", "RG", "Public", "PE"} <= texts)

    def test_diagram_too_big_for_the_slide_is_a_deck_error(self):
        crowded = copy.deepcopy(ARCHITECTURE)
        crowded["groups"] = [[{"name": f"묶음 {n}", "items": [{"icon": "storage", "name": "Storage"}]}]
                             for n in range(8)] + crowded["groups"]
        path = self.deck(crowded)
        deck = model.load_deck(path)  # valid input; only the drawing is too tall
        with self.assertRaises(model.DeckError) as caught:
            build.build(deck, path, self.dir / "out" / "demo.pptx")
        self.assertIn("들어가지 않습니다", str(caught.exception))

        wide = copy.deepcopy(ARCHITECTURE)
        wide["groups"][0][0]["items"] += [{"icon": "storage", "name": f"S{n}"} for n in range(20)]
        path = self.deck(wide)
        with self.assertRaises(model.DeckError) as caught:
            build.build(model.load_deck(path), path, self.dir / "out" / "demo.pptx")
        self.assertIn("아이콘 칸", str(caught.exception))

        # Badges need room too: PE icons in one group get wider slots or the build stops, never overlap.
        badges = copy.deepcopy(ARCHITECTURE)
        badges["groups"][0][0]["items"] += [{"icon": "storage", "name": f"S{n}", "pe": True} for n in range(6)]
        badges["vnet"]["rows"][0][1]["items"][0]["pools"][0]["items"][0]["items"] = [
            {"icon": "k8s-service", "name": f"Q{n}", "pe": True} for n in range(4)]
        path = self.deck(badges)
        deck = model.load_deck(path)
        try:
            out = build.build(deck, path, self.dir / "out" / "badges.pptx")
        except model.DeckError as error:
            self.assertIn("아이콘 칸", str(error))
        else:
            self.assertEqual([f for f in check_pptx.check(out, deck) if f.level == "error"], [])

if __name__ == "__main__":
    unittest.main()
