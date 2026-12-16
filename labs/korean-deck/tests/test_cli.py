import os
import subprocess
import sys
import unittest

from pptx import Presentation

from helpers import SCRIPTS, DeckCase, base_deck, points

CLI = SCRIPTS / "deck.py"


class CaptureTest(unittest.TestCase):
    def test_highlight_boxes_stay_inside_the_capture(self):
        sys.path.insert(0, str(SCRIPTS))
        import capture_page
        clip = capture_page.clip_between({"x": 100, "y": 500, "w": 800, "h": 60}, {"x": 100, "y": 700, "w": 800, "h": 40})
        self.assertEqual(clip, {"x": 82, "y": 482, "width": 836, "height": 262})
        # A sentence at the very edge is grown by the margin but kept within the image.
        self.assertEqual(capture_page.fraction({"x": 82, "y": 700, "w": 836, "h": 44}, clip), [0, 0.813, 1, 0.187])

    def test_without_playwright_explains_the_install(self):
        result = subprocess.run([sys.executable, str(SCRIPTS / "capture_page.py"), "https://example.com", "out.png",
                                 "--start", "a", "--end", "b"], capture_output=True)
        if result.returncode != 2:
            self.skipTest("playwright가 설치된 환경")
        self.assertIn("pip install playwright", result.stderr.decode("utf-8", "replace"))


class CliTest(DeckCase):
    def run_cli(self, *args, encoding=None):
        env = dict(os.environ)
        env.pop("PYTHONUTF8", None)
        env.pop("PYTHONIOENCODING", None)
        if encoding:
            env["PYTHONIOENCODING"] = encoding
        result = subprocess.run([sys.executable, str(CLI), *map(str, args)], capture_output=True, env=env)
        return result.returncode, result.stdout.decode("utf-8", "replace"), result.stderr.decode("utf-8", "replace")

    def test_new_build_and_pull(self):
        folder = self.dir / "새 덱 폴더"
        code, _, err = self.run_cli("new", folder)
        self.assertEqual(code, 0, err)
        deck = folder / "deck.yaml"
        code, out, err = self.run_cli("build", deck)
        self.assertEqual(code, 0, out + err)
        built = folder / "out" / "github-actions-intro.pptx"
        prs = Presentation(str(built))
        title = next(item for item in prs.slides[1].shapes if item.name.endswith(":title"))
        before = title.text_frame.text
        title.text_frame.paragraphs[0].runs[0].text = "수정한 제목"
        prs.save(str(built))
        original = deck.read_bytes()
        code, out, _ = self.run_cli("pull", built, deck)
        self.assertEqual(code, 0)
        self.assertIn(f"{before} → 수정한 제목", out)
        self.assertEqual(deck.read_bytes(), original)  # pull only reports; the source is edited on purpose afterwards
        self.assertEqual(self.run_cli("new", folder)[0], 2)
        self.assertEqual(deck.read_bytes(), original)

    @unittest.skipIf(os.name == "nt", "심볼릭 링크 생성 권한이 없는 Windows가 많습니다.")
    def test_new_refuses_symlinked_target(self):
        folder = self.dir / "링크 폴더"
        folder.mkdir()
        outside = self.dir / "outside.yaml"
        (folder / "deck.yaml").symlink_to(outside)
        code, _, _ = self.run_cli("new", folder)
        self.assertEqual(code, 2)
        self.assertFalse(outside.exists())

    def test_new_leaves_no_partial_file_on_failure(self):
        from unittest import mock
        sys.path.insert(0, str(SCRIPTS))
        import deck as cli
        folder = self.dir / "실패 폴더"
        with mock.patch.object(cli, "EXAMPLE", self.dir / "없는 예시.yaml"), self.assertRaises(OSError):
            cli.main(["new", str(folder)])
        self.assertFalse((folder / "deck.yaml").exists())
        self.assertEqual(self.run_cli("new", folder)[0], 0)

    def test_korean_output_on_legacy_console_and_exit_codes(self):
        deck = self.write(base_deck(points("s01", "왜 Container Apps인가?")))
        code, out, err = self.run_cli("check", deck, encoding="cp1252")
        self.assertEqual(code, 0, err)
        self.assertNotIn("Traceback", err)
        self.assertIn("제목이 문장", out)
        bad_theme = self.write(base_deck(points("s01", "주요 기능"), theme=[]), name="theme.yaml")
        code, _, err = self.run_cli("check", bad_theme)
        self.assertEqual(code, 2)
        self.assertIn("theme", err)
        from unittest import mock
        import subprocess
        sys.path.insert(0, str(SCRIPTS))
        import deck as cli
        with mock.patch.object(cli.render, "find_soffice", return_value="soffice"), \
                mock.patch.object(cli.render, "to_pdf", side_effect=subprocess.TimeoutExpired("soffice", 300)):
            self.assertEqual(cli.main(["render", str(self.dir / "x.pptx")]), 2)
        broken = self.dir / "broken.yaml"
        broken.write_text("slides: [", encoding="utf-8")
        code, _, err = self.run_cli("check", broken)
        self.assertEqual(code, 2)
        self.assertNotIn("Traceback", err)


if __name__ == "__main__":
    unittest.main()
