import unittest
import zipfile
from pathlib import PurePosixPath

from pptx import Presentation
from pptx.util import Inches

from helpers import DeckCase, all_kinds_deck

from deckkit import build, model, shapes

THEME = {
    "font": "Malgun Gothic",
    "sizes": {"title": 28, "body": 16, "caption": 11},
    "colors": {"text": "1F2937", "muted": "6B7280", "accent": "0078D4"},
}
NS = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


def runs(slide):
    for shape in slide.shapes:
        frames = []
        if shape.has_text_frame:
            frames.append(shape.text_frame)
        if shape.has_table:
            frames.extend(cell.text_frame for row in shape.table.rows for cell in row.cells)
        for frame in frames:
            for paragraph in frame.paragraphs:
                yield from (run for run in paragraph.runs if run.text.strip())


class BuildTest(DeckCase):
    def build(self, deck, template=None):
        path = self.write(deck)
        loaded = model.load_deck(path)
        out = self.dir / "out" / "결과 덱.pptx"
        build.build(loaded, path, out)
        return loaded, Presentation(str(out)), out

    def test_every_field_is_a_named_editable_shape_with_notes(self):
        deck, prs, _ = self.build(all_kinds_deck(self.dir))
        self.assertEqual(len(prs.slides), 10)
        for spec, slide in zip(deck["slides"], prs.slides):
            found = {field: text for sid, field, text in shapes.read_fields(slide) if sid == spec["id"]}
            with self.subTest(slide=spec["id"]):
                self.assertEqual(found, dict(model.text_fields(spec)))
                self.assertEqual(slide.notes_slide.notes_text_frame.text, spec["notes"])

    def test_one_font_three_sizes_three_colors(self):
        deck, prs, _ = self.build(all_kinds_deck(self.dir, theme=THEME))
        sizes = {s * 12700 for s in THEME["sizes"].values()}
        colors = set(THEME["colors"].values())
        used_sizes = set()
        for index, slide in enumerate(prs.slides):
            for run in runs(slide):
                with self.subTest(slide=index, text=run.text):
                    self.assertEqual(run.font.name, THEME["font"])
                    self.assertIn(run.font.size, sizes)
                    self.assertIn(str(run.font.color.rgb), colors)
                    ea = run._r.find(f"{NS}rPr/{NS}ea")
                    self.assertEqual(ea.get("typeface"), THEME["font"])
                    used_sizes.add(run.font.size)
            with self.subTest(slide=index, part="all colors"):
                used = {node.get("val") for node in slide._element.iter(f"{NS}srgbClr")}
                self.assertLessEqual(used, colors)
        self.assertLessEqual(len(used_sizes), 3)

    def test_presets_stay_within_palette_and_pass_checks(self):
        from deckkit import check_pptx, theme
        for preset in theme.presets():
            with self.subTest(preset=preset):
                deck, prs, out = self.build(all_kinds_deck(self.dir, preset=preset))
                resolved = theme.resolve(deck)
                allowed = set(resolved["colors"].values()) | {resolved["background"]}
                for slide in prs.slides:
                    self.assertLessEqual({node.get("val") for node in slide._element.iter(f"{NS}srgbClr")}, allowed)
                self.assertEqual([f for f in check_pptx.check(out, deck) if f.level == "error"], [])

    def test_dark_cover_uses_background_color_for_text(self):
        from deckkit import theme
        deck, prs, _ = self.build(all_kinds_deck(self.dir, preset="executive"))
        resolved = theme.resolve(deck)
        cover = prs.slides[0]
        self.assertEqual(str(cover.background.fill.fore_color.rgb), resolved["colors"]["text"])
        title = next(shape for shape in cover.shapes if shape.name == "cover:title")
        self.assertEqual(str(title.text_frame.paragraphs[0].runs[0].font.color.rgb), resolved["background"])

    def test_theme_overrides_preset_and_unknown_preset_fails(self):
        deck, prs, _ = self.build(all_kinds_deck(self.dir, preset="report", theme={"font": "Arial"}))
        self.assertEqual({run.font.name for run in runs(prs.slides[2])}, {"Arial"})
        with self.assertRaises(model.DeckError):
            self.build(all_kinds_deck(self.dir, preset="mckinsey"))

    def test_rejects_theme_beyond_contract(self):
        for theme in ({"fonts": {"heading": "A", "body": "B"}},
                      {"sizes": {"title": 28, "heading": 18, "body": 14, "caption": 10}},
                      {"colors": {"text": "111111", "muted": "222222", "accent": "333333", "inverse": "FFFFFF"}}):
            with self.subTest(theme=theme), self.assertRaises(model.DeckError):
                self.build(all_kinds_deck(self.dir, theme=theme))

    def test_references_collected_on_last_slide(self):
        deck, prs, _ = self.build(all_kinds_deck(self.dir))
        last = prs.slides[-1]
        title = next(shape for shape in last.shapes if shape.name == "_references:title")
        self.assertEqual(title.text_frame.text, "참고 문서")
        listing = next(shape for shape in last.shapes if shape.name == "_references:list")
        self.assertIn("Azure Container Apps 개요", listing.text_frame.text)
        self.assertIn("https://learn.microsoft.com/ko-kr/azure/container-apps/overview", listing.text_frame.text)
        self.assertEqual(listing.text_frame.text.count("Azure Container Apps 개요"), 1)
        self.assertNotIn("hlinkClick", __import__("lxml.etree", fromlist=["tostring"]).tostring(listing._element).decode())
        for slide in prs.slides:
            self.assertFalse([shape.name for shape in slide.shapes if shape.name.endswith(":_sources")])

    def test_closing_cover_stays_last_after_references(self):
        deck = all_kinds_deck(self.dir)
        deck["slides"].append({"id": "closing", "kind": "cover", "title": "Q&A", "notes": "질문을 받겠습니다."})
        _, prs, _ = self.build(deck)
        names = [{shape.name.split(":")[0] for shape in slide.shapes if ":" in shape.name} for slide in prs.slides]
        self.assertIn("_references", names[-2])
        self.assertIn("closing", names[-1])

    def test_no_references_slide_without_sources(self):
        deck = all_kinds_deck(self.dir)
        for spec in deck["slides"]:
            spec.pop("sources", None)
            if spec["kind"] == "image":
                spec["own"] = True
        _, prs, _ = self.build(deck)
        self.assertEqual(len(prs.slides), 9)

    def test_page_numbers_are_slide_number_fields(self):
        _, prs, _ = self.build(all_kinds_deck(self.dir))
        for index, slide in enumerate(prs.slides):
            pages = [shape for shape in slide.shapes if shape.name.endswith(":_page")]
            with self.subTest(slide=index):
                if index == 0:
                    self.assertEqual(pages, [])
                else:
                    fields = list(pages[0]._element.iter(f"{NS}fld"))
                    self.assertEqual([field.get("type") for field in fields], ["slidenum"])

    def test_image_keeps_aspect_ratio(self):
        deck, prs, _ = self.build(all_kinds_deck(self.dir))
        picture = next(shape for shape in prs.slides[6].shapes if shape.name == "img:image")
        self.assertAlmostEqual(picture.width / picture.height, 2.0, delta=0.02)

    def test_shapes_stay_on_slide(self):
        _, prs, _ = self.build(all_kinds_deck(self.dir))
        for index, slide in enumerate(prs.slides):
            for shape in slide.shapes:
                with self.subTest(slide=index, shape=shape.name):
                    self.assertGreaterEqual(shape.left, 0)
                    self.assertGreaterEqual(shape.top, 0)
                    self.assertLessEqual(shape.left + shape.width, prs.slide_width)
                    self.assertLessEqual(shape.top + shape.height, prs.slide_height)

    def test_template_layouts_fonts_and_cleanup(self):
        template = Presentation()
        template.slides.add_slide(template.slide_layouts[1]).shapes.title.text = "템플릿 예시"
        template_path = self.dir / "회사 템플릿.pptx"
        template.save(str(template_path))
        deck, prs, _ = self.build(all_kinds_deck(self.dir, template="회사 템플릿.pptx"))
        self.assertEqual(len(prs.slides), 10)
        self.assertEqual(prs.slide_width, template.slide_width)
        self.assertEqual(prs.slides[0].slide_layout.name, "Title Slide")
        self.assertEqual(prs.slides[2].slide_layout.name, "Title Only")
        for index, slide in enumerate(prs.slides):
            for placeholder in slide.placeholders:
                with self.subTest(slide=index, placeholder=placeholder.name):
                    self.assertTrue(placeholder.text_frame.text.strip())
            self.assertEqual({run.font.name for run in runs(slide)}, {"Calibri"})

    def test_dark_section_title_on_template_uses_background_color(self):
        from deckkit import theme
        Presentation().save(str(self.dir / "template.pptx"))
        deck, prs, _ = self.build(all_kinds_deck(self.dir, template="template.pptx", preset="architecture"))
        title = next(shape for shape in prs.slides[1].shapes if shape.name == "sec:title")
        self.assertEqual(str(title.text_frame.paragraphs[0].runs[0].font.color.rgb), theme.resolve(deck)["background"])

    def test_template_layouts_chosen_by_structure_not_name(self):
        from pptx.enum.shapes import PP_PLACEHOLDER
        template = Presentation()
        for layout, name in zip(template.slide_layouts, ["제목 슬라이드", "제목 및 내용", "구역 머리글", "콘텐츠 2개",
                                                         "비교", "제목만", "빈 화면"]):
            layout.name = name
        template.save(str(self.dir / "korean.pptx"))
        _, prs, _ = self.build(all_kinds_deck(self.dir, template="korean.pptx"))
        self.assertEqual(prs.slides[0].slide_layout.name, "제목 슬라이드")
        content = prs.slides[2]
        self.assertEqual(content.slide_layout.name, "제목만")
        title = next(ph for ph in content.placeholders if ph.placeholder_format.type == PP_PLACEHOLDER.TITLE)
        self.assertLess(title.top, Inches(1.5))

    def test_template_sections_do_not_point_at_removed_slides(self):
        template = Presentation()
        for _ in range(3):
            template.slides.add_slide(template.slide_layouts[5])
        section = (
            '<p:extLst xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
            '<p:ext uri="{521415D9-36F7-43E2-AB2F-B90AF26B5E84}">'
            '<p14:sectionLst xmlns:p14="http://schemas.microsoft.com/office/powerpoint/2010/main">'
            '<p14:section name="Sample" id="{11111111-2222-3333-4444-555555555555}"><p14:sldIdLst>'
            '<p14:sldId id="256"/><p14:sldId id="257"/><p14:sldId id="258"/></p14:sldIdLst></p14:section>'
            '</p14:sectionLst></p:ext></p:extLst>')
        from lxml import etree
        template.part._element.append(etree.fromstring(section))
        template.save(str(self.dir / "sections.pptx"))
        _, _, out = self.build(all_kinds_deck(self.dir, template="sections.pptx"))
        with zipfile.ZipFile(out) as package:
            self.assertNotIn("sectionLst", package.read("ppt/presentation.xml").decode("utf-8"))

    def test_template_drops_unused_placeholders(self):
        Presentation().save(str(self.dir / "template.pptx"))
        deck = all_kinds_deck(self.dir, template="template.pptx")
        deck["slides"][0].pop("subtitle")
        _, prs, _ = self.build(deck)
        cover = prs.slides[0]
        self.assertEqual([ph.name for ph in cover.placeholders], ["cover:title"])

    def test_package_relationships_resolve(self):
        _, _, out = self.build(all_kinds_deck(self.dir))
        with zipfile.ZipFile(out) as package:
            names = set(package.namelist())
            self.assertIn("[Content_Types].xml", names)
            for name in names:
                if not name.endswith(".rels"):
                    continue
                folder = PurePosixPath(name).parent.parent
                xml = package.read(name).decode("utf-8")
                for target, mode in __import__("re").findall(r'Target="([^"]+)"(?: TargetMode="(\w+)")?', xml):
                    if mode == "External":
                        continue
                    resolved = PurePosixPath(target.lstrip("/")) if target.startswith("/") else folder / target
                    parts = []
                    for part in resolved.parts:
                        if part == "..":
                            parts.pop()
                        elif part != ".":
                            parts.append(part)
                    with self.subTest(rels=name, target=target):
                        self.assertIn("/".join(parts), names)

    def test_default_slide_size_is_widescreen(self):
        _, prs, _ = self.build(all_kinds_deck(self.dir))
        self.assertEqual((prs.slide_width, prs.slide_height), (Inches(13.333), Inches(7.5)))


if __name__ == "__main__":
    unittest.main()
