import unittest
from pathlib import Path
from unittest import mock

from pptx import Presentation
from pptx.util import Inches

from helpers import DeckCase, all_kinds_deck

from deckkit import build, check_pptx, model, pull, theme


class BuildTest(DeckCase):
    """Every supported deck builds into a file PowerPoint opens, with no layout errors and no lost text."""

    def build(self, deck):
        path = self.write(deck)
        loaded = model.load_deck(path)
        out = self.dir / "out" / "결과 덱.pptx"
        out.unlink(missing_ok=True)  # each build must write its own file
        build.build(loaded, path, out)
        return loaded, out

    def assert_clean(self, deck, out):
        Presentation(str(out))  # opens
        self.assertEqual([(f.rule, f.slide_id, f.field) for f in check_pptx.check(out, deck) if f.level == "error"], [])
        self.assertEqual(pull.roundtrip(out, deck, self.dir), [])

    def test_every_preset_builds_a_clean_deck(self):
        for preset in theme.presets():
            with self.subTest(preset=preset):
                self.assert_clean(*self.build(all_kinds_deck(self.dir, preset=preset)))

    def test_template_layout_map_and_many_sources_build_a_clean_deck(self):
        template = Presentation()
        template.slide_width, template.slide_height = Inches(13.333), Inches(7.5)
        template.save(str(self.dir / "base.pptx"))
        sources = {f"s{n}": {"title": f"Azure Container Apps 네트워킹 문서 {n}",
                             "url": f"https://learn.microsoft.com/ko-kr/azure/container-apps/page-{n}"} for n in range(40)}
        deck = all_kinds_deck(self.dir, template="base.pptx", theme={"background": "FFFFFF"},
                              layouts={"compare": "Two Content", "image": "Picture with Caption"},
                              sources={**all_kinds_deck(self.dir)["sources"], **sources})
        deck["slides"][2]["sources"] = list(sources)
        self.assert_clean(*self.build(deck))

    def test_unusable_template_or_output_is_a_deck_error(self):
        Presentation().save(str(self.dir / "base.pptx"))
        (self.dir / "broken.potx").write_bytes(b"not a zip")
        for top in ({"template": "없는 파일.pptx"}, {"template": "broken.potx"},
                    {"template": "base.pptx", "layouts": {"compare": "Two Column"}}):
            with self.subTest(top=top), self.assertRaises(model.DeckError):
                self.build(all_kinds_deck(self.dir, **top))
        path = self.write(all_kinds_deck(self.dir))
        with mock.patch.object(Path, "mkdir", side_effect=PermissionError("denied")), self.assertRaises(model.DeckError):
            build.build(model.load_deck(path), path, self.dir / "새 폴더" / "out.pptx")


if __name__ == "__main__":
    unittest.main()
