import json
import tempfile
import unittest
from pathlib import Path

from validate import validate


class MarketplaceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "한글 경로"
        self.catalog = self.root / ".github/plugin/marketplace.json"
        self.catalog.parent.mkdir(parents=True)
        self.plugin = self.root / "labs/demo"
        self.plugin.mkdir(parents=True)
        self.manifest = {"name": "lab-demo", "version": "0.1.0", "description": "Demo"}
        self.entry = dict(self.manifest, source="./labs/demo")
        self.write_catalog(self.entry)
        (self.plugin / "plugin.json").write_text(json.dumps({
            "$schema": "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json",
            **self.manifest,
        }))
        (self.plugin / "README.md").write_text("Demo")

    def write_catalog(self, *entries):
        self.catalog.write_text(json.dumps({
            "name": "caldova", "owner": {"name": "caldova-kr"}, "plugins": entries,
        }))

    def test_allows_non_skill_plugins_and_multiple_skills(self):
        (self.plugin / "mcp.json").write_text('{"mcpServers": {}}')
        validate(self.root)
        for name, newline in (("one", "\r\n"), ("two", "\n")):
            folder = self.plugin / "skills" / name
            folder.mkdir(parents=True)
            text = f"---\nname: {name}\ndescription: >\n  Use when testing.\n---\n안녕하세요."
            (folder / "SKILL.md").write_bytes(text.replace("\n", newline).encode("utf-8"))
        validate(self.root)

    def test_rejects_duplicate_names_and_unlisted_plugins(self):
        self.write_catalog(self.entry, self.entry)
        with self.assertRaisesRegex(ValueError, "중복"):
            validate(self.root)
        self.write_catalog()
        with self.assertRaisesRegex(ValueError, "미등록"):
            validate(self.root)

    def test_rejects_invalid_sources_and_mismatched_versions(self):
        for source in ("./labs/../templates", "./labs/missing", "./plugins/demo"):
            self.write_catalog(dict(self.entry, source=source))
            with self.subTest(source=source), self.assertRaisesRegex(ValueError, "source"):
                validate(self.root)
        self.write_catalog(dict(self.entry, version="0.2.0"))
        with self.assertRaisesRegex(ValueError, "version"):
            validate(self.root)

    def test_rejects_missing_skill_and_broken_metadata(self):
        folder = self.plugin / "skills/hello"
        folder.mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, "SKILL.md"):
            validate(self.root)
        for fields in ("name: hello", "name: [", "name: other\ndescription: Demo"):
            (folder / "SKILL.md").write_text(f"---\n{fields}\n---\nSay hello.")
            with self.subTest(fields=fields), self.assertRaisesRegex(ValueError, "SKILL.md"):
                validate(self.root)

    def write_skill(self, plugin, name="hello", extra="", body="Say hello.", evals=None):
        folder = plugin / "skills" / name
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "SKILL.md").write_text(
            f"---\nname: {name}\ndescription: Greets the user. Use when testing.\n{extra}---\n{body}",
            encoding="utf-8")
        if evals is not None:
            (folder / "evals").mkdir(exist_ok=True)
            (folder / "evals" / "evals.json").write_text(json.dumps(evals), encoding="utf-8")
        return folder

    def test_rejects_agent_skills_spec_violations(self):
        cases = {
            "xml": ("hello", 'description: "<b>Greets</b>"\n'),
            "xml-underscore": ("hello", 'description: "<_internal>Greets</_internal>"\n'),
            "xml-combining": ("hello", 'description: "<a\u0301>Greets</a\u0301>"\n'),
            "xml-joiner": ("hello", 'description: "<\u200cfoo>Greets</\u200cfoo>"\n'),
            "reserved": ("claude-helper", ""),
            "compatibility": ("hello", f"compatibility: {'x' * 501}\n"),
            "metadata": ("hello", "metadata:\n  version: 1\n"),
        }
        for label, (name, extra) in cases.items():
            folder = self.write_skill(self.plugin, name, extra)
            if label.startswith("xml"):
                text = (folder / "SKILL.md").read_text(encoding="utf-8")
                (folder / "SKILL.md").write_text(text.replace("description: Greets the user. Use when testing.\n", ""),
                                                 encoding="utf-8")
            with self.subTest(label), self.assertRaisesRegex(ValueError, "SKILL.md"):
                validate(self.root)
            __import__("shutil").rmtree(folder)
        self.write_skill(self.plugin, extra="compatibility: Requires Python 3.9+\nlicense: MIT\nmetadata:\n  version: '1.0'\n")
        validate(self.root)

    def test_limits_skill_body_to_500_lines(self):
        folder = self.write_skill(self.plugin, body="line\n" * 501)
        with self.assertRaisesRegex(ValueError, "500"):
            validate(self.root)
        self.write_skill(self.plugin, body="line\n" * 500)
        validate(self.root)
        self.assertTrue(folder.exists())

    def test_stable_plugins_require_evals_but_labs_do_not(self):
        self.write_skill(self.plugin)
        validate(self.root)
        stable = self.root / "plugins/greeter"
        stable.mkdir(parents=True)
        (stable / "README.md").write_text("Greeter", encoding="utf-8")
        manifest = {"name": "greeter", "version": "1.0.0", "description": "Greeter"}
        (stable / "plugin.json").write_text(json.dumps({
            "$schema": "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json", **manifest}))
        self.write_catalog(self.entry, dict(manifest, source="./plugins/greeter"))
        self.write_skill(stable)
        with self.assertRaisesRegex(ValueError, "evals"):
            validate(self.root)
        for evals in ({"skill_name": "other", "evals": [{"id": 1, "prompt": "인사해 줘"}]},
                      {"skill_name": "hello", "evals": []},
                      {"skill_name": "hello", "evals": [{"id": 1, "prompt": " "}]}):
            self.write_skill(stable, evals=evals)
            with self.subTest(evals=evals), self.assertRaisesRegex(ValueError, "evals"):
                validate(self.root)
        self.write_skill(stable, evals={"skill_name": "hello", "evals": [
            {"id": 1, "prompt": "설치 확인 인사를 해 줘", "expected_output": "고정 인사 한 줄", "files": []}]})
        validate(self.root)
