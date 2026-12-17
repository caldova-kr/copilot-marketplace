import argparse
import contextlib
import io
import os
import subprocess
import sys
import unittest
from unittest import mock

from pptx import Presentation

from helpers import SCRIPTS, DeckCase, base_deck, points

CLI = SCRIPTS / "deck.py"
sys.path.insert(0, str(SCRIPTS))
import deck as cli  # noqa: E402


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
        self.assertEqual(self.run_cli("new", folder)[0], 0)
        deck = folder / "deck.yaml"
        code, out, err = self.run_cli("build", deck)
        self.assertEqual(code, 0, out + err)
        built = folder / "out" / "github-actions-intro.pptx"
        prs = Presentation(str(built))
        title = next(item for item in prs.slides[1].shapes if item.name.endswith(":title"))
        before = title.text_frame.text
        title.text_frame.paragraphs[0].runs[0].text = "수정한 제목"
        prs.save(str(built))
        code, out, _ = self.run_cli("pull", built, deck)
        self.assertEqual(code, 0)
        self.assertIn(f"{before} → 수정한 제목", out)
        source = (folder / "deck.yaml").read_bytes()
        self.assertEqual(self.run_cli("new", folder)[0], 2)  # never overwrites an existing deck.yaml
        self.assertEqual((folder / "deck.yaml").read_bytes(), source)

    def test_build_fails_when_text_goes_missing(self):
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
            self.assertEqual(cli.cmd_build(argparse.Namespace(deck=str(path), output=None)), 1)
        self.assertIn("[error] s01 notes", output.getvalue())

    def test_bad_input_and_legacy_console_exit_cleanly(self):
        deck = self.write(base_deck(points("s01", "왜 Container Apps인가?")))
        code, out, err = self.run_cli("check", deck, encoding="cp1252")
        self.assertEqual(code, 0, err)
        self.assertNotIn("Traceback", err)
        for name, text in (("theme.yaml", None), ("broken.yaml", "slides: [")):
            path = self.dir / name
            if text is None:
                path = self.write(base_deck(points("s01", "주요 기능"), theme=[]), name=name)
            else:
                path.write_text(text, encoding="utf-8")
            code, out, err = self.run_cli("check", path)
            self.assertEqual(code, 2)
            self.assertNotIn("Traceback", out + err)
        (self.dir / "blocker").write_text("file", encoding="utf-8")
        code, out, err = self.run_cli("new", self.dir / "blocker" / "sub")
        self.assertEqual(code, 2)
        self.assertNotIn("Traceback", out + err)
        with mock.patch.object(cli.render, "find_soffice", return_value="soffice"), \
                mock.patch.object(cli.render, "to_pdf", side_effect=subprocess.TimeoutExpired("soffice", 300)):
            self.assertEqual(cli.main(["render", str(self.dir / "x.pptx")]), 2)


if __name__ == "__main__":
    unittest.main()
