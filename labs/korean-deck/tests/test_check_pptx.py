import copy
import unittest

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt

from helpers import DeckCase, all_kinds_deck, base_deck, points

from deckkit import build, check_pptx, model


def shape(slide, name):
    return next(item for item in slide.shapes if item.name == name)


class PptxCheckTest(DeckCase):
    def build(self, deck):
        path = self.write(deck)
        loaded = model.load_deck(path)
        out = self.dir / "out.pptx"
        build.build(loaded, path, out)
        return loaded, out

    def errors(self, out, deck):
        return {(f.rule, f.slide_id, f.field) for f in check_pptx.check(out, deck) if f.level == "error"}

    def edit(self, out, change):
        prs = Presentation(str(out))
        change(prs)
        edited = self.dir / "편집본.pptx"
        prs.save(str(edited))
        return edited

    def test_generated_deck_has_no_errors(self):
        deck, out = self.build(all_kinds_deck(self.dir))
        self.assertEqual(self.errors(out, deck), set())

    def test_off_contract_font_size_and_color(self):
        deck, out = self.build(all_kinds_deck(self.dir))

        def change(prs):
            run = shape(prs.slides[2], "pts:title").text_frame.paragraphs[0].runs[0]
            run.font.name, run.font.size = "Arial", Pt(13)
            run.font.color.rgb = RGBColor(0xFF, 0x00, 0x00)

        found = self.errors(self.edit(out, change), deck)
        self.assertTrue({("font-contract", "pts", "title"), ("size-contract", "pts", "title"),
                         ("color-contract", "pts", "title")} <= found)

    def test_fill_outside_palette(self):
        deck, out = self.build(all_kinds_deck(self.dir))

        def change(prs):
            card = shape(prs.slides[3], "crd:_card.0")
            card.fill.solid()
            card.fill.fore_color.rgb = RGBColor(0xFF, 0x00, 0xFF)

        self.assertIn(("fill-contract", "crd", "_card.0"), self.errors(self.edit(out, change), deck))

    def test_text_overflow_and_orphan_line(self):
        deck, out = self.build(all_kinds_deck(self.dir))

        def change(prs):
            shape(prs.slides[2], "pts:title").height = Inches(0.15)
            box = prs.slides[3].shapes.add_textbox(Inches(1), Inches(5.6), Pt(14 * 10) + Inches(0.12), Inches(1))
            box.name = "crd:items.extra"
            box.text_frame.word_wrap = True
            box.text_frame.margin_left = box.text_frame.margin_right = Inches(0.06)
            box.text_frame.text = "가나다라마바사아자차카"
            box.text_frame.paragraphs[0].runs[0].font.size = Pt(14)

        findings = check_pptx.check(self.edit(out, change), deck)
        self.assertIn(("text-overflow", "error", "pts", "title"), {(f.rule, f.level, f.slide_id, f.field) for f in findings})
        self.assertIn(("orphan-line", "warn", "crd", "items.extra"), {(f.rule, f.level, f.slide_id, f.field) for f in findings})

    def test_distorted_image_and_off_slide_shape(self):
        deck, out = self.build(all_kinds_deck(self.dir))

        def change(prs):
            picture = shape(prs.slides[6], "img:image")
            picture.width = int(picture.width * 1.1)
            shape(prs.slides[4], "cmp:columns.0.title").left = -Inches(0.5)

        found = self.errors(self.edit(out, change), deck)
        self.assertTrue({("image-distorted", "img", "image"), ("off-slide", "cmp", "columns.0.title")} <= found)

    def test_overlapping_text_shapes(self):
        deck, out = self.build(all_kinds_deck(self.dir))

        def change(prs):
            moved = shape(prs.slides[2], "pts:items.1")
            moved.top = shape(prs.slides[2], "pts:items.0.term").top

        self.assertIn(("overlap", "pts", "items.1"), self.errors(self.edit(out, change), deck))

    def test_leftover_placeholders_in_any_deck(self):
        prs = Presentation()
        slide = prs.slides.add_slide(prs.slide_layouts[1])
        slide.shapes.title.text = "Click to add title"
        path = self.dir / "외부 덱.pptx"
        prs.save(str(path))
        found = {f.rule for f in check_pptx.check(path, None) if f.level == "error"}
        self.assertEqual(found, {"placeholder-text", "empty-placeholder"})

    def test_template_decorations_are_not_checked(self):
        template = Presentation()
        scratch = template.slides.add_slide(template.slide_layouts[6])
        decoration = scratch.shapes.add_textbox(Inches(0.2), Inches(0.1), Inches(3), Inches(0.4))
        decoration.text_frame.text = "Company Confidential"
        run = decoration.text_frame.paragraphs[0].runs[0]
        run.font.name, run.font.size = "Arial", Pt(9)
        run.font.color.rgb = RGBColor(0xFF, 0x00, 0x00)
        template.slide_layouts.get_by_name("Title Only").shapes._spTree.append(copy.deepcopy(decoration._element))
        template.save(str(self.dir / "template.pptx"))
        deck, out = self.build(base_deck(points("s01", "주요 기능"), template="template.pptx",
                                         theme={"font": "Malgun Gothic"}))
        self.assertEqual(self.errors(out, deck), set())


if __name__ == "__main__":
    unittest.main()
