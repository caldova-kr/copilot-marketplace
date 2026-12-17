import unittest

from helpers import DeckCase, base_deck, points, write_png

from deckkit import check_source, model, rules, theme


class SourceCheckTest(DeckCase):
    def findings(self, deck):
        path = self.write(deck)
        loaded = model.load_deck(path)
        return {(f.level, f.rule, f.slide_id) for f in check_source.check(loaded, rules.load_rules(path, loaded), path.parent)}

    def finding_list(self, deck):
        path = self.write(deck)
        loaded = model.load_deck(path)
        return [(f.level, f.rule, f.slide_id) for f in check_source.check(loaded, rules.load_rules(path, loaded), path.parent)]

    def test_style_rules_are_guidance(self):
        deck = base_deck(points("s01", "왜 Container Apps인가?", ["**Scale to Zero** 지원", "대상: 경영진"],
                                notes="이 장에서는 구조를 봅니다."), sections=["개념"])
        found = self.findings(deck)
        propose = self.findings(base_deck(points("s01", "운영", ["함께 살펴보자", "사용자 · 관리자"])))
        self.assertIn(("warn", "body-sentence", "s01"), propose)
        self.assertEqual(sum(1 for f in self.finding_list(base_deck(points("s01", "운영", ["함께 살펴보자", "사용자 · 관리자"])))
                             if f[1] == "body-sentence"), 1)
        predicates_alone = self.findings(base_deck(points("s01", "운영", ["좋다", "어렵다", "크다", "람다", "아젠다", "바다"])))
        self.assertIn(("warn", "body-sentence", "s01"), predicates_alone)
        flagged = [f for f in self.finding_list(base_deck(points("s01", "운영", ["좋다", "어렵다", "크다", "람다", "아젠다", "바다"])))
                   if f[1] == "body-sentence"]
        self.assertEqual(len(flagged), 3)
        renamed = self.findings(base_deck(points("s01", "Azure AD B2C"), points("s02", "Azure AD Connect"),
                                        points("s03", "Azure AD 인증"), points("s04", "Azure Active Directory Domain Services")))
        self.assertNotIn(("warn", "outdated-name", "s01"), renamed)
        self.assertIn(("warn", "outdated-name", "s03"), renamed)
        self.assertIn(("warn", "outdated-connect", "s02"), renamed)
        self.assertIn(("warn", "outdated-domain-services", "s04"), renamed)
        self.assertLessEqual({("warn", "title-sentence", "s01"), ("warn", "markdown", "s01"),
                              ("warn", "meta-audience", "s01"), ("warn", "notes-progress", "s01")}, found)
        audience = self.findings(base_deck(points("s01", "목표: 비용 절감")))
        self.assertIn(("warn", "meta-audience", "s01"), audience)
        predicates = self.findings(base_deck(points("s01", "성능이 좋다"), points("s02", "Container Apps가 빠르다"),
                                             points("s03", "AWS 람다 비교")))
        self.assertLessEqual({("warn", "title-sentence", "s01"), ("warn", "title-sentence", "s02")}, predicates)
        self.assertNotIn(("warn", "title-sentence", "s03"), predicates)
        abstract = self.findings(base_deck(points("s01", "Kafka 프로토콜 차이"), points("s02", "Kafka와 Event Hubs 동작 비교")))
        self.assertIn(("warn", "title-abstract", "s01"), abstract)
        self.assertNotIn(("warn", "title-abstract", "s02"), abstract)
        named = self.findings(base_deck(points("s01", "Kafka와 Event Hubs의 동작 차이")))
        self.assertNotIn(("warn", "title-abstract", "s01"), named)
        lengths = self.findings(base_deck(points("s01", "Azure Managed Redis 클러스터링 정책"),
                                          points("s02", "클러스터링 정책과 클라이언트 연결 방식과 인증 설정 비교")))
        self.assertNotIn(("warn", "title-length", "s01"), lengths)
        self.assertIn(("warn", "title-length", "s02"), lengths)
        aspects = self.findings(base_deck(points("s01", "성능·비용 관점의 차이")))
        self.assertIn(("warn", "title-abstract", "s01"), aspects)
        glossary = [{"preferred": "인공지능", "variants": ["AI"]}]
        raid = self.findings(base_deck(points("s01", "RAID 구성"), points("s02", "AI 기능"), points("s03", "AI2 · AI_client"),
                                       points("s04", "AI를 활용"), glossary=glossary))
        self.assertEqual({sid for _, rule, sid in raid if rule == "glossary"}, {"s02", "s04"})
        english = self.findings(base_deck(points("s01", "배포 일정", notes="Deployment is scheduled tomorrow. 한"),
                                          points("s02", "설정", notes="metadata.max.age.ms를 180000으로 설정합니다.")))
        self.assertIn(("warn", "notes-korean", "s01"), english)
        self.assertNotIn(("warn", "notes-korean", "s02"), english)
        blank = self.findings(base_deck(points("s01", "주요 기능", notes="   ")))
        self.assertIn(("warn", "notes-missing", "s01"), blank)
        names = self.findings(base_deck(points("s01", "오프셋 저장", ["__consumer_offsets 토픽"])))
        self.assertNotIn("markdown", {rule for _, rule, _ in names})
        negated = self.findings(base_deck(points("s01", "비공식 기준", ["unofficial reference 목록"])))
        self.assertNotIn("meta-official", {rule for _, rule, _ in negated})
        for case in (found, propose, renamed, predicates_alone, audience, predicates, abstract, named, lengths, aspects, raid, english, blank, names, negated):
            self.assertEqual({f for f in case if f[0] == "error"}, set())

    def test_broken_images_unknown_sources_and_internal_material_are_errors(self):
        write_png(self.dir / "assets" / "ok.png", 40, 20)
        (self.dir / "assets" / "arch.svg").write_text("<svg/>", encoding="utf-8")
        sources = {"eng": {"title": "Event Hubs 운영 가이드", "url": "https://eng.ms/docs/example"},
                   "port": {"title": "운영 가이드", "url": "https://eng.ms:443/docs?x=1"},
                   "sub": {"title": "서비스 문서", "url": "https://Docs.Eng.MS#top"},
                   "dot": {"title": "운영 문서", "url": "https://eng.ms./docs"}}
        deck = base_deck(
            {"id": "i1", "kind": "image", "title": "구성도", "image": "assets/arch.svg", "own": True, "notes": "구성도입니다."},
            {"id": "i2", "kind": "image", "title": "흐름도", "image": "assets/none.png", "sources": ["unknown"], "notes": "흐름입니다."},
            {"id": "i3", "kind": "image", "title": "정상 이미지", "image": "assets/ok.png", "own": True, "notes": "정상 이미지입니다."},
            points("s01", "운영 기준", sources=["eng"]), points("s02", "운영 절차", sources=["port"]),
            points("s03", "서비스 구성", sources=["sub"]), points("s04", "운영 문서", sources=["dot"]), sources=sources)
        errors = {(rule, sid) for level, rule, sid in self.findings(deck) if level == "error"}
        self.assertEqual(errors, {("image-format", "i1"), ("image-missing", "i2"), ("source-unknown", "i2"),
                                  ("internal-source", "s01"), ("internal-source", "s02"), ("internal-source", "s03"),
                                  ("internal-source", "s04")})
        deck["sharing"] = "internal"
        self.assertNotIn("internal-source", {rule for _, rule, _ in self.findings(deck)})

    def test_malformed_decks_fail_and_windows_line_endings_load(self):
        for index, deck in enumerate([
            base_deck(points("s01", "개요"), points("s01", "구성")),
            base_deck({"id": "s01", "kind": "poster", "title": "개요"}),
            base_deck({"id": "s01", "kind": "cards", "title": "구성", "cards": [{"title": "하나"}]}),
            base_deck(points("s 01", "개요")),
            base_deck(points("s01\n", "개요")),
            base_deck(id="../../existing"),
            base_deck(language=[]),
            base_deck(sources=""),
            base_deck(glossary=False),
            base_deck(sources={"x": {"title": ["foo"]}}),
            base_deck(sources={"x": {"title": "문서"}}),
            base_deck(sources={"x": {"title": "운영 문서", "url": "eng.ms/docs/example"}}),
            base_deck(sources={"x": {"title": "운영 문서", "url": "https://example.com 잘못된값"}}),
            base_deck(sources={"x": {"title": "운영 문서", "url": "https://example.com:not-a-port/docs"}}),
            base_deck(points("s01", "개요", items=[])),
            base_deck(points("s01", "개요", subtitle="보조 설명")),
            base_deck(template="t.pptx", layouts={"compare": "  "}),
        ]):
            with self.subTest(index), self.assertRaises(model.DeckError):
                model.load_deck(self.write(deck))
        for bad_theme in ([], {"font": ""}, {"font": False}):
            with self.subTest(theme=bad_theme), self.assertRaises(model.DeckError):
                theme.resolve(model.load_deck(self.write(base_deck(theme=bad_theme))))
        (self.dir / "bad-scope.yaml").write_text("rules:\n  - {id: x, pattern: x, scope: 1}\n", encoding="utf-8")
        (self.dir / "shadow.yaml").write_text("rules:\n  - {id: internal-source, pattern: foo, level: warn}\n", encoding="utf-8")
        (self.dir / "bad-glossary.yaml").write_text("glossary: [Kubernetes]\n", encoding="utf-8")
        (self.dir / "bad-pattern.yaml").write_text("rules:\n  - {id: x, pattern: [foo, bar]}\n", encoding="utf-8")
        (self.dir / "bad-terms.yaml").write_text("term_sets: [Kubernetes]\n", encoding="utf-8")
        for style in (["missing.yaml"], ["bad-scope.yaml"], ["shadow.yaml"], ["bad-glossary.yaml"], ["bad-terms.yaml"],
                      ["bad-pattern.yaml"]):
            with self.subTest(style=style), self.assertRaises(model.DeckError):
                path = self.write(base_deck(style=style))
                rules.load_rules(path, model.load_deck(path))
        # YAML reads an unquoted `off` as false; the documented form must still turn a check off.
        (self.dir / "quiet.yaml").write_text("rules:\n  - {id: notes-paragraphs, level: off}\n", encoding="utf-8")
        quiet = self.write(base_deck(points("s01", "보안", notes="보안 점검 항목입니다. " * 30), style=["quiet.yaml"]))
        self.assertNotIn("notes-paragraphs", {f.rule for f in check_source.check(
            model.load_deck(quiet), rules.load_rules(quiet, model.load_deck(quiet)), quiet.parent)})
        missing_style = self.write(base_deck(style=["missing.yaml"]))
        with self.assertRaises(model.DeckError):
            rules.load_rules(missing_style, model.load_deck(missing_style))
        uneven = {"id": "t1", "kind": "table", "title": "티어 범위", "notes": "범위입니다.",
                  "table": {"header": ["티어", "범위"], "rows": [["Memory", "12GB", "1,920GB"]]}}
        with self.assertRaisesRegex(model.DeckError, "따옴표"):
            model.load_deck(self.write(base_deck(uneven)))
        (self.dir / "latin1.yaml").write_bytes("id: demo\ntitle: caf\xe9\n".encode("latin-1"))
        with self.assertRaisesRegex(model.DeckError, "UTF-8"):
            model.load_deck(self.dir / "latin1.yaml")
        (self.dir / "loop.yaml").write_text("id: demo\ntitle: 데모\nsources: &s\n  self: *s\nslides: []\n", encoding="utf-8")
        with self.assertRaises(model.DeckError):
            model.load_deck(self.dir / "loop.yaml")
        crlf = self.write(base_deck(points("s01", "주요 기능")), newline="\r\n")
        self.assertEqual(model.load_deck(crlf)["slides"][0]["title"], "주요 기능")


    def test_thin_section_counts_only_its_own_slides(self):
        divider = {"id": "sec", "kind": "section", "title": "개념", "notes": "개념 부분입니다."}
        deck = base_deck(divider, points("s01", "구성 요소", section="개념"), points("s02", "배포 흐름", section="배포"),
                         sections=["개념", "배포"])
        self.assertIn(("warn", "section-thin", "sec"), self.findings(deck))
        closing = {"id": "closing", "kind": "cover", "title": "Q&A", "notes": "질문을 받습니다."}
        deck = base_deck(divider, points("s01", "구성 요소", section="개념"), closing, sections=["개념"])
        self.assertIn(("warn", "section-thin", "sec"), self.findings(deck))


if __name__ == "__main__":
    unittest.main()
