import os
import subprocess
import sys
import unittest

from pptx import Presentation

from helpers import SCRIPTS, DeckCase, base_deck, points

CLI = SCRIPTS / "deck.py"


class CliTest(DeckCase):
    def run_cli(self, *args, encoding=None):
        env = dict(os.environ)
        env.pop("PYTHONUTF8", None)
        if encoding:
            env["PYTHONIOENCODING"] = encoding
        result = subprocess.run([sys.executable, str(CLI), *map(str, args)], capture_output=True, env=env)
        return result.returncode, result.stdout.decode("utf-8", "replace"), result.stderr.decode("utf-8", "replace")

    def test_new_example_builds_cleanly_and_is_not_overwritten(self):
        folder = self.dir / "새 덱 폴더"
        code, out, err = self.run_cli("new", folder)
        self.assertEqual(code, 0, err)
        deck = folder / "deck.yaml"
        original = deck.read_bytes()
        code, out, err = self.run_cli("build", deck)
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("[error]", out)
        built = folder / "out" / "github-actions-intro.pptx"
        self.assertTrue(built.is_file())
        self.assertGreater(len(Presentation(str(built)).slides), 5)
        code, _, err = self.run_cli("new", folder)
        self.assertEqual(code, 2)
        self.assertEqual(deck.read_bytes(), original)

    def test_check_reports_rule_errors_with_exit_1(self):
        deck = self.write(base_deck(points("s01", "왜 Container Apps인가?")))
        code, out, _ = self.run_cli("check", deck)
        self.assertEqual(code, 1)
        self.assertIn("[error] s01 title", out)

    def test_broken_yaml_exits_2(self):
        broken = self.dir / "deck.yaml"
        broken.write_text("slides: [", encoding="utf-8")
        code, _, err = self.run_cli("check", broken)
        self.assertEqual(code, 2)
        self.assertIn("YAML", err)

    def test_korean_output_survives_legacy_console_encoding(self):
        deck = self.write(base_deck(points("s01", "왜 Container Apps인가?")))
        code, out, err = self.run_cli("check", deck, encoding="cp1252")
        self.assertEqual(code, 1)
        self.assertNotIn("Traceback", err)
        self.assertIn("제목이 문장", out)

    def test_pull_lists_powerpoint_edits(self):
        deck = self.write(base_deck(points("s01", "주요 기능")))
        code, _, err = self.run_cli("build", deck, "-o", self.dir / "결과.pptx")
        self.assertEqual(code, 0, err)
        prs = Presentation(str(self.dir / "결과.pptx"))
        title = next(shape for shape in prs.slides[0].shapes if shape.name == "s01:title")
        title.text_frame.paragraphs[0].runs[0].text = "핵심 기능"
        prs.save(str(self.dir / "결과.pptx"))
        code, out, _ = self.run_cli("pull", self.dir / "결과.pptx", deck)
        self.assertEqual(code, 0)
        self.assertIn("[changed] s01 title: 주요 기능 → 핵심 기능", out)


if __name__ == "__main__":
    unittest.main()
