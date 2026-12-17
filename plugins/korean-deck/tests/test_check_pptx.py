import unittest

from pptx import Presentation
from pptx.util import Inches

from helpers import DeckCase, all_kinds_deck

from deckkit import build, check_pptx, model


def shape(slide, name):
    return next(item for item in slide.shapes if item.name == name)


class PptxCheckTest(DeckCase):
    """Edits that make a slide look broken are errors."""

    def test_broken_layout_is_an_error(self):
        path = self.write(all_kinds_deck(self.dir))
        deck = model.load_deck(path)
        out = self.dir / "out.pptx"
        build.build(deck, path, out)

        def squeeze_title(prs):
            shape(prs.slides[2], "pts:title").height = Inches(0.15)

        def push_off_slide(prs):
            shape(prs.slides[4], "cmp:columns.0.title").left = -Inches(0.5)

        def overlap(prs):
            shape(prs.slides[4], "cmp:columns.1.title").left = shape(prs.slides[4], "cmp:columns.0.title").left

        def stretch_image(prs):
            picture = shape(prs.slides[6], "img:image")
            picture.width = int(picture.width * 1.1)

        def crop_away(prs):
            shape(prs.slides[6], "img:image").crop_left = 1.0

        def tall_cell(prs):
            cell = shape(prs.slides[7], "tbl:table").table.cell(1, 1)
            cell.text_frame.paragraphs[0].text = "사용량 기반\v초당 과금\v요청 수 과금\v무료 제공량"

        def leftover_prompt(prs):
            shape(prs.slides[2], "pts:title").text_frame.text = "Click to add title"

        cases = [(squeeze_title, "text-overflow"), (push_off_slide, "off-slide"), (overlap, "overlap"),
                 (stretch_image, "image-distorted"), (crop_away, "image-cropped"), (tall_cell, "text-overflow"),
                 (leftover_prompt, "placeholder-text")]
        self.assertEqual([f for f in check_pptx.check(out, deck) if f.level == "error"], [])
        for change, rule in cases:
            with self.subTest(change.__name__):
                prs = Presentation(str(out))
                change(prs)
                edited = self.dir / "편집본.pptx"
                prs.save(str(edited))
                self.assertIn(("error", rule), {(f.level, f.rule) for f in check_pptx.check(edited, deck)})


if __name__ == "__main__":
    unittest.main()
