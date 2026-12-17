"""Build representative decks for Office validation and render checks: python tests/samples.py <out-dir>."""
import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parent))
import shutil
import sys
from pathlib import Path

import yaml
from pptx import Presentation

from helpers import SCRIPTS, all_kinds_deck

from deckkit import build, model

EXAMPLE = SCRIPTS.parent / "assets" / "example-deck.yaml"


def _build(deck_path: Path, out: Path) -> Path:
    deck = model.load_deck(deck_path)
    return build.build(deck, deck_path, out)


def make_samples(out_dir: Path) -> list:
    out_dir = Path(out_dir)
    work = out_dir / "src"
    work.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(EXAMPLE, work / "example.yaml")
    outputs = [_build(work / "example.yaml", out_dir / "example.pptx")]

    deck = all_kinds_deck(work)
    (work / "all-kinds.yaml").write_text(yaml.safe_dump(deck, allow_unicode=True, sort_keys=False), encoding="utf-8")
    outputs.append(_build(work / "all-kinds.yaml", out_dir / "all-kinds.pptx"))

    Presentation().save(str(work / "template.pptx"))
    deck["template"] = "template.pptx"
    (work / "templated.yaml").write_text(yaml.safe_dump(deck, allow_unicode=True, sort_keys=False), encoding="utf-8")
    outputs.append(_build(work / "templated.yaml", out_dir / "templated.pptx"))
    return outputs


if __name__ == "__main__":
    for path in make_samples(Path(sys.argv[1] if len(sys.argv) > 1 else "samples")):
        print(path)
