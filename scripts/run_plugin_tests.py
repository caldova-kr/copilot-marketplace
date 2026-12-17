"""Install each plugin's requirements, run its tests, and optionally build its sample Office files.

python scripts/run_plugin_tests.py [--samples OUT_DIR]
Each plugin gets its own temporary virtual environment, so a plugin can't pass on packages another one installed.
pip uses the machine's own configuration (pip.conf/pip.ini, PIP_INDEX_URL), so company package proxies keep working.
"""
import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def plugins():
    for area in ("labs", "plugins"):
        for folder in sorted((ROOT / area).glob("*")):
            if (folder / "tests").is_dir():
                yield folder


def run(command, folder) -> bool:
    print(f"$ {' '.join(map(str, command))}  ({folder.relative_to(ROOT)})", flush=True)
    return subprocess.run(command, cwd=folder).returncode == 0


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=Path, help="플러그인별 tests/samples.py 결과를 저장할 폴더")
    args = parser.parse_args()
    failed = []
    for folder in plugins():
        with tempfile.TemporaryDirectory(prefix="plugin-env-") as env:
            python = Path(env) / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
            steps = [[sys.executable, "-m", "venv", env]]
            if (folder / "requirements.txt").is_file():
                steps.append([python, "-m", "pip", "install", "-r", "requirements.txt"])
            steps.append([python, "-m", "unittest", "discover", "-s", "tests"])
            if args.samples and (folder / "tests" / "samples.py").is_file():
                # labs/foo and plugins/foo get separate folders.
                steps.append([python, "tests/samples.py", str((args.samples / folder.parent.name / folder.name).resolve())])
            if not all(run(step, folder) for step in steps):
                failed.append(folder.name)
    if failed:
        print(f"실패한 플러그인: {', '.join(failed)}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
