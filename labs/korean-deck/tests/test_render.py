import unittest

from pptx import Presentation

from helpers import DeckCase
from samples import make_samples

from deckkit import render

SOFFICE = render.find_soffice()


@unittest.skipUnless(SOFFICE, "LibreOffice가 없어 렌더링 확인을 건너뜁니다.")
class RenderSmokeTest(DeckCase):
    def test_samples_convert_with_one_page_per_slide(self):
        for pptx in make_samples(self.dir / "samples"):
            with self.subTest(deck=pptx.name):
                pdf = render.to_pdf(pptx, self.dir / "pdf", SOFFICE)
                self.assertEqual(render.page_count(pdf), len(Presentation(str(pptx)).slides))


class RenderStaleOutputTest(DeckCase):
    def test_missing_conversion_is_not_hidden_by_previous_pdf(self):
        from unittest import mock
        out = self.dir / "render"
        out.mkdir()
        (out / "deck.pdf").write_bytes(b"%PDF-1.4 old")
        with mock.patch("deckkit.render.subprocess.run"), self.assertRaises(RuntimeError):
            render.to_pdf(self.dir / "deck.pptx", out, "soffice")


if __name__ == "__main__":
    unittest.main()
