import importlib.util
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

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
        # A sentence outside the captured region has no box at all.
        self.assertIsNone(capture_page.fraction({"x": 82, "y": 900, "w": 300, "h": 30}, clip))
        self.assertEqual(capture_page.yaml_text("assets/review #1.png"), '"assets/review #1.png"')

    def test_without_playwright_explains_the_install(self):
        if importlib.util.find_spec("playwright") is not None:
            self.skipTest("playwright가 설치된 환경")
        result = subprocess.run([sys.executable, str(SCRIPTS / "capture_page.py"), "https://example.com", "out.png",
                                 "--start", "a", "--end", "b"], capture_output=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn("pip install playwright", result.stderr.decode("utf-8", "replace"))


class RenderPublishTest(DeckCase):
    def test_failed_publish_keeps_previous_images(self):
        sys.path.insert(0, str(SCRIPTS))
        import deck as cli
        out_dir = self.dir / "render"
        out_dir.mkdir()
        (out_dir / "slide-1.png").write_bytes(b"old")
        scratch = self.dir / "scratch"
        scratch.mkdir()
        (scratch / "slide-1.png").write_bytes(b"new1")
        (scratch / "slide-2.png").write_bytes(b"new2")
        real = Path.replace

        def flaky(source, target):
            if Path(source).name == "slide-2.png" and Path(source).parent == scratch:
                raise OSError("disk full")
            return real(source, target)

        with mock.patch.object(Path, "replace", flaky), self.assertRaises(OSError):
            cli.publish(scratch, out_dir, "deck.pdf")
        self.assertEqual(sorted(p.name for p in out_dir.iterdir()), ["slide-1.png"])
        self.assertEqual((out_dir / "slide-1.png").read_bytes(), b"old")
        cli.publish(scratch, out_dir, "deck.pdf")
        self.assertEqual((out_dir / "slide-2.png").read_bytes(), b"new2")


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
        self.assertIn("오류 0건", out)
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

    def test_build_fails_when_content_goes_missing(self):
        sys.path.insert(0, str(SCRIPTS))
        import argparse
        import contextlib
        import io

        import deck as cli
        path = self.write(base_deck(points("s01", "주요 기능")))
        real = cli.build.build

        def dropping(deck, deck_path, out):
            real(deck, deck_path, out)
            prs = Presentation(str(out))
            prs.slides[0].notes_slide.notes_text_frame.text = ""
            prs.save(str(out))
            return out

        output = io.StringIO()
        with mock.patch.object(cli.build, "build", dropping), contextlib.redirect_stdout(output):
            code = cli.cmd_build(argparse.Namespace(deck=str(path), output=None))
        self.assertEqual(code, 1)
        self.assertIn("[error] s01 notes: 생성된 PPT의 내용이 원고와 다릅니다", output.getvalue())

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
