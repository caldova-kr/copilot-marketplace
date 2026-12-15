import unittest

from pptx import Presentation
from pptx.util import Inches

from helpers import DeckCase, all_kinds_deck

from deckkit import build, model, pull


def shape(slide, name):
    return next(item for item in slide.shapes if item.name == name)


class PullTest(DeckCase):
    def setUp(self):
        super().setUp()
        path = self.write(all_kinds_deck(self.dir))
        self.deck = model.load_deck(path)
        self.out = self.dir / "out.pptx"
        build.build(self.deck, path, self.out)

    def changes(self, change):
        prs = Presentation(str(self.out))
        change(prs)
        edited = self.dir / "PowerPoint 수정본.pptx"
        prs.save(str(edited))
        return {(c.kind, c.slide_id, c.field, c.before, c.after) for c in pull.diff(edited, self.deck)}

    def test_unchanged_deck_reports_nothing(self):
        self.assertEqual(pull.diff(self.out, self.deck), [])

    def test_reports_edited_title_item_and_notes(self):
        def change(prs):
            shape(prs.slides[2], "pts:title").text_frame.paragraphs[0].runs[0].text = "핵심 기능"
            shape(prs.slides[2], "pts:items.0.text").text_frame.paragraphs[0].runs[0].text = "KEDA 스케일러"
            prs.slides[3].notes_slide.notes_text_frame.text = "카드 두 장으로 구성 요소를 설명합니다."

        self.assertEqual(self.changes(change), {
            ("changed", "pts", "title", "주요 기능", "핵심 기능"),
            ("changed", "pts", "items.0.text", "KEDA 기반", "KEDA 스케일러"),
            ("changed", "crd", "notes", "구성 요소 네 가지입니다.", "카드 두 장으로 구성 요소를 설명합니다."),
        })

    def test_reports_reordered_slides_as_moves_only(self):
        def change(prs):
            ids = prs.slides._sldIdLst
            third = ids[2]
            ids.remove(third)
            ids.insert(1, third)

        self.assertEqual(self.changes(change), {("moved", "pts", "order", "3", "2"), ("moved", "sec", "order", "2", "3")})

    def test_reports_duplicated_slides_and_pasted_shapes(self):
        import copy

        def change(prs):
            source = prs.slides[2]
            duplicate = prs.slides.add_slide(source.slide_layout)
            for shape in source.shapes:
                duplicate.shapes._spTree.append(copy.deepcopy(shape._element))
            next(item for item in duplicate.shapes if item.name == "pts:title").text_frame.paragraphs[0].runs[0].text = "복제 슬라이드"
            pasted = copy.deepcopy(next(item for item in prs.slides[3].shapes if item.name == "crd:cards.0.title")._element)
            prs.slides[2].shapes._spTree.append(pasted)
            next(item for item in prs.slides[2].shapes if item.name == "crd:cards.0.title").text_frame.paragraphs[0].runs[0].text = "붙여넣은 문구"

        found = self.changes(change)
        self.assertNotIn(("changed", "pts", "title", "주요 기능", "복제 슬라이드"), found)
        self.assertTrue(any(kind == "added" and "복제 슬라이드" in after for kind, _, _, _, after in found))
        self.assertIn(("added", "pts", "crd:cards.0.title", "", "붙여넣은 문구"), found)

    def test_reports_unnamed_text_and_deleted_slides(self):
        def change(prs):
            box = prs.slides[2].shapes.add_textbox(Inches(1), Inches(5), Inches(4), Inches(0.5))
            box.text_frame.text = "Revision 모드"
            ids = prs.slides._sldIdLst
            removed = ids[7]
            prs.part.drop_rel(removed.rId)
            ids.remove(removed)

        found = self.changes(change)
        self.assertIn(("added", "pts", "Revision 모드"), {(kind, sid, after) for kind, sid, _, _, after in found})
        self.assertIn(("removed", "tbl", "", "요금 플랜", ""), found)


if __name__ == "__main__":
    unittest.main()
