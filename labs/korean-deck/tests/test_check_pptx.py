import unittest

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.dml import MSO_THEME_COLOR
from pptx.enum.shapes import MSO_SHAPE, PP_PLACEHOLDER
from pptx.enum.text import MSO_AUTO_SIZE
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.opc.package import Part
from pptx.opc.packuri import PackURI
from pptx.oxml.ns import qn
from pptx.parts.slide import SlideLayoutPart, SlideMasterPart
from pptx.util import Inches, Pt

from helpers import DeckCase, all_kinds_deck, base_deck, points, write_png

from deckkit import build, check_pptx, model


def shape(slide, name):
    return next(item for item in slide.shapes if item.name == name)



def set_accent(master, accent):
    theme = master.part.part_related_by(RT.THEME)
    xml = theme.blob.decode("utf-8")
    start, end = xml.index("<a:accent1>"), xml.index("</a:accent1>") + len("</a:accent1>")
    theme._blob = (xml[:start] + f'<a:accent1><a:srgbClr val="{accent}"/></a:accent1>' + xml[end:]).encode("utf-8")


def add_master(prs, accent):
    """A second slide master (with copied layouts) whose theme has its own accent1."""
    source = prs.slide_masters[0].part
    package = prs.part.package
    theme_source = source.part_related_by(RT.THEME)
    theme = Part(PackURI("/ppt/theme/theme9.xml"), theme_source.content_type, package, theme_source.blob)
    master = SlideMasterPart.load(PackURI("/ppt/slideMasters/slideMaster9.xml"), source.content_type, package, source.blob)
    layouts = master._element.find(qn("p:sldLayoutIdLst"))
    for child in list(layouts):
        layouts.remove(child)
    master.relate_to(theme, RT.THEME)
    for number, original in enumerate((rel.target_part for rel in source.rels.values() if rel.reltype == RT.SLIDE_LAYOUT), 1):
        layout = SlideLayoutPart.load(PackURI(f"/ppt/slideLayouts/slideLayout9{number}.xml"), original.content_type,
                                      package, original.blob)
        layout.relate_to(master, RT.SLIDE_MASTER)
        entry = layouts.makeelement(qn("p:sldLayoutId"), {"id": str(2147483900 + number)})
        entry.set(qn("r:id"), master.relate_to(layout, RT.SLIDE_LAYOUT))
        layouts.append(entry)
    masters = prs.part._element.find(qn("p:sldMasterIdLst"))
    entry = masters.makeelement(qn("p:sldMasterId"), {"id": "2147483900"})
    entry.set(qn("r:id"), prs.part.relate_to(master, RT.SLIDE_MASTER))
    masters.append(entry)
    added = prs.slide_masters[-1]
    set_accent(added, accent)
    return added

class PptxCheckTest(DeckCase):
    def test_broken_layout_is_an_error_and_off_theme_text_is_a_warning(self):
        path = self.write(all_kinds_deck(self.dir))
        deck = model.load_deck(path)
        out = self.dir / "out.pptx"
        build.build(deck, path, out)

        def squeeze_title(prs):
            shape(prs.slides[2], "pts:title").height = Inches(0.15)

        def push_off_slide(prs):
            shape(prs.slides[4], "cmp:columns.0.title").left = -Inches(0.5)

        def stretch_image(prs):
            picture = shape(prs.slides[6], "img:image")
            picture.width = int(picture.width * 1.1)

        def stretch_group(prs):
            picture = shape(prs.slides[6], "img:image")
            group = prs.slides[6].shapes.add_group_shape([picture])
            group.width = int(group.width * 1.2)

        def style_fill(prs):
            prs.slides[3].shapes.add_shape(MSO_SHAPE.OVAL, Inches(12.9), Inches(0.05), Inches(0.2), Inches(0.2))

        def inherited_run_style(prs):
            run = shape(prs.slides[2], "pts:items.0.text").text_frame.paragraphs[0].runs[0]
            run.font.size = None
            for child in run._r.rPr.findall(qn("a:latin")):
                run._r.rPr.remove(child)
            props = run._r.getparent().get_or_add_pPr()
            default = props.makeelement(qn("a:defRPr"), {"sz": "3100"})
            default.append(default.makeelement(qn("a:latin"), {"typeface": "Comic Sans MS"}))
            props.append(default)

        def shrink_to_fit(prs):
            title = shape(prs.slides[2], "pts:title")
            title.height = int(title.height / 4)
            title.text_frame.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE

        def hue_shift(prs):
            fill = shape(prs.slides[3], "crd:_card.0")._element.spPr.find(qn("a:solidFill"))
            color = next(iter(fill))
            color.append(color.makeelement(qn("a:hueOff"), {"val": "5400000"}))

        def grow_rotated(prs):
            box = prs.slides[2].shapes.add_textbox(Inches(0.2), Inches(3), Inches(1), Inches(0.5))
            box.text_frame.auto_size = MSO_AUTO_SIZE.SHAPE_TO_FIT_TEXT
            box.text_frame.word_wrap = True
            box.text_frame.text = "KEDA 기반 확장 " * 12
            box.rotation = 90

        def shrink_cell(prs):
            cell = shape(prs.slides[7], "tbl:table").table.cell(1, 1)
            cell.text_frame.paragraphs[0].text = "사용량 기반\v초당 과금\v요청 수 과금\v무료 제공량"
            cell.text_frame.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE

        def big_cell_default(prs):
            paragraph = shape(prs.slides[7], "tbl:table").table.cell(1, 1).text_frame.paragraphs[0]
            for run in paragraph.runs:
                run.font.size = None
            props = paragraph._p.get_or_add_pPr()
            props.append(props.makeelement(qn("a:defRPr"), {"sz": "4400"}))

        def darken_with_offset(prs):
            fill = shape(prs.slides[3], "crd:_card.0")._element.spPr.find(qn("a:solidFill"))
            color = next(iter(fill))
            for child in list(color):
                color.remove(child)
            color.append(color.makeelement(qn("a:lumMod"), {"val": "50000"}))
            color.append(color.makeelement(qn("a:lumOff"), {"val": "0"}))

        def cell_list_style(prs):
            frame = shape(prs.slides[7], "tbl:table").table.cell(1, 1).text_frame
            for run in frame.paragraphs[0].runs:
                run.font.size = None
                for child in run._r.rPr.findall(qn("a:latin")):
                    run._r.rPr.remove(child)
            body = frame._txBody
            styles = body.find(qn("a:lstStyle"))
            if styles is None:
                styles = body.makeelement(qn("a:lstStyle"), {})
                body.insert(1, styles)
            level = styles.makeelement(qn("a:lvl1pPr"), {})
            default = level.makeelement(qn("a:defRPr"), {"sz": "1250"})
            default.append(default.makeelement(qn("a:latin"), {"typeface": "Comic Sans MS"}))
            level.append(default)
            styles.append(level)

        def flip_group(prs):
            slide = prs.slides[2]
            left = slide.shapes.add_textbox(Inches(1), Inches(6.2), Inches(1.5), Inches(0.4))
            left.text_frame.text = "왼쪽 메모"
            spacer = slide.shapes.add_textbox(Inches(10), Inches(6.2), Inches(1.5), Inches(0.4))
            group = slide.shapes.add_group_shape([left, spacer])
            group._element.grpSpPr.find(qn("a:xfrm")).set("flipH", "1")
            # Mirrored, the left note lands where this outside note sits.
            outside = slide.shapes.add_textbox(Inches(10), Inches(6.2), Inches(1.5), Inches(0.4))
            outside.text_frame.text = "오른쪽 메모"

        def east_asian_font(prs):
            run = shape(prs.slides[2], "pts:items.0.text").text_frame.paragraphs[0].runs[0]
            run._r.rPr.find(qn("a:ea")).set("typeface", "Gulim")

        def style_font_color(prs):
            # A shape inserted in PowerPoint takes its text color from p:style fontRef when runs set none.
            box = prs.slides[3].shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.1), Inches(6.85), Inches(0.6), Inches(0.55))
            box.fill.background()
            box.line.fill.background()
            box.text_frame.text = "N"
            font_ref = box._element.find(qn("p:style")).find(qn("a:fontRef"))
            for child in list(font_ref):
                font_ref.remove(child)
            font_ref.append(font_ref.makeelement(qn("a:srgbClr"), {"val": "FF00FF"}))

        def preset_color(prs):
            fill = shape(prs.slides[3], "crd:_card.0")._element.spPr.find(qn("a:solidFill"))
            for child in list(fill):
                fill.remove(child)
            fill.append(fill.makeelement(qn("a:prstClr"), {"val": "red"}))

        def hsl_color(prs):
            fill = shape(prs.slides[3], "crd:_card.0")._element.spPr.find(qn("a:solidFill"))
            for child in list(fill):
                fill.remove(child)
            fill.append(fill.makeelement(qn("a:hslClr"), {"hue": "0", "sat": "100000", "lum": "50000"}))

        def overlap(prs):
            shape(prs.slides[2], "pts:items.1").top = shape(prs.slides[2], "pts:items.0.term").top

        def title_run(prs):
            return shape(prs.slides[2], "pts:title").text_frame.paragraphs[0].runs[0]

        def refont(prs):
            title_run(prs).font.name = "Arial"

        def resize(prs):
            title_run(prs).font.size = Pt(13)

        def recolor(prs):
            title_run(prs).font.color.rgb = RGBColor(0xFF, 0x00, 0x00)

        def grow_into_next(prs):
            box = shape(prs.slides[2], "pts:items.0.text")
            box.text_frame.auto_size = MSO_AUTO_SIZE.SHAPE_TO_FIT_TEXT
            box.text_frame.paragraphs[0].runs[0].text = "KEDA 기반 " * 30

        def move_group_off_slide(prs):
            slide = prs.slides[3]
            group = slide.shapes.add_group_shape([item for item in slide.shapes if item.name.startswith("crd:")])
            group.left = prs.slide_width - Inches(1)

        def rotate_off_slide(prs):
            shape(prs.slides[2], "pts:title").rotation = 90

        def double_spacing(prs):
            shape(prs.slides[2], "pts:title").text_frame.paragraphs[0].line_spacing = 3.0

        def scale_group(prs):
            slide = prs.slides[3]
            group = slide.shapes.add_group_shape([item for item in slide.shapes if item.name.startswith("crd:")])
            group.width, group.height = int(group.width / 2), int(group.height / 2)

        def grow_in_scaled_group(prs):
            slide = prs.slides[2]
            box = shape(slide, "pts:items.0.text")
            box.text_frame.auto_size = MSO_AUTO_SIZE.SHAPE_TO_FIT_TEXT
            box.text_frame.paragraphs[0].runs[0].text = "KEDA 기반 " * 30
            group = slide.shapes.add_group_shape([box])
            group.width, group.height = group.width * 2, group.height * 2

        def theme_fill(prs):
            card = shape(prs.slides[3], "crd:_card.0")
            card.fill.solid()
            card.fill.fore_color.theme_color = MSO_THEME_COLOR.ACCENT_2

        def crop_away(prs):
            shape(prs.slides[6], "img:image").crop_left = 1.0

        def tall_cell(prs):
            cell = shape(prs.slides[7], "tbl:table").table.cell(1, 1)
            cell.text_frame.paragraphs[0].text = "사용량 기반\v초당 과금\v요청 수 과금\v무료 제공량"

        cases = [(squeeze_title, "error", "text-overflow"), (push_off_slide, "error", "off-slide"),
                 (move_group_off_slide, "error", "off-slide"), (crop_away, "error", "image-cropped"),
                 (rotate_off_slide, "error", "off-slide"), (double_spacing, "error", "text-overflow"), (theme_fill, "warn", "fill-contract"),
                 (scale_group, "ok", None),
                 (tall_cell, "error", "text-overflow"),
                 (stretch_image, "error", "image-distorted"), (stretch_group, "error", "image-distorted"), (overlap, "error", "overlap"),
                 (refont, "warn", "font-contract"), (resize, "warn", "size-contract"),
                 (recolor, "warn", "color-contract"), (grow_into_next, "error", "overlap"),
                 (grow_in_scaled_group, "error", "overlap"), (style_fill, "warn", "fill-contract"),
                 (inherited_run_style, "warn", "size-contract"), (inherited_run_style, "warn", "font-contract"),
                 (shrink_to_fit, "warn", "autofit"), (hue_shift, "warn", "fill-contract"),
                 (grow_rotated, "error", "off-slide"), (shrink_cell, "warn", "autofit"),
                 (big_cell_default, "error", "text-overflow"), (darken_with_offset, "warn", "fill-contract"),
                 (cell_list_style, "warn", "size-contract"), (cell_list_style, "warn", "font-contract"),
                 (flip_group, "error", "overlap"), (east_asian_font, "warn", "font-contract"),
                 (style_font_color, "warn", "color-contract"), (preset_color, "warn", "fill-contract"),
                 (hsl_color, "warn", "fill-contract")]
        baseline = check_pptx.check(out, deck)
        self.assertEqual([f for f in baseline if f.level == "error"], [])
        before = {(f.level, f.rule, f.slide_id, f.field) for f in baseline}
        for change, level, rule in cases:
            with self.subTest(change.__name__):
                prs = Presentation(str(out))
                change(prs)
                edited = self.dir / "편집본.pptx"
                prs.save(str(edited))
                found = check_pptx.check(edited, deck)
                if level == "ok":
                    # Shrinking a group scales its text with it, so nothing new overflows.
                    self.assertEqual([f for f in found if f.rule == "text-overflow"], [])
                    continue
                # The change must add the finding; one already in the untouched deck doesn't count.
                new = {(f.level, f.rule) for f in found if (f.level, f.rule, f.slide_id, f.field) not in before}
                self.assertIn((level, rule), new)
                if level == "warn":
                    self.assertEqual([f for f in found if f.level == "error"], [])

    def test_inherited_sizes_and_merged_cells(self):
        prs = Presentation()
        title_slide = prs.slides.add_slide(prs.slide_layouts[5])
        # No run size: the 44pt master title style applies, so three lines no longer fit the title box.
        title_slide.shapes.title.text = "가" * 40
        table_slide = prs.slides.add_slide(prs.slide_layouts[6])
        table = table_slide.shapes.add_table(2, 3, Inches(0.5), Inches(1), Inches(9), Inches(0.8)).table
        table.cell(0, 0).merge(table.cell(0, 2))
        table.cell(0, 0).text = "세 열을 합친 머리글은 한 줄에 들어갑니다"
        for column in range(3):
            table.cell(1, column).text = "값"
        path = self.dir / "상속.pptx"
        prs.save(str(path))
        found = {(f.rule, f.slide_id) for f in check_pptx.check(path, None) if f.level == "error"}
        self.assertIn(("text-overflow", "slide1"), found)
        self.assertNotIn(("text-overflow", "slide2"), found)

    def test_mixed_sizes_measured_per_line(self):
        prs = Presentation()
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        box = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(6), Inches(2.6))
        box.text_frame.auto_size, box.text_frame.word_wrap = MSO_AUTO_SIZE.NONE, True
        paragraph = box.text_frame.paragraphs[0]
        title = paragraph.add_run()
        title.text, title.font.size = "제목", Pt(28)
        for number in range(10):
            paragraph.add_line_break()
            line = paragraph.add_run()
            line.text, line.font.size = f"짧은 줄 {number}", Pt(11)
        path = self.dir / "혼합.pptx"
        prs.save(str(path))
        self.assertNotIn("text-overflow", {f.rule for f in check_pptx.check(path, None)})

    def test_placeholder_font_from_master_style(self):
        template = Presentation()
        template.slide_width, template.slide_height = Inches(13.333), Inches(7.5)
        template.save(str(self.dir / "base.pptx"))
        path = self.write(all_kinds_deck(self.dir, template="base.pptx"))
        deck = model.load_deck(path)
        out = self.dir / "out.pptx"
        build.build(deck, path, out)
        prs = Presentation(str(out))
        title = shape(prs.slides[2], "pts:title")
        self.assertTrue(title.is_placeholder)
        for run in title.text_frame.paragraphs[0].runs:
            for child in run._r.rPr.findall(qn("a:latin")):
                run._r.rPr.remove(child)
        master = prs.slide_master._element.find(qn("p:txStyles")).find(qn("p:titleStyle"))
        latin = master.find(qn("a:lvl1pPr")).find(qn("a:defRPr")).find(qn("a:latin"))
        latin.set("typeface", "Comic Sans MS")
        edited = self.dir / "마스터 글꼴.pptx"
        prs.save(str(edited))
        self.assertIn(("warn", "font-contract", "pts"),
                      {(f.level, f.rule, f.slide_id) for f in check_pptx.check(edited, deck)})

    def test_picture_placeholder_is_checked_like_a_picture(self):
        write_png(self.dir / "ph.png", 400, 200)
        prs = Presentation()
        slide = prs.slides.add_slide(prs.slide_layouts[8])
        frame = next(ph for ph in slide.placeholders if ph.placeholder_format.type == PP_PLACEHOLDER.PICTURE)
        picture = frame.insert_picture(str(self.dir / "ph.png"))
        picture.width, picture.height = int(picture.width * 1.2), picture.height
        path = self.dir / "자리표시자 그림.pptx"
        prs.save(str(path))
        self.assertIn("image-distorted", {f.rule for f in check_pptx.check(path, None)})

    def test_theme_colors_come_from_each_slide_master(self):
        deck = model.load_deck(self.write(base_deck(points("s01", "개요"))))
        prs = Presentation()
        set_accent(prs.slide_masters[0], "0078D4")
        second = add_master(prs, "FF0000")
        for name, layout in (("기본", prs.slide_masters[0].slide_layouts[6]), ("둘째", second.slide_layouts[6])):
            slide = prs.slides.add_slide(layout)
            box = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(1), Inches(1), Inches(1), Inches(1))
            box.name = name
            box.fill.solid()
            box.fill.fore_color.theme_color = MSO_THEME_COLOR.ACCENT_1
        path = self.dir / "두 마스터.pptx"
        prs.save(str(path))
        # The same accent1 reference is the deck accent on the first master and red on the second.
        flagged = {f.field for f in check_pptx.check(path, deck) if f.rule == "fill-contract"}
        self.assertEqual(flagged, {"둘째"})

    def test_paragraph_indent_narrows_the_lines(self):
        prs = Presentation()
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        for index, indent in enumerate((0, Inches(2.5))):
            box = slide.shapes.add_textbox(Inches(0.5 + 4.5 * index), Inches(1), Inches(4), Inches(0.62))
            box.name = f"상자{index}"
            box.text_frame.auto_size, box.text_frame.word_wrap = MSO_AUTO_SIZE.NONE, True
            paragraph = box.text_frame.paragraphs[0]
            run = paragraph.add_run()
            run.text, run.font.size = "자동 확장과 보안 설정을 한 번에 적용", Pt(14)
            if indent:
                paragraph._p.get_or_add_pPr().set("marL", str(int(indent)))
        path = self.dir / "들여쓰기.pptx"
        prs.save(str(path))
        overflowing = {f.field for f in check_pptx.check(path, None) if f.rule == "text-overflow"}
        self.assertEqual(overflowing, {"상자1"})

    def test_wrapped_url_tail_is_not_an_orphan(self):
        prs = Presentation()
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        width, size = Inches(4), Pt(11)
        available = width - Inches(0.2)
        # Pick a URL and a sentence whose last wrapped line keeps only one or two characters.
        url = next(f"HTTPS://EXAMPLE.COM?q={'A' * n}" for n in range(1, 200)
                   if len(check_pptx.wrap(f"HTTPS://EXAMPLE.COM?q={'A' * n}", size, available)) > 1
                   and len(check_pptx.wrap(f"HTTPS://EXAMPLE.COM?q={'A' * n}", size, available)[-1]) == 1)
        prose = next("가" * n for n in range(1, 200)
                     if len(check_pptx.wrap("가" * n, size, available)) > 1 and len(check_pptx.wrap("가" * n, size, available)[-1]) == 1)
        for name, text in (("링크", url), ("문장", prose)):
            box = slide.shapes.add_textbox(Inches(1), Inches(1 + 2.5 * (name == "문장")), width, Inches(2))
            box.name = name
            box.text_frame.auto_size, box.text_frame.word_wrap = MSO_AUTO_SIZE.NONE, True
            run = box.text_frame.paragraphs[0].add_run()
            run.text, run.font.size = text, size
        path = self.dir / "링크.pptx"
        prs.save(str(path))
        orphans = {f.field for f in check_pptx.check(path, None) if f.rule == "orphan-line"}
        self.assertEqual(orphans, {"문장"})

    def test_leftover_placeholders_in_any_deck(self):
        prs = Presentation()
        slide = prs.slides.add_slide(prs.slide_layouts[1])
        slide.shapes.title.text = "Click to add title"
        path = self.dir / "외부 덱.pptx"
        prs.save(str(path))
        found = {f.rule for f in check_pptx.check(path, None) if f.level == "error"}
        self.assertEqual(found, {"placeholder-text", "empty-placeholder"})


if __name__ == "__main__":
    unittest.main()
