import copy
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
        self.assertEqual(pull.diff(out, deck), [])

        prs = Presentation(str(out))
        shape(prs.slides[2], "pts:title").text_frame.paragraphs[0].runs[0].text = "핵심 기능"
        prs.slides[3].notes_slide.notes_text_frame.text = "카드 두 장으로 구성 요소를 설명합니다."
        source = prs.slides[4]
        duplicate = prs.slides.add_slide(source.slide_layout)
        for item in source.shapes:
            duplicate.shapes._spTree.append(copy.deepcopy(item._element))
        shape(duplicate, "cmp:title").text_frame.paragraphs[0].runs[0].text = "복제 슬라이드"
        ids = prs.slides._sldIdLst
        removed = ids[7]
        prs.part.drop_rel(removed.rId)
        ids.remove(removed)
        edited = self.dir / "PowerPoint 수정본.pptx"
        prs.save(str(edited))

        found = {(c.kind, c.slide_id, c.field, c.before, c.after) for c in pull.diff(edited, deck)}
        self.assertLessEqual({("changed", "pts", "title", "주요 기능", "핵심 기능"),
                              ("changed", "crd", "notes", "구성 요소 네 가지입니다.", "카드 두 장으로 구성 요소를 설명합니다."),
                              ("removed", "tbl", "", "요금 플랜", "")}, found)
        self.assertNotIn(("changed", "cmp", "title", "AKS 비교", "복제 슬라이드"), found)
        self.assertTrue(any(kind == "added" and "복제 슬라이드" in after for kind, _, _, _, after in found))


if __name__ == "__main__":
    unittest.main()
