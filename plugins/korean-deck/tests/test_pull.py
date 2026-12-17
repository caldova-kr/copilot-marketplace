import unittest

from pptx import Presentation

from helpers import DeckCase, all_kinds_deck

from deckkit import build, model, pull


def shape(slide, name):
    return next(item for item in slide.shapes if item.name == name)


class PullTest(DeckCase):
    def test_powerpoint_edits_come_back_to_the_source(self):
        path = self.write(all_kinds_deck(self.dir))
        deck = model.load_deck(path)
        out = self.dir / "out.pptx"
        build.build(deck, path, out)
        prs = Presentation(str(out))
        shape(prs.slides[2], "pts:title").text_frame.paragraphs[0].runs[0].text = "핵심 기능"
        prs.slides[3].notes_slide.notes_text_frame.text = "카드 두 장으로 구성 요소를 설명합니다."
        edited = self.dir / "PowerPoint 수정본.pptx"
        prs.save(str(edited))
        self.assertCountEqual([(c.kind, c.slide_id, c.field, c.after) for c in pull.diff(edited, deck)], [
            ("changed", "pts", "title", "핵심 기능"),
            ("changed", "crd", "notes", "카드 두 장으로 구성 요소를 설명합니다."),
        ])


if __name__ == "__main__":
    unittest.main()
