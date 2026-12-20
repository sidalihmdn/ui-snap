"""Turn a live Playwright page into a Capture: elements plus one small image each."""

import io
import time
from dataclasses import dataclass, field
from hashlib import blake2b
from pathlib import Path

from PIL import Image, ImageDraw

COLLECTOR = Path(__file__).with_name("collector.js").read_text(encoding="utf-8")
MAX_CROP_PIXELS = 4_000_000
READY = """async () => {
  const limit = new Promise(r => setTimeout(r, 5000));
  const images = [...document.images].filter(i => !i.complete && i.loading !== 'lazy')
    .map(i => new Promise(r => { i.onload = i.onerror = r; }));
  await Promise.race([limit, Promise.all([document.fonts.ready, ...images])]);
}"""


class UnstableScreen(AssertionError):
    pass


@dataclass
class Capture:
    width: int
    items: list[dict]
    images: dict[str, Image.Image] = field(default_factory=dict)


def capture(page, ignore=(), timeout=5.0) -> Capture:
    """Positions and pixels come from two calls, so retry until nothing moved in between."""
    page.evaluate(READY)
    deadline = time.monotonic() + timeout
    before = page.evaluate(COLLECTOR, [list(ignore), False])
    while True:
        # shortcut: whole page decoded at once (3 bytes per CSS pixel), capture in bands if pages get very tall
        png = page.screenshot(full_page=True, scale="css", animations="disabled", caret="hide")
        after = page.evaluate(COLLECTOR, [list(ignore), False])
        if before == after:
            # Occlusion is slow on long pages, so it runs once, on the settled screen.
            full = page.evaluate(COLLECTOR, [list(ignore), True])
            if len(full["items"]) == len(after["items"]):
                return _crop(full, png)
        if time.monotonic() > deadline:
            raise UnstableScreen(_unstable_message(before["items"], after["items"]))
        before = after


def _unstable_message(before, after):
    moving = [label(b) for a, b in zip(before, after) if a != b][:5]
    detail = ", ".join(moving) or "le nombre d'éléments change"
    return f"Écran instable, à figer ou à passer dans ignore=[...] : {detail}"


def _crop(data, png) -> Capture:
    shot = Image.open(io.BytesIO(png)).convert("RGB")
    draw = ImageDraw.Draw(shot)
    for l, t, r, b in data["masks"]:
        if r > l and b > t:
            draw.rectangle((l, t, r, b), fill=(255, 0, 255))
    result = Capture(data["width"], data["items"])
    for item in result.items:
        if item["kind"] == "box" or not item["visible"]:
            continue
        l, t, r, b = (round(v) for v in item["visible"])
        l, t, r, b = max(l, 0), max(t, 0), min(r, shot.width), min(b, shot.height)
        if r <= l or b <= t or (r - l) * (b - t) > MAX_CROP_PIXELS:
            continue
        crop = shot.crop((l, t, r, b))
        digest = blake2b(repr(crop.size).encode() + crop.tobytes(), digest_size=10).hexdigest()
        item["image"] = digest
        result.images[digest] = crop
    return result


KINDS = {"control": "bouton", "image": "image", "text": "texte", "box": "bloc"}
TAGS = {"a": "lien", "input": "champ", "textarea": "champ", "select": "liste", "svg": "icône"}


def label(item) -> str:
    noun = TAGS.get(item["tag"], KINDS[item["kind"]])
    name = item.get("name") or item.get("text") or item.get("testid") or (item.get("src") if item["tag"] == "img" else "")
    return f"{noun} « {name[:50]} »" if name else f"{noun} <{item['tag']}> ({item['path'] or 'racine'})"
