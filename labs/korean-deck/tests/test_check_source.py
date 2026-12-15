import unittest

import yaml

from helpers import DeckCase, base_deck, points, write_png

from deckkit import check_source, model, rules


class SourceCheckTest(DeckCase):
    def findings(self, deck):
        path = self.write(deck)
        loaded = model.load_deck(path)
        return check_source.check(loaded, rules.load_rules(path, loaded), path.parent)

    def hits(self, deck, rule):
        return [(f.level, f.slide_id, f.field) for f in self.findings(deck) if f.rule == rule]

    def test_flags_sentence_and_question_titles(self):
        for title in ("Container Apps를 사용하는 이유입니다", "왜 쿠버네티스인가?", "왜 Container Apps가 필요할까요",
                      "운영은 Azure에 맡긴다"):
            with self.subTest(title=title):
                self.assertEqual(self.hits(base_deck(points("s01", title)), "title-sentence"), [("error", "s01", "title")])

    def test_allows_noun_titles(self):
        for title in ("Container Apps 개요", "모니터링 대상", "API 키", "인증과 인가", "AWS 람다 비교", "기술 요약",
                      "필요 권한", "자동 확장됨", "인증·인가", "인증/인가", "교육 참가자", "평가자", "후보자", "어젠다",
                      "아젠다", "레이다"):
            with self.subTest(title=title):
                found = self.findings(base_deck(points("s01", title)))
                self.assertEqual([f for f in found if f.level == "error"], [])

    def test_flags_title_tails(self):
        for title in ("기대 효과: 생산성과 품질", "검증 → 디스패치", "핵심 개념 — Revision"):
            with self.subTest(title=title):
                self.assertEqual(self.hits(base_deck(points("s01", title)), "title-tail"), [("error", "s01", "title")])

    def test_long_titles_warn(self):
        deck = base_deck(points("s01", "Azure Container Apps 서비스 구성과 배포 방식 전체 정리"), points("s02", "Container Apps 개요"))
        self.assertEqual(self.hits(deck, "title-length"), [("warn", "s01", "title")])

    def test_section_dividers_need_enough_slides(self):
        deck = base_deck(
            {"id": "sec1", "kind": "section", "title": "개념", "notes": "개념입니다."},
            points("s01", "구성 요소"),
            {"id": "sec2", "kind": "section", "title": "배포", "notes": "배포입니다."},
            points("s02", "배포 흐름"), points("s03", "배포 명령"),
        )
        self.assertEqual(self.hits(deck, "section-thin"), [("warn", "sec1", "title")])

    def test_section_labels_follow_declared_contents(self):
        def deck(*sections, declared=("개념", "배포")):
            slides = [points(f"s{index}", f"주제 {index}", section=name) if name else points(f"s{index}", f"주제 {index}")
                      for index, name in enumerate(sections, start=1)]
            return base_deck(*slides, sections=list(declared)) if declared else base_deck(*slides)

        def found(d):
            return {(f.rule, f.level, f.slide_id) for f in self.findings(d) if f.rule.startswith("section-")}

        self.assertEqual(found(deck("개념", "개념", "배포", "배포")), set())
        self.assertEqual(found(deck("개념", "운영")), {("section-unknown", "error", "s2")})
        self.assertEqual(found(deck("배포", "개념")), {("section-order", "error", "s2")})
        self.assertEqual(found(deck("개념", "배포", "개념", declared=None)), {("section-order", "error", "s3")})
        self.assertEqual(found(deck("개념", None, "배포")), {("section-missing", "warn", "s2")})

    def test_section_divider_matches_following_labels(self):
        deck = base_deck(
            {"id": "sec1", "kind": "section", "title": "핵심 개념", "notes": "개념입니다."},
            points("s01", "구성 요소", section="개념"), points("s02", "트리거", section="개념"),
            sections=["개념"],
        )
        self.assertIn(("section-mismatch", "sec1"), {(f.rule, f.slide_id) for f in self.findings(deck)})

    def test_internal_sources_only_in_internal_decks(self):
        sources = {"eng": {"title": "Event Hubs 운영 가이드", "url": "https://eng.ms/docs/example"}}
        slide = points("s01", "운영 기준", sources=["eng"])
        external = {(f.rule, f.level, f.slide_id) for f in self.findings(base_deck(slide, sources=sources))}
        self.assertIn(("internal-source", "error", "s01"), external)
        internal = {f.rule for f in self.findings(base_deck(slide, sources=sources, sharing="internal"))}
        self.assertNotIn("internal-source", internal)
        with self.assertRaises(model.DeckError):
            model.load_deck(self.write(base_deck(slide, sources=sources, sharing="public")))

    def test_flags_sentence_body_but_allows_terms(self):
        items = [{"term": "자동 확장", "text": "트래픽에 따라 자동으로 확장된다."},
                 "컨테이너는 이제 배포의 표준 단위입니다.",
                 {"term": "Event Hubs", "text": "at-least-once · 파티션 키 user_id"},
                 "KEDA 기반 · Scale to Zero"]
        self.assertEqual(self.hits(base_deck(points("s01", "자동 확장", items)), "body-sentence"),
                         [("error", "s01", "items.0.text"), ("error", "s01", "items.1")])

    def test_english_slides_skip_korean_sentence_rules(self):
        deck = base_deck(points("s01", "Capability Is Not Reliability", ["Models invoke executable tools"]),
                         language={"slides": "en", "notes": "ko"})
        self.assertEqual([f for f in self.findings(deck) if f.level == "error"], [])

    def test_subtitle_only_on_cover(self):
        cover = {"id": "cover", "kind": "cover", "title": "Azure Container Apps", "subtitle": "개발자 교육",
                 "notes": "오늘은 Container Apps를 다룹니다."}
        deck = base_deck(cover, points("s02", "주요 기능", subtitle="서버리스 컨테이너"))
        self.assertEqual(self.hits(deck, "subtitle"), [("error", "s02", "subtitle")])

    def test_flags_meta_expressions_and_audience_labels(self):
        deck = base_deck(points("s01", "공식 기준", ["원본 → Azure Container Apps 문서", "대상: 경영진, 개발 리더"]))
        found = {(f.rule, f.field) for f in self.findings(deck) if f.level == "error"}
        self.assertIn(("meta-official", "title"), found)
        self.assertIn(("meta-original", "items.0"), found)
        self.assertIn(("meta-audience", "items.1"), found)

    def test_flags_markdown_in_visible_text(self):
        deck = base_deck(points("s01", "자동 확장", ["**Scale to Zero** 지원"]))
        self.assertEqual(self.hits(deck, "markdown"), [("error", "s01", "items.0")])

    def test_notes_rules(self):
        deck = base_deck(
            points("s01", "개요", notes="[핵심 메시지] 이 장에서는 Container Apps의 **구조**를 봅니다."),
            points("s02", "구성", notes="Environment는 여러 앱을 묶는 경계입니다. 다음 내용으로 넘어갑니다."),
            points("s03", "확장", notes="Environment는 여러 앱을 묶는 경계입니다. KEDA가 확장을 담당합니다."),
            points("s04", "요금", notes="Consumption plan uses per-second billing."),
        )
        found = {(f.rule, f.slide_id) for f in self.findings(deck) if f.level == "error"}
        self.assertTrue({("notes-label", "s01"), ("notes-progress", "s01"), ("markdown", "s01"),
                         ("notes-repeat", "s03"), ("notes-korean", "s04")} <= found)
        self.assertNotIn(("notes-repeat", "s02"), found)

    def test_single_long_notes_paragraph_warns(self):
        deck = base_deck(points("s01", "개요", notes="Container Apps는 서버리스 컨테이너 플랫폼입니다. " * 12))
        self.assertEqual(self.hits(deck, "notes-paragraphs"), [("warn", "s01", "notes")])

    def test_mixed_terms_warn_and_glossary_prefers(self):
        deck = base_deck(points("s01", "Kubernetes 개요", ["쿠버네티스 API 숨김", "관리 ID(Managed Identity) 사용"]),
                         points("s02", "AI Gateway(APIM)", ["APIM 게이트웨이 정책"]),
                         glossary=[{"preferred": "AI Gateway(APIM)", "variants": ["APIM 게이트웨이"]}])
        found = {(f.rule, f.slide_id, f.field) for f in self.findings(deck)}
        self.assertIn(("term-mix", "s01", "items.0"), found)
        self.assertIn(("glossary", "s02", "items.0"), found)
        self.assertNotIn(("term-mix", "s01", "items.1"), found)

    def test_sources_and_images(self):
        write_png(self.dir / "assets" / "ok.png", 40, 20)
        (self.dir / "assets" / "arch.svg").write_text("<svg/>", encoding="utf-8")
        deck = base_deck(
            {"id": "i1", "kind": "image", "title": "아키텍처", "image": "assets/ok.png", "sources": ["aca"], "notes": "구성도입니다."},
            {"id": "i2", "kind": "image", "title": "구성도", "image": "assets/arch.svg", "own": True, "notes": "구성도입니다."},
            {"id": "i3", "kind": "image", "title": "흐름도", "image": "assets/none.png", "sources": ["unknown"], "notes": "흐름입니다."},
            {"id": "i4", "kind": "image", "title": "배포", "image": "assets/ok.png", "notes": "배포 흐름입니다."},
        )
        found = {(f.rule, f.slide_id) for f in self.findings(deck) if f.level == "error"}
        self.assertEqual(found, {("image-format", "i2"), ("image-missing", "i3"), ("source-unknown", "i3"), ("image-source", "i4")})

    def test_rejects_malformed_decks(self):
        cases = {
            "duplicate": base_deck(points("s01", "개요"), points("s01", "구성")),
            "kind": base_deck({"id": "s01", "kind": "poster", "title": "개요"}),
            "cards": base_deck({"id": "s01", "kind": "cards", "title": "구성", "cards": [{"title": "하나"}]}),
            "id": base_deck(points("s 01", "개요")),
        }
        for name, deck in cases.items():
            with self.subTest(name), self.assertRaises(model.DeckError):
                model.load_deck(self.write(deck))
        (self.dir / "broken.yaml").write_text("slides: [", encoding="utf-8")
        with self.assertRaises(model.DeckError):
            model.load_deck(self.dir / "broken.yaml")

    def test_style_files_override_and_extend_rules(self):
        (self.dir / "team.yaml").write_text(yaml.safe_dump({"rules": [
            {"id": "team-hygiene", "pattern": "위생", "scope": "body", "level": "error", "suggest": "점검"},
            {"id": "notes-paragraphs", "level": "off"},
        ]}, allow_unicode=True), encoding="utf-8")
        (self.dir / "style.yaml").write_text(yaml.safe_dump({"rules": [
            {"id": "team-hygiene", "pattern": "위생", "scope": "body", "level": "warn", "suggest": "점검"},
        ]}, allow_unicode=True), encoding="utf-8")
        deck = base_deck(points("s01", "보안", ["이미지 위생"], notes="보안 점검 항목입니다. " * 30), style=["team.yaml"])
        found = {(f.rule, f.level) for f in self.findings(deck)}
        self.assertIn(("team-hygiene", "warn"), found)
        self.assertNotIn("notes-paragraphs", {rule for rule, _ in found})

    def test_missing_style_file_is_deck_error(self):
        path = self.write(base_deck(style=["missing.yaml"]))
        with self.assertRaises(model.DeckError):
            rules.load_rules(path, model.load_deck(path))

    def test_loads_crlf_deck(self):
        path = self.write(base_deck(points("s01", "주요 기능")), newline="\r\n")
        self.assertEqual(model.load_deck(path)["slides"][0]["title"], "주요 기능")


if __name__ == "__main__":
    unittest.main()
