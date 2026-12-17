import copy
import unittest
from pathlib import Path
from unittest import mock
import zipfile

from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE_TYPE, PP_PLACEHOLDER
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.oxml.ns import qn
from pptx.util import Inches

from helpers import DeckCase, all_kinds_deck

from deckkit import build, check_pptx, model, shapes, theme

NS = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
SECTIONS = (
    '<p:extLst xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
    '<p:ext uri="{521415D9-36F7-43E2-AB2F-B90AF26B5E84}">'
    '<p14:sectionLst xmlns:p14="http://schemas.microsoft.com/office/powerpoint/2010/main">'
    '<p14:section name="Sample" id="{11111111-2222-3333-4444-555555555555}"><p14:sldIdLst>'
    '<p14:sldId id="256"/></p14:sldIdLst></p14:section></p14:sectionLst></p:ext></p:extLst>')


class BuildTest(DeckCase):
    def build(self, deck):
        path = self.write(deck)
        loaded = model.load_deck(path)
        out = self.dir / "out" / "결과 덱.pptx"
        build.build(loaded, path, out)
        return loaded, Presentation(str(out)), out

    def assert_clean(self, deck, out):
        self.assertEqual([(f.rule, f.slide_id, f.field) for f in check_pptx.check(out, deck) if f.level == "error"], [])

    def test_every_preset_builds_an_editable_deck_with_korean_fonts(self):
        for preset in theme.presets():
            with self.subTest(preset=preset):
                deck, prs, out = self.build(all_kinds_deck(self.dir, preset=preset))
                resolved = theme.resolve(deck)
                font = resolved["font"]
                # Small labels and numbers use muted and accent on the background and on white panels.
                for name in ("muted", "accent"):
                    for ground in (resolved["background"], "FFFFFF"):
                        self.assertGreaterEqual(build._contrast(resolved["colors"][name], ground), 4.5, (name, ground))
                pair = next(slide for slide in prs.slides if any(item.name == "pair:image.0" for item in slide.shapes))
                self.assertIn("pair:image.1", {item.name for item in pair.shapes})
                # Card text sits on a tinted fill; check it against the blended color it actually shows on.
                card = next(item for item in prs.slides[3].shapes if item.name == "crd:_card.0")
                text = next(item for item in prs.slides[3].shapes if item.name == "crd:cards.0.text")
                fill = card._element.spPr.find(qn("a:solidFill")).find(qn("a:srgbClr"))
                alpha = fill.find(qn("a:alpha"))
                shown = build._blend(fill.get("val"), resolved["background"], int(alpha.get("val")) / 100000 if alpha is not None else 1)
                ink = str(text.text_frame.paragraphs[0].runs[0].font.color.rgb)
                self.assertGreaterEqual(build._contrast(ink, shown), 4.5)
                for spec, slide in zip(deck["slides"], prs.slides):
                    found = {field: text for sid, field, text in shapes.read_fields(slide) if sid == spec["id"]}
                    self.assertEqual(found, dict(model.text_fields(spec)))
                    self.assertEqual(slide.notes_slide.notes_text_frame.text, spec["notes"])
                for slide in prs.slides:
                    for run in slide._element.iter(f"{NS}r"):
                        self.assertEqual(run.find(f"{NS}rPr/{NS}ea").get("typeface"), font)
                self.assert_clean(deck, out)

    def test_real_world_template(self):
        template = Presentation()
        template.slide_width, template.slide_height = Inches(13.333), Inches(7.5)
        for layout, name in zip(template.slide_layouts, ["제목 슬라이드", "제목 및 내용", "구역 머리글", "콘텐츠 2개",
                                                         "비교", "제목만", "빈 화면"]):
            layout.name = name
        template.slides.add_slide(template.slide_layouts[5]).shapes.title.text = "템플릿 예시"
        # Event templates: the cover layout has a plain title + body, and an artwork-only walk-in layout comes first.
        for placeholder, kind in zip(template.slide_layouts[0].placeholders, ("title", "body")):
            placeholder._element.ph.set("type", kind)
        layout_ids = template.slide_master.slide_layouts._sldLayoutIdLst
        walk_in = layout_ids[6]
        layout_ids.remove(walk_in)
        layout_ids.insert(0, walk_in)
        template.part._element.append(etree.fromstring(SECTIONS))
        # Only the notes body is missing; the slide image placeholder stays.
        for placeholder in list(template.notes_master.placeholders):
            if placeholder.placeholder_format.type == PP_PLACEHOLDER.BODY:
                body_id = placeholder.shape_id
                placeholder._element.getparent().remove(placeholder._element)
        decoration = copy.deepcopy(next(iter(template.notes_master.placeholders))._element)
        decoration.nvSpPr.nvPr.remove(decoration.nvSpPr.nvPr.ph)
        decoration.nvSpPr.cNvPr.set("id", str(body_id))
        template.notes_master.shapes._spTree.append(decoration)
        # The cover layout carries its own background (a stock photo in real templates).
        cover_layout = template.slide_layouts[1]
        cover_layout.background.fill.solid()
        cover_layout.background.fill.fore_color.rgb = RGBColor(0x12, 0x34, 0x56)
        template.save(str(self.dir / "base.pptx"))
        with zipfile.ZipFile(self.dir / "base.pptx") as src, zipfile.ZipFile(self.dir / "회사 템플릿.potx", "w") as dst:
            for item in src.infolist():
                data = src.read(item.filename)
                if item.filename == "[Content_Types].xml":
                    data = data.replace(b"presentation.main+xml", b"template.main+xml")
                dst.writestr(item, data)

        deck, prs, out = self.build(all_kinds_deck(self.dir, template="회사 템플릿.potx", preset="architecture"))
        self.assertEqual(prs.slides[0].slide_layout.name, "제목 슬라이드")
        self.assertEqual({ph.name for ph in prs.slides[0].placeholders}, {"cover:title", "cover:subtitle"})
        self.assertEqual(prs.slides[2].slide_layout.name, "제목만")
        self.assertEqual(prs.slides[2].notes_slide.notes_text_frame.text, deck["slides"][2]["notes"])
        self.assertIsNone(prs.slides[0]._element.cSld.bg)
        notes_master = prs.notes_master
        kinds = [ph.placeholder_format.type for ph in notes_master.placeholders]
        self.assertEqual(kinds.count(PP_PLACEHOLDER.SLIDE_IMAGE), 1)
        ids = [node.get("id") for node in notes_master._element.iter(qn("p:cNvPr"))]
        self.assertEqual(len(ids), len(set(ids)))
        with zipfile.ZipFile(out) as package:
            self.assertNotIn("sectionLst", package.read("ppt/presentation.xml").decode("utf-8"))
            self.assertIn(b"presentation.main+xml", package.read("[Content_Types].xml"))
        self.assert_clean(deck, out)

    def test_dark_session_panels_stay_readable(self):
        deck, prs, out = self.build(all_kinds_deck(self.dir, preset="session",
                                                   theme={"colors": {"text": "FFFFFF"}, "background": "000000"}))
        def text_color(frame):
            return str(frame.paragraphs[0].runs[0].font.color.rgb)

        card = next(item for item in prs.slides[3].shapes if item.name == "crd:_card.0")
        title = next(item for item in prs.slides[3].shapes if item.name == "crd:cards.0.title")
        self.assertGreaterEqual(build._contrast(str(card.fill.fore_color.rgb), text_color(title.text_frame)), 4.5)
        table = next(item for item in prs.slides[7].shapes if item.name == "tbl:table").table
        for row in range(1, len(table.rows)):
            cell = table.cell(row, 0)
            background = str(cell.fill.fore_color.rgb) if cell.fill.type == 1 else "000000"
            self.assertGreaterEqual(build._contrast(background, text_color(cell.text_frame)), 4.5)

    def test_references_split_by_space(self):
        Presentation().save(str(self.dir / "small.pptx"))
        sources = {f"s{n}": {"title": f"Azure Container Apps 네트워킹과 보안 구성 안내 문서 {n}",
                             "url": f"https://learn.microsoft.com/ko-kr/azure/container-apps/networking-and-security-{n}"}
                   for n in range(23)}
        deck = all_kinds_deck(self.dir, template="small.pptx", sources={**all_kinds_deck(self.dir)["sources"], **sources})
        deck["slides"][2]["sources"] = list(sources)
        deck, prs, out = self.build(deck)
        self.assert_clean(deck, out)
        links = {run.hyperlink.address for slide in prs.slides for item in slide.shapes
                 if item.name.startswith("_references:") for p in item.text_frame.paragraphs for run in p.runs}
        self.assertIn("https://learn.microsoft.com/ko-kr/azure/container-apps/networking-and-security-3", links)

    def test_references_fit_one_slide_before_splitting(self):
        sources = {f"s{n}": {"title": f"Azure Container Apps 문서 {n}",
                             "url": f"https://learn.microsoft.com/ko-kr/azure/container-apps/page-{n}"} for n in range(23)}
        deck = all_kinds_deck(self.dir, sources={**all_kinds_deck(self.dir)["sources"], **sources})
        deck["slides"][2]["sources"] = list(sources)
        deck, prs, out = self.build(deck)
        pages = [slide for slide in prs.slides if any(item.name.startswith("_references:") for item in slide.shapes)]
        self.assertEqual(len(pages), 1)
        self.assert_clean(deck, out)

    def test_layout_map_uses_template_placeholders(self):
        template = Presentation()
        template.slide_width, template.slide_height = Inches(13.333), Inches(7.5)
        template.save(str(self.dir / "base.pptx"))
        deck = all_kinds_deck(self.dir, template="base.pptx",
                              layouts={"compare": "Two Content", "image": "Picture with Caption"})
        deck, prs, out = self.build(deck)
        compare = next(slide for slide in prs.slides if slide.slide_layout.name == "Two Content")
        layout_boxes = sorted(ph.left for ph in compare.slide_layout.placeholders
                              if ph.placeholder_format.type == PP_PLACEHOLDER.OBJECT)
        titles = sorted(item.left for item in compare.shapes if item.name.startswith("cmp:columns.") and item.name.endswith(".title"))
        self.assertEqual(titles, layout_boxes)
        image = next(slide for slide in prs.slides if slide.slide_layout.name == "Picture with Caption")
        frame = next(ph for ph in image.slide_layout.placeholders if ph.placeholder_format.type == PP_PLACEHOLDER.PICTURE)
        picture = next(item for item in image.shapes if item.name == "img:image")
        self.assertGreaterEqual(picture.left, frame.left)
        self.assertLessEqual(picture.left + picture.width, frame.left + frame.width + 1)
        self.assertEqual(len([item for item in image.shapes if item.name.startswith("img:items.")]), 2)
        self.assert_clean(deck, out)
        cover = prs.slides[0].shapes.title
        # A template cover keeps its layout's text color (e.g. white on a stock photo).
        self.assertTrue(all(run.font.color.type is None for p in cover.text_frame.paragraphs for run in p.runs))
        with self.assertRaisesRegex(model.DeckError, "Two Column"):
            self.build(all_kinds_deck(self.dir, template="base.pptx", layouts={"compare": "Two Column"}))

    def test_highlights_box_parts_of_the_image(self):
        deck = all_kinds_deck(self.dir)
        img = next(slide for slide in deck["slides"] if slide["id"] == "img")
        pair = next(slide for slide in deck["slides"] if slide["id"] == "pair")
        img["highlights"] = [{"box": [0.1, 0.2, 0.5, 0.3]}]
        pair["highlights"] = [{"image": 1, "box": [0, 0, 1, 0.5]}]
        deck, prs, out = self.build(deck)
        self.assert_clean(deck, out)
        for sid, picture_name, (x, y, w, h) in (("img", "img:image", (0.1, 0.2, 0.5, 0.3)),
                                                ("pair", "pair:image.1", (0, 0, 1, 0.5))):
            slide = next(s for s in prs.slides if any(item.name == picture_name for item in s.shapes))
            picture = next(item for item in slide.shapes if item.name == picture_name)
            box = next(item for item in slide.shapes if item.name == f"{sid}:_highlight.0")
            self.assertAlmostEqual(box.left, picture.left + picture.width * x, delta=2)
            self.assertAlmostEqual(box.top, picture.top + picture.height * y, delta=2)
            self.assertAlmostEqual(box.width, picture.width * w, delta=2)
            self.assertAlmostEqual(box.height, picture.height * h, delta=2)
            self.assertFalse(box.has_text_frame and box.text_frame.text)
        # Underlines sit on the bottom edge of their box; numbered labels sit on the top-left corner.
        marked = all_kinds_deck(self.dir)
        next(slide for slide in marked["slides"] if slide["id"] == "img")["highlights"] = [
            {"box": [0.1, 0.2, 0.5, 0.1], "style": "underline", "label": "1"},
            {"box": [0.1, 0.5, 0.5, 0.3], "label": "2"}]
        marked, prs, out = self.build(marked)
        self.assert_clean(marked, out)
        slide = next(s for s in prs.slides if any(item.name == "img:image" for item in s.shapes))
        picture = next(item for item in slide.shapes if item.name == "img:image")
        line = next(item for item in slide.shapes if item.name == "img:_highlight.0")
        self.assertEqual(line.shape_type, MSO_SHAPE_TYPE.LINE)
        self.assertAlmostEqual(line.begin_y, picture.top + picture.height * 0.3, delta=2)
        self.assertAlmostEqual(line.end_x - line.begin_x, picture.width * 0.5, delta=2)
        labels = [item for item in slide.shapes if item.name.startswith("img:_highlight.") and item.name.endswith(".label")]
        self.assertEqual([item.text_frame.text for item in labels], ["1", "2"])
        box = next(item for item in slide.shapes if item.name == "img:_highlight.1")
        # Badges sit in the margin left of the image, level with their mark, never over the image.
        self.assertLessEqual(labels[1].left + labels[1].width, picture.left)
        self.assertEqual(labels[1].top, box.top)
        for bad in ([{"box": [0.5, 0, 0.6, 0.1]}], [{"box": [0, 0, 1]}], [{"image": 1, "box": [0, 0, 1, 1]}],
                    [{"box": [0, 0, 0.1, 0.1]}] * 4, [{"box": [0, 0, 0.1, 0.1], "style": "circle"}],
                    [{"box": [0, 0, 0.1, 0.1], "label": "1234"}]):
            broken = all_kinds_deck(self.dir)
            next(slide for slide in broken["slides"] if slide["id"] == "img")["highlights"] = bad
            with self.subTest(bad=bad), self.assertRaises(model.DeckError):
                model.load_deck(self.write(broken))

    def test_unwritable_output_folder_is_a_deck_error(self):
        path = self.write(all_kinds_deck(self.dir))
        deck = model.load_deck(path)
        with mock.patch.object(Path, "mkdir", side_effect=PermissionError("denied")), \
                self.assertRaisesRegex(model.DeckError, "저장할 수 없습니다"):
            build.build(deck, path, self.dir / "새 폴더" / "out.pptx")

    def test_short_references_in_one_column_stay_clean(self):
        sources = {f"s{n}": {"title": f"문서 {n}", "url": f"https://learn.microsoft.com/azure/page-{n}"} for n in range(9)}
        deck = all_kinds_deck(self.dir, sources={**all_kinds_deck(self.dir)["sources"], **sources})
        deck["slides"][2]["sources"] = list(sources)
        deck, prs, out = self.build(deck)
        self.assert_clean(deck, out)

    def test_template_theme_colors_in_other_notations(self):
        template = Presentation()
        template.slide_width, template.slide_height = Inches(13.333), Inches(7.5)
        theme_part = template.slide_master.part.part_related_by(RT.THEME)
        xml = theme_part.blob.decode("utf-8")
        start = xml.index("<a:accent1>")
        end = xml.index("</a:accent1>") + len("</a:accent1>")
        xml = xml[:start] + '<a:accent1><a:scrgbClr r="0" g="21586" b="100000"/></a:accent1>' + xml[end:]
        theme_part._blob = xml.encode("utf-8")
        template.save(str(self.dir / "scrgb.pptx"))
        reloaded = Presentation(str(self.dir / "scrgb.pptx"))
        self.assertEqual(theme.template_colors(reloaded)["accent"], "0080FF")
        # Extended-gamut channels outside 0~100% are clamped to the 8-bit range.
        wide = etree.fromstring('<a:scrgbClr xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
                                'r="-5000" g="0" b="120000"/>')
        self.assertEqual(theme._color_hex(wide), "0000FF")
        # Korean decks take the theme's Hangul font, not its Latin one.
        self.assertEqual(theme.template_font(reloaded), "맑은 고딕")
        xml = xml.replace('<a:accent1><a:scrgbClr r="0" g="21586" b="100000"/></a:accent1>',
                          '<a:accent1><a:prstClr val="blue"/></a:accent1>')
        theme_part._blob = xml.encode("utf-8")
        template.save(str(self.dir / "preset.pptx"))
        unreadable = {"template": "preset.pptx", "preset": "fluent"}
        with self.assertRaises(model.DeckError):
            theme.resolve(unreadable, Presentation(str(self.dir / "preset.pptx")))
        explicit = {**unreadable, "theme": {"colors": {"text": "111111", "muted": "555555", "accent": "0078D4"},
                                            "background": "FFFFFF"}}
        self.assertEqual(theme.resolve(explicit, Presentation(str(self.dir / "preset.pptx")))["colors"]["accent"], "0078D4")

    def test_dark_template_text_stays_readable(self):
        template = Presentation()
        template.slide_width, template.slide_height = Inches(13.333), Inches(7.5)
        clr_map = template.slide_master._element.find(
            "{http://schemas.openxmlformats.org/presentationml/2006/main}clrMap")
        clr_map.set("bg1", "dk1"), clr_map.set("tx1", "lt1"), clr_map.set("bg2", "dk2"), clr_map.set("tx2", "lt2")
        template.save(str(self.dir / "dark.pptx"))
        deck, prs, out = self.build(all_kinds_deck(self.dir, template="dark.pptx"))
        title = next(item for item in prs.slides[2].shapes if item.name == "pts:title")
        self.assertEqual(str(title.text_frame.paragraphs[0].runs[0].font.color.rgb), "FFFFFF")
        self.assert_clean(deck, out)
        # The template's own backgrounds (e.g. a cover photo) stay visible unless the deck sets one.
        self.assertTrue(all(slide.follow_master_background for slide in prs.slides))

    def test_explicit_background_overrides_template(self):
        template = Presentation()
        template.slide_width, template.slide_height = Inches(13.333), Inches(7.5)
        template.save(str(self.dir / "base.pptx"))
        deck, prs, out = self.build(all_kinds_deck(self.dir, template="base.pptx", theme={"background": "FFFFFF"}))
        content = prs.slides[2]
        self.assertFalse(content.follow_master_background)
        self.assertEqual(str(content.background.fill.fore_color.rgb), "FFFFFF")
        self.assertTrue(prs.slides[0].follow_master_background)


if __name__ == "__main__":
    unittest.main()
