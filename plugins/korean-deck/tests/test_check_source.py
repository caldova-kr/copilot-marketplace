import unittest

from helpers import DeckCase, base_deck, points, write_png

from deckkit import check_source, model, rules, theme


class SourceCheckTest(DeckCase):
    def findings(self, deck):
        path = self.write(deck)
        loaded = model.load_deck(path)
        return {(f.level, f.rule, f.slide_id) for f in check_source.check(loaded, rules.load_rules(path, loaded), path.parent)}

    def test_broken_images_unknown_sources_and_internal_material_are_errors(self):
        (self.dir / "assets").mkdir()
        (self.dir / "assets" / "arch.svg").write_text("<svg/>", encoding="utf-8")
        write_png(self.dir / "assets" / "ok.png", 40, 20)
        (self.dir / "assets" / "html.png").write_text("<html>404</html>", encoding="utf-8")
        sources = {"eng": {"title": "Event Hubs 운영 가이드", "url": "https://eng.ms/docs/example"}}
        deck = base_deck(
            {"id": "i1", "kind": "image", "title": "구성도", "image": "assets/arch.svg", "own": True, "notes": "구성도입니다."},
            {"id": "i2", "kind": "image", "title": "흐름도", "image": "assets/none.png", "sources": ["unknown"], "notes": "흐름입니다."},
            {"id": "i3", "kind": "image", "title": "정상 이미지", "image": "assets/ok.png", "own": True, "notes": "정상입니다."},
            {"id": "i4", "kind": "image", "title": "받다 만 이미지", "image": "assets/html.png", "own": True, "notes": "깨진 파일입니다."},
            points("s01", "운영 기준", sources=["eng"]), sources=sources)
        errors = {(rule, sid) for level, rule, sid in self.findings(deck) if level == "error"}
        self.assertEqual(errors, {("image-format", "i1"), ("image-missing", "i2"), ("source-unknown", "i2"),
                                  ("image-format", "i4"), ("internal-source", "s01")})

    def test_malformed_input_is_a_deck_error_not_a_crash(self):
        for index, deck in enumerate([
            base_deck(points("s01", "개요"), points("s01", "구성")),
            base_deck({"id": "s01", "kind": "poster", "title": "개요"}),
            base_deck({"id": "s01", "kind": "cards", "title": "구성", "cards": [{"title": "하나"}]}),
            base_deck(id="../../existing"),
            base_deck(sources={"x": {"title": "운영 문서", "url": "eng.ms/docs/example"}}),
            base_deck(points("s01", "개요", subtitle="보조 설명")),
            base_deck({"id": "t1", "kind": "table", "title": "티어", "notes": "범위입니다.",
                       "table": {"header": ["티어", "범위"], "rows": [["Memory", "12GB", "1,920GB"]]}}),
            base_deck({"id": "i1", "kind": "image", "title": "구성도", "image": "a.png", "notes": "구성도입니다.",
                       "highlights": [{"box": [0.5, 0, 0.6, 0.1]}]}),
        ]):
            with self.subTest(index), self.assertRaises(model.DeckError):
                model.load_deck(self.write(deck))
        with self.assertRaises(model.DeckError):
            theme.resolve(model.load_deck(self.write(base_deck(theme=[]))))
        for name, data in (("latin1.yaml", "id: demo\ntitle: caf\xe9\n".encode("latin-1")),
                           ("loop.yaml", "id: demo\ntitle: 데모\nsources: &s\n  self: *s\nslides: []\n".encode("utf-8"))):
            (self.dir / name).write_bytes(data)
            with self.subTest(name), self.assertRaises(model.DeckError):
                model.load_deck(self.dir / name)
        with self.assertRaises(model.DeckError):
            path = self.write(base_deck(style=["missing.yaml"]))
            rules.load_rules(path, model.load_deck(path))
        crlf = self.write(base_deck(points("s01", "주요 기능")), newline="\r\n")
        self.assertEqual(model.load_deck(crlf)["slides"][0]["title"], "주요 기능")


if __name__ == "__main__":
    unittest.main()
