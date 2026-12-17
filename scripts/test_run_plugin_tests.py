import sys
import unittest
from pathlib import Path
from unittest import mock

import run_plugin_tests


class IsolationTest(unittest.TestCase):
    def test_each_plugin_gets_its_own_environment(self):
        calls = []

        def record(command, cwd):
            calls.append((Path(cwd).name, [str(part) for part in command]))
            return mock.Mock(returncode=0)

        folders = [Path("labs/one"), Path("labs/two")]
        with mock.patch.object(run_plugin_tests, "plugins", return_value=folders), \
                mock.patch.object(run_plugin_tests.subprocess, "run", side_effect=record), \
                mock.patch.object(run_plugin_tests, "ROOT", Path(".")), \
                mock.patch.object(Path, "is_file", return_value=True), \
                mock.patch.object(sys, "argv", ["run_plugin_tests.py"]):
            self.assertEqual(run_plugin_tests.main(), 0)
        pythons = {}
        for name, command in calls:
            if command[1:3] == ["-m", "venv"]:
                self.assertEqual(command[0], sys.executable)
                continue
            pythons.setdefault(name, set()).add(command[0])
        # Every step of a plugin runs in one environment, and no two plugins share it or the runner's Python.
        self.assertEqual({name: len(paths) for name, paths in pythons.items()}, {"one": 1, "two": 1})
        self.assertNotEqual(pythons["one"], pythons["two"])
        self.assertNotIn(sys.executable, pythons["one"] | pythons["two"])


if __name__ == "__main__":
    unittest.main()
