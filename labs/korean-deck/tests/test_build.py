import unittest
import zipfile
from pathlib import PurePosixPath

from pptx import Presentation
from pptx.util import Inches

from helpers import DeckCase, all_kinds_deck

from deckkit import build, model, shapes

THEME = {
    "fonts": {"heading": "Malgun Gothic", "body": "Malgun Gothic", "code": "Consolas"},
    "sizes": {"title": 28, "heading": 18, "body": 14, "caption": 10},
    "colors": {"text": "1F2937", "muted": "6B7280", "accent": "0078D4", "inverse": "FFFFFF"},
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
        self.assertEqual(len(prs.slides), 9)
        for spec, slide in zip(deck["slides"], prs.slides):
            found = {field: text for sid, field, text in shapes.read_fields(slide) if sid == spec["id"]}
            with self.subTest(slide=spec["id"]):
                self.assertEqual(found, dict(model.text_fields(spec)))
                self.assertEqual(slide.notes_slide.notes_text_frame.text, spec["notes"])

    def test_text_follows_theme_contract(self):
        deck, prs, _ = self.build(all_kinds_deck(self.dir, theme=THEME))
        fonts, sizes = set(THEME["fonts"].values()), {s * 12700 for s in THEME["sizes"].values()}
        colors = set(THEME["colors"].values())
        for index, slide in enumerate(prs.slides):
            for run in runs(slide):
                with self.subTest(slide=index, text=run.text):
                    self.assertIn(run.font.name, fonts)
                    self.assertIn(run.font.size, sizes)
                    self.assertIn(str(run.font.color.rgb), colors)
                    ea = run._r.find(f"{NS}rPr/{NS}ea")
                    self.assertEqual(ea.get("typeface"), run.font.name)

    def test_image_keeps_aspect_ratio_and_source_caption(self):
        deck, prs, _ = self.build(all_kinds_deck(self.dir))
        slide = prs.slides[6]
        picture = next(shape for shape in slide.shapes if shape.name == "img:image")
        self.assertAlmostEqual(picture.width / picture.height, 2.0, delta=0.02)
        footer = next(shape for shape in slide.shapes if shape.name == "img:_sources")
        self.assertIn("Azure Container Apps 개요", footer.text_frame.text)
        self.assertIn("learn.microsoft.com", footer.text_frame.text)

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
        self.assertEqual(len(prs.slides), 9)
        self.assertEqual(prs.slide_width, template.slide_width)
        self.assertEqual(prs.slides[0].slide_layout.name, "Title Slide")
        self.assertEqual(prs.slides[2].slide_layout.name, "Title Only")
        for index, slide in enumerate(prs.slides):
            for placeholder in slide.placeholders:
                with self.subTest(slide=index, placeholder=placeholder.name):
                    self.assertTrue(placeholder.text_frame.text.strip())
            self.assertEqual({run.font.name for run in runs(slide)} - {"Consolas"}, {"Calibri"})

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
