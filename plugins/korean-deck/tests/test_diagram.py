import copy
import unittest
import zipfile

import yaml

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
        architecture = {**copy.deepcopy(ARCHITECTURE), "icons": ["아이콘 폴더"]}
        path = self.deck(architecture)
        deck = model.load_deck(path)
        out = build.build(deck, path, self.dir / "out" / "demo.pptx")
        with zipfile.ZipFile(out) as package:
            self.assertTrue(any(name.endswith(".svg") for name in package.namelist()))
        self.assertEqual([f for f in check_pptx.check(out, deck) if f.level == "error"], [])
        self.assertEqual(pull.roundtrip(out, deck), [])

    def test_invalid_network_or_reference_is_a_deck_error(self):
        broken = copy.deepcopy(ARCHITECTURE)
        broken["vnet"]["rows"][1][0]["size"] = 27  # AzureFirewallSubnet needs /26
        broken["vnet"]["rows"][0][1]["at"] = 9  # /22 block outside the /20 VNet
        broken["links"].append({"from": "agc", "to": "없는-id"})
        with self.assertRaises(model.DeckError) as caught:
            model.load_deck(self.deck(broken))
        text = str(caught.exception)
        for expected in ("/26", "범위 밖", "없는-id"):
            self.assertIn(expected, text)

    def test_diagram_too_big_for_the_slide_is_a_deck_error(self):
        crowded = copy.deepcopy(ARCHITECTURE)
        crowded["groups"] += [[{"name": f"묶음 {n}", "items": [{"icon": "storage", "name": "Storage"}]}] for n in range(8)]
        path = self.deck(crowded)
        deck = model.load_deck(path)  # valid input; only the drawing is too tall
        with self.assertRaises(model.DeckError) as caught:
            build.build(deck, path, self.dir / "out" / "demo.pptx")
        self.assertIn("들어가지 않습니다", str(caught.exception))

if __name__ == "__main__":
    unittest.main()
