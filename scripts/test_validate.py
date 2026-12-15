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
