import unittest

from helpers import DeckCase, base_deck, points, write_png

from deckkit import check_source, model, rules


class SourceCheckTest(DeckCase):
    def findings(self, deck):
        path = self.write(deck)
        loaded = model.load_deck(path)
        return {(f.level, f.rule, f.slide_id) for f in check_source.check(loaded, rules.load_rules(path, loaded), path.parent)}

    def test_style_rules_are_guidance(self):
        deck = base_deck(points("s01", "왜 Container Apps인가?", ["**Scale to Zero** 지원", "대상: 경영진"],
                                notes="이 장에서는 구조를 봅니다."), sections=["개념"])
        found = self.findings(deck)
        self.assertEqual({f for f in found if f[0] == "error"}, set())
        self.assertLessEqual({("warn", "title-sentence", "s01"), ("warn", "markdown", "s01"),
                              ("warn", "meta-audience", "s01"), ("warn", "notes-progress", "s01")}, found)

    def test_broken_images_unknown_sources_and_internal_material_are_errors(self):
        write_png(self.dir / "assets" / "ok.png", 40, 20)
        (self.dir / "assets" / "arch.svg").write_text("<svg/>", encoding="utf-8")
        sources = {"eng": {"title": "Event Hubs 운영 가이드", "url": "https://eng.ms/docs/example"}}
        deck = base_deck(
            {"id": "i1", "kind": "image", "title": "구성도", "image": "assets/arch.svg", "own": True, "notes": "구성도입니다."},
            {"id": "i2", "kind": "image", "title": "흐름도", "image": "assets/none.png", "sources": ["unknown"], "notes": "흐름입니다."},
            points("s01", "운영 기준", sources=["eng"]), sources=sources)
        errors = {(rule, sid) for level, rule, sid in self.findings(deck) if level == "error"}
        self.assertEqual(errors, {("image-format", "i1"), ("image-missing", "i2"), ("source-unknown", "i2"),
                                  ("internal-source", "s01")})
        deck["sharing"] = "internal"
        self.assertNotIn("internal-source", {rule for _, rule, _ in self.findings(deck)})

    def test_malformed_decks_fail_and_windows_line_endings_load(self):
        for index, deck in enumerate([
            base_deck(points("s01", "개요"), points("s01", "구성")),
            base_deck({"id": "s01", "kind": "poster", "title": "개요"}),
            base_deck({"id": "s01", "kind": "cards", "title": "구성", "cards": [{"title": "하나"}]}),
            base_deck(points("s 01", "개요")),
        ]):
            with self.subTest(index), self.assertRaises(model.DeckError):
                model.load_deck(self.write(deck))
        missing_style = self.write(base_deck(style=["missing.yaml"]))
        with self.assertRaises(model.DeckError):
            rules.load_rules(missing_style, model.load_deck(missing_style))
        crlf = self.write(base_deck(points("s01", "주요 기능")), newline="\r\n")
        self.assertEqual(model.load_deck(crlf)["slides"][0]["title"], "주요 기능")


if __name__ == "__main__":
    unittest.main()
