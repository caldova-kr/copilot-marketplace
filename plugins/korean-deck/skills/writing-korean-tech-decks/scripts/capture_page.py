"""Capture the paragraphs of a web page around given sentences and print `highlights` for deck.yaml.

Optional helper. Needs `pip install playwright` and an installed Microsoft Edge or Google Chrome
(no separate browser download). Works the same on Windows and macOS.

    python capture_page.py URL assets/out.png --start "first sentence" --end "last sentence" \
        --highlight "sentence to box" [--highlight ...] [--width 1000] [--channel msedge|chrome]

The capture spans from the block containing --start to the block containing --end. Cookie banners,
headers and fixed bars are hidden. Each --highlight found inside the capture prints a box as fractions of the image; one that is missing
or outside is reported on stderr and left out, and the capture still succeeds.
"""
import argparse
import json
import sys
from pathlib import Path

BLOCKS = "p, li, tr, td, th, h1, h2, h3, h4, blockquote, figcaption, table, pre"

FIND_BLOCK = """
([text, tags]) => {
  const norm = s => s.replace(/\\s+/g, ' ');
  const hits = Array.from(document.querySelectorAll(tags))
    .filter(el => el.offsetParent !== null && el.innerText && norm(el.innerText).includes(text));
  if (!hits.length) return null;
  hits.sort((a, b) => a.innerText.length - b.innerText.length);
  // A table cell stands for its whole row, so the capture keeps every column.
  const block = hits[0].matches('td, th') ? hits[0].closest('tr') : hits[0];
  const r = block.getBoundingClientRect();
  return {x: r.x + window.scrollX, y: r.y + window.scrollY, w: r.width, h: r.height};
}
"""

FIND_TEXT = """
([text, tags]) => {
  // Box of the exact text (across links and other inline nodes) inside the smallest block holding it.
  const norm = s => s.replace(/\\s+/g, ' ');
  const hits = Array.from(document.querySelectorAll(tags))
    .filter(el => el.offsetParent !== null && el.innerText && norm(el.innerText).includes(text));
  if (!hits.length) return null;
  hits.sort((a, b) => a.innerText.length - b.innerText.length);
  const walker = document.createTreeWalker(hits[0], NodeFilter.SHOW_TEXT);
  const map = []; let flat = ''; let space = false;
  while (walker.nextNode()) {
    const node = walker.currentNode;
    for (let i = 0; i < node.data.length; i++) {
      if (/\\s/.test(node.data[i])) {
        if (space || !flat.length) continue;
        space = true; flat += ' ';
      } else {
        space = false; flat += node.data[i];
      }
      map.push([node, i]);
    }
  }
  const at = flat.indexOf(text);
  if (at < 0) return null;
  const range = document.createRange();
  range.setStart(map[at][0], map[at][1]);
  range.setEnd(map[at + text.length - 1][0], map[at + text.length - 1][1] + 1);
  const r = range.getBoundingClientRect();
  return {x: r.x + window.scrollX, y: r.y + window.scrollY, w: r.width, h: r.height};
}
"""

SPAN = """
([tags, top, bottom]) => {
  let left = Infinity, right = -Infinity;
  for (const el of document.querySelectorAll(tags)) {
    if (el.offsetParent === null) continue;
    const r = el.getBoundingClientRect();
    const y = r.y + window.scrollY;
    if (r.width && y < bottom && y + r.height > top) {
      left = Math.min(left, r.x + window.scrollX); right = Math.max(right, r.x + window.scrollX + r.width);
    }
  }
  return [left, right];
}
"""

HIDE = """
() => {
  // Known consent overlays and page chrome only; other cookie or banner bars are fixed or sticky and go below,
  // so body text that merely mentions cookies stays visible.
  const selectors = ['#onetrust-consent-sdk', 'header', 'nav', '[role="banner"]'];
  for (const sel of selectors) document.querySelectorAll(sel).forEach(el => el.style.setProperty('display', 'none', 'important'));
  document.querySelectorAll('*').forEach(el => {
    const position = getComputedStyle(el).position;
    if (position === 'fixed' || position === 'sticky') el.style.setProperty('display', 'none', 'important');
  });
}
"""


def clip_between(start, end, page, pad=18, bottom=4):
    """Page region from the start block to the end block, padded on the left, right and top, and kept inside the
    page so the screenshot isn't cut and highlight fractions match the image."""
    left = max(min(start["x"], end["x"]) - pad, 0)
    right = min(max(start["x"] + start["w"], end["x"] + end["w"]) + pad, page["w"])
    top = max(start["y"] - pad, 0)
    return {"x": left, "y": top, "width": right - left, "height": min(end["y"] + end["h"] + bottom, page["h"]) - top}


def fraction(box, clip, margin=5):
    """A page box grown by a margin and cut to the captured region, as [x, y, w, h] fractions of the image.
    None when the box lies outside the capture."""
    left = max(box["x"] - margin, clip["x"])
    top = max(box["y"] - margin, clip["y"])
    right = min(box["x"] + box["w"] + margin, clip["x"] + clip["width"])
    bottom = min(box["y"] + box["h"] + margin, clip["y"] + clip["height"])
    if right <= left or bottom <= top:
        return None
    x, y = round((left - clip["x"]) / clip["width"], 3), round((top - clip["y"]) / clip["height"], 3)
    # Rounded separately, x + w could pass 1 and the deck would reject the box; keep it inside.
    w = min(round((right - left) / clip["width"], 3), round(1 - x, 3))
    h = min(round((bottom - top) / clip["height"], 3), round(1 - y, 3))
    return [x, y, w, h]


def yaml_text(value):
    """A double-quoted scalar, so paths with '#' or ': ' paste into deck.yaml unchanged."""
    return json.dumps(value, ensure_ascii=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description="웹 문서 일부를 캡처하고 강조 상자 좌표를 출력합니다.")
    parser.add_argument("url")
    parser.add_argument("out", type=Path)
    parser.add_argument("--start", required=True, help="캡처를 시작할 문단에 있는 문장")
    parser.add_argument("--end", required=True, help="캡처를 끝낼 문단에 있는 문장")
    parser.add_argument("--highlight", action="append", default=[], help="강조할 문장(여러 번 지정 가능)")
    parser.add_argument("--width", type=int, default=1000, help="브라우저 폭(px)")
    parser.add_argument("--channel", default="msedge", help="설치된 브라우저: msedge 또는 chrome")
    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("playwright가 필요합니다: pip install playwright", file=sys.stderr)
        return 2
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel=args.channel)
        page = browser.new_page(viewport={"width": args.width, "height": 900}, device_scale_factor=2,
                                color_scheme="light")
        page.goto(args.url, wait_until="load", timeout=90000)
        page.wait_for_timeout(2500)
        page.evaluate(HIDE)
        start, end = (page.evaluate(FIND_BLOCK, [text, BLOCKS]) for text in (args.start, args.end))
        if not start or not end:
            print("시작 또는 끝 문장을 페이지에서 찾지 못했습니다.", file=sys.stderr)
            browser.close()
            return 1
        size = page.evaluate("[document.documentElement.scrollWidth, document.documentElement.scrollHeight]")
        # Blocks between the two ends may be wider (tables, code), so span all of them left to right.
        span = page.evaluate(SPAN, [BLOCKS, start["y"], end["y"] + end["h"]])
        clip = clip_between({**start, "x": min(start["x"], span[0]), "w": max(start["x"] + start["w"], span[1]) - min(start["x"], span[0])},
                            end, {"w": size[0], "h": size[1]})
        args.out.parent.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(args.out), clip=clip, full_page=True)
        highlights = []
        for text in args.highlight:
            box = page.evaluate(FIND_TEXT, [text, BLOCKS]) or page.evaluate(FIND_BLOCK, [text, BLOCKS])
            area = fraction(box, clip) if box else None
            if area:
                highlights.append({"box": area})
            elif box:
                print(f"강조할 문장이 캡처 범위 밖에 있습니다: {text}", file=sys.stderr)
            else:
                print(f"강조할 문장을 찾지 못했습니다: {text}", file=sys.stderr)
        browser.close()
    print(f"image: {yaml_text(args.out.as_posix())}")
    print("highlights:" if highlights else "highlights: []")
    for item in highlights:
        print(f"  - {json.dumps(item)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
