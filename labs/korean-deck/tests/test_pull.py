import copy
import unittest

from pptx import Presentation
from pptx.util import Inches

from helpers import DeckCase, all_kinds_deck, write_png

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
        duplicate.shapes.add_table(1, 1, Inches(1), Inches(6), Inches(3), Inches(0.5)).table.cell(0, 0).text = "새 표 내용"
        duplicate.notes_slide.notes_text_frame.text = "복제 슬라이드 노트"
        ids = prs.slides._sldIdLst
        removed = ids[7]
        prs.part.drop_rel(removed.rId)
        ids.remove(removed)
        edited = self.dir / "PowerPoint 수정본.pptx"
        prs.save(str(edited))

        changes = [(c.kind, c.slide_id, c.field, c.before, c.after) for c in pull.diff(edited, deck)]
        duplicate = [change for change in changes if change[0] == "added"]
        self.assertEqual(len(duplicate), 2)
        self.assertEqual(duplicate[0][:4], ("added", f"slide{len(prs.slides)}", "", ""))
        self.assertTrue(duplicate[0][4].startswith("[cmp 복제] "))
        self.assertIn("새 표 내용", duplicate[0][4])
        self.assertEqual(duplicate[1], ("added", f"slide{len(prs.slides)}", "notes", "", "복제 슬라이드 노트"))
        self.assertCountEqual([change for change in changes if change[0] != "added"], [
            ("changed", "pts", "title", "주요 기능", "핵심 기능"),
            ("changed", "crd", "notes", "구성 요소 네 가지입니다.", "카드 두 장으로 구성 요소를 설명합니다."),
            ("removed", "tbl", "", "요금 플랜", ""),
        ])

    def test_grouped_shapes_and_section_labels(self):
        path = self.write(all_kinds_deck(self.dir))
        deck = model.load_deck(path)
        out = self.dir / "out.pptx"
        build.build(deck, path, out)
        prs = Presentation(str(out))
        slide = prs.slides[2]
        group = slide.shapes.add_group_shape([item for item in slide.shapes if item.name.startswith("pts:items")])
        group.name = "그룹 1"
        added = prs.slides[3].shapes.add_table(1, 2, Inches(1), Inches(6), Inches(4), Inches(0.5))
        added.name = "추가 표 1"
        table = added.table
        table.cell(0, 0).text, table.cell(0, 1).text = "추가 표", "새 내용"
        shape(slide, "pts:_section").text_frame.paragraphs[0].runs[0].text = "소개"
        removed = shape(prs.slides[3], "crd:_section")
        removed._element.getparent().remove(removed._element)
        edited = self.dir / "그룹.pptx"
        prs.save(str(edited))
        changes = [(c.kind, c.slide_id, c.field, c.before, c.after) for c in pull.diff(edited, deck)]
        self.assertCountEqual(changes, [("changed", "pts", "section", "개요", "소개"),
                                        ("removed", "crd", "section", "개요", ""),
                                        ("added", "crd", "추가 표 1", "", "추가 표\t새 내용")])


    def test_copied_shapes_do_not_change_slide_identity(self):
        path = self.write(all_kinds_deck(self.dir))
        deck = model.load_deck(path)
        out = self.dir / "out.pptx"
        build.build(deck, path, out)
        prs = Presentation(str(out))
        target, source = prs.slides[2], prs.slides[3]
        for item in list(source.shapes):
            if item.name.startswith("crd:"):
                target.shapes._spTree.append(copy.deepcopy(item._element))
        edited = self.dir / "복사.pptx"
        prs.save(str(edited))
        changes = pull.diff(edited, deck)
        copied = sorted(item.name for item in source.shapes if item.name.startswith("crd:") and not item.name.startswith("crd:_")
                        and item.has_text_frame
                        and item.text_frame.text.strip())
        self.assertCountEqual([(c.kind, c.slide_id, c.field) for c in changes], [("added", "pts", name) for name in copied])

    def test_new_slide_with_a_copied_reference_shape_is_added(self):
        path = self.write(all_kinds_deck(self.dir))
        deck = model.load_deck(path)
        out = self.dir / "out.pptx"
        build.build(deck, path, out)
        prs = Presentation(str(out))
        references = next(slide for slide in prs.slides if slide._element.cSld.get("name") == "_references")
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        slide.shapes._spTree.append(copy.deepcopy(next(s for s in references.shapes
                                                       if s.name.startswith("_references:list"))._element))
        slide.shapes.add_textbox(Inches(1), Inches(5), Inches(4), Inches(0.5)).text_frame.text = "추가 메모"
        edited = self.dir / "참고 복사.pptx"
        prs.save(str(edited))
        changes = pull.diff(edited, deck)
        self.assertEqual([(c.kind, c.slide_id, c.field) for c in changes], [("added", f"slide{len(prs.slides)}", "")])
        self.assertIn("추가 메모", changes[0].after)

    def test_roundtrip_reports_content_the_build_dropped(self):
        path = self.write(all_kinds_deck(self.dir))
        deck = model.load_deck(path)
        out = self.dir / "out.pptx"
        build.build(deck, path, out)
        self.assertEqual(pull.roundtrip(out, deck), [])
        prs = Presentation(str(out))
        item = shape(prs.slides[2], "pts:items.0.text")
        item._element.getparent().remove(item._element)
        prs.slides[3].notes_slide.notes_text_frame.text = ""
        prs.save(str(out))
        self.assertEqual({(f.level, f.rule, f.slide_id, f.field) for f in pull.roundtrip(out, deck)},
                         {("error", "content-missing", "pts", "items.0.text"), ("error", "content-missing", "crd", "notes")})

    def test_stamped_slide_wins_over_an_earlier_copy(self):
        path = self.write(all_kinds_deck(self.dir))
        deck = model.load_deck(path)
        out = self.dir / "out.pptx"
        build.build(deck, path, out)
        prs = Presentation(str(out))
        original = prs.slides[2]
        copy_slide = prs.slides.add_slide(prs.slide_layouts[6])
        copy_slide.shapes._spTree.append(copy.deepcopy(shape(original, "pts:title")._element))
        ids = prs.slides._sldIdLst
        moved = ids[-1]
        ids.remove(moved)
        ids.insert(2, moved)
        picture_only = prs.slides.add_slide(prs.slide_layouts[6])
        write_png(self.dir / "pic.png", 40, 20)
        picture_only.shapes.add_picture(str(self.dir / "pic.png"), Inches(1), Inches(1))
        edited = self.dir / "앞쪽 복사.pptx"
        prs.save(str(edited))
        changes = [(c.kind, c.slide_id, c.field) for c in pull.diff(edited, deck)]
        self.assertNotIn("removed", {kind for kind, _, _ in changes})
        added = [c for c in pull.diff(edited, deck) if c.kind == "added"]
        self.assertEqual([(c.slide_id, c.field) for c in added], [("slide3", ""), (f"slide{len(prs.slides)}", "")])
        self.assertTrue(added[0].after.startswith("[pts 복제]"))
        self.assertIn("그림", added[1].after)

    def test_powerpoint_duplicate_placed_first_is_the_copy(self):
        path = self.write(all_kinds_deck(self.dir))
        deck = model.load_deck(path)
        out = self.dir / "out.pptx"
        build.build(deck, path, out)
        prs = Presentation(str(out))
        original = next(s for s in prs.slides if any(item.name == "pan:panels.0.code" for item in s.shapes))
        # PowerPoint's Duplicate Slide copies the slide name and every shape name; only the slide ID is new.
        duplicate = prs.slides.add_slide(original.slide_layout)
        for item in original.shapes:
            duplicate.shapes._spTree.append(copy.deepcopy(item._element))
        duplicate._element.cSld.set("name", original._element.cSld.get("name"))
        shape(duplicate, "pan:title").text_frame.paragraphs[0].runs[0].text = "복제본 제목"
        code = shape(duplicate, "pan:panels.0.code").text_frame.paragraphs[0].runs[0]
        code.text = "    " + code.text
        ids = prs.slides._sldIdLst
        moved = ids[-1]
        ids.remove(moved)
        ids.insert(0, moved)
        edited = self.dir / "슬라이드 복제.pptx"
        prs.save(str(edited))
        changes = pull.diff(edited, deck)
        self.assertEqual([(c.kind, c.slide_id, c.field) for c in changes if c.kind != "moved"], [("added", "slide1", "")])
        self.assertTrue(changes[0].after.startswith("[pan 복제] "))
        self.assertIn("\n    ", changes[0].after)  # the copied code keeps its indentation

    def test_order_counts_known_slides_only(self):
        path = self.write(all_kinds_deck(self.dir))
        deck = model.load_deck(path)
        out = self.dir / "out.pptx"
        build.build(deck, path, out)
        prs = Presentation(str(out))
        prs.slides.add_slide(prs.slide_layouts[6])
        ids = prs.slides._sldIdLst
        new, first, second = ids[-1], ids[0], ids[1]
        for item in (new, first, second):
            ids.remove(item)
        for index, item in enumerate((new, second, first)):
            ids.insert(index, item)
        # A reference shape copied onto a content slide must not hide that slide.
        references = next(slide for slide in prs.slides if any(s.name.startswith("_references:") for s in slide.shapes))
        target = prs.slides[3]
        target.shapes._spTree.append(copy.deepcopy(next(s for s in references.shapes
                                                         if s.name.startswith("_references:list"))._element))
        edited = self.dir / "순서.pptx"
        prs.save(str(edited))
        a, b = deck["slides"][0]["id"], deck["slides"][1]["id"]
        changes = [(c.kind, c.slide_id, c.field, c.before, c.after) for c in pull.diff(edited, deck)]
        self.assertCountEqual(changes, [("moved", b, "order", "2", "1"), ("moved", a, "order", "1", "2")])

    def test_duplicated_code_keeps_indentation(self):
        path = self.write(all_kinds_deck(self.dir))
        deck = model.load_deck(path)
        out = self.dir / "out.pptx"
        build.build(deck, path, out)
        prs = Presentation(str(out))
        slide = next(item for item in prs.slides if any(s.name == "pan:panels.0.code" for s in item.shapes))
        slide.shapes._spTree.append(copy.deepcopy(shape(slide, "pan:panels.0.code")._element))
        slide.shapes[-1].text_frame.paragraphs[0].runs[0].text = "    indented()"
        edited = self.dir / "코드 복제.pptx"
        prs.save(str(edited))
        changes = pull.diff(edited, deck)
        self.assertEqual([(c.kind, c.slide_id, c.field) for c in changes], [("added", "pan", "pan:panels.0.code")])
        self.assertTrue(changes[0].after.startswith("    indented()"))

    def test_duplicated_managed_shape_is_reported(self):
        path = self.write(all_kinds_deck(self.dir))
        deck = model.load_deck(path)
        out = self.dir / "out.pptx"
        build.build(deck, path, out)
        prs = Presentation(str(out))
        slide = prs.slides[2]
        title = shape(slide, "pts:title")
        duplicate = copy.deepcopy(title._element)
        slide.shapes._spTree.append(duplicate)
        slide.shapes[-1].text_frame.paragraphs[0].runs[0].text = "추가 제목"
        edited = self.dir / "중복.pptx"
        prs.save(str(edited))
        self.assertEqual([(c.kind, c.slide_id, c.field, c.after) for c in pull.diff(edited, deck)],
                         [("added", "pts", "pts:title", "추가 제목")])

    def test_code_indentation_edits_are_kept(self):
        path = self.write(all_kinds_deck(self.dir))
        deck = model.load_deck(path)
        out = self.dir / "out.pptx"
        build.build(deck, path, out)
        prs = Presentation(str(out))
        slide = next(item for item in prs.slides if any(shape.name == "pan:panels.0.code" for shape in item.shapes))
        frame = shape(slide, "pan:panels.0.code").text_frame
        original = frame.text
        frame.paragraphs[0].runs[0].text = "    " + frame.paragraphs[0].runs[0].text
        edited = self.dir / "들여쓰기.pptx"
        prs.save(str(edited))
        self.assertEqual([(c.kind, c.slide_id, c.field, c.after) for c in pull.diff(edited, deck)],
                         [("changed", "pan", "panels.0.code", "    " + original)])


if __name__ == "__main__":
    unittest.main()
