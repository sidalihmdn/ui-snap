"""Turn a live Playwright page into a Capture: elements plus one small image each."""

import io
import time
from dataclasses import dataclass, field
from hashlib import blake2b
from pathlib import Path

from PIL import Image, ImageDraw

COLLECTOR = Path(__file__).with_name("collector.js").read_text(encoding="utf-8")
MAX_CROP_PIXELS = 4_000_000
BAND = 2000  # CSS pixels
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
    height: int | None = None  # native only: a web capture covers the whole page

    @property
    def key(self) -> str:
        return f"{self.width}x{self.height}" if self.height else str(self.width)


def capture(page, ignore=(), timeout=5.0) -> Capture:
    """Positions and pixels come from two calls, so retry until nothing moved in between."""
    page.evaluate(READY)
    deadline = time.monotonic() + timeout
    before = page.evaluate(COLLECTOR, [list(ignore), False])
    while True:
        shots = _shoot(page, before)
        after = page.evaluate(COLLECTOR, [list(ignore), False])
        moved = [{k: v for k, v in item.items() if k != "image"} for item in before["items"]] != after["items"]
        if not moved:
            # Occlusion is slow on long pages, so it runs once, on the settled screen.
            covered = page.evaluate(COLLECTOR, [list(ignore), True])["items"]
            if len(covered) == len(shots.items):
                for item, full in zip(shots.items, covered):
                    item.update({k: full[k] for k in ("cover", "coveredBy") if k in full})
                return shots
        if time.monotonic() > deadline:
            raise UnstableScreen(_unstable_message(before["items"], after["items"]))
        before = after


def _unstable_message(before, after):
    moving = [label(b) for a, b in zip(before, after) if {k: v for k, v in a.items() if k != "image"} != b][:5]
    detail = ", ".join(moving) or "le nombre d'éléments change"
    return f"Écran instable, à figer ou à passer dans ignore=[...] : {detail}"


def _shoot(page, data) -> Capture:
    """Screenshot band by band, so memory depends on BAND and not on the page length."""
    result = Capture(data["width"], data["items"])
    page_width, page_height = data["page"]
    todo = []
    for item in result.items:
        if item["kind"] == "box" or not item["visible"]:
            continue
        l, t, r, b = (round(v) for v in item["visible"])
        l, t, r, b = max(l, 0), max(t, 0), min(r, page_width), min(b, page_height)
        if r > l and b > t and (r - l) * (b - t) <= MAX_CROP_PIXELS:
            todo.append((t, b, l, r, item))
    todo.sort(key=lambda e: e[:2])
    while todo:
        top = todo[0][0]
        bottom = min(max(top + BAND, todo[0][1]), page_height)
        png = page.screenshot(full_page=True, scale="css", animations="disabled", caret="hide",
                              clip={"x": 0, "y": top, "width": page_width, "height": bottom - top})
        shot = Image.open(io.BytesIO(png)).convert("RGB")
        draw = ImageDraw.Draw(shot)
        for l, t, r, b in data["masks"]:
            l, t, r, b = map(round, (l, t, r, b))
            if r > l and b > t:
                draw.rectangle((l, t - top, r - 1, b - top - 1), fill=(255, 0, 255))  # Pillow paints the last row and column too
        later = []
        for entry in todo:
            t, b, l, r, item = entry
            if b > bottom:
                later.append(entry)
                continue
            crop = shot.crop((l, t - top, r, b - top))
            digest = blake2b(repr(crop.size).encode() + crop.tobytes(), digest_size=10).hexdigest()
            item["image"] = digest
            result.images[digest] = crop
        todo = later
    return result


KINDS = {"control": "bouton", "image": "image", "text": "texte", "box": "bloc"}
TAGS = {"a": "lien", "input": "champ", "textarea": "champ", "select": "liste", "svg": "icône",
        "Switch": "interrupteur", "TextField": "champ", "SecureTextField": "champ", "EditText": "champ"}


def label(item) -> str:
    noun = TAGS.get(item["tag"], KINDS[item["kind"]])
    name = item.get("name") or item.get("text") or item.get("testid") or (item.get("src") if item["tag"] == "img" else "")
    return f"{noun} « {name[:50]} »" if name else f"{noun} <{item['tag']}> ({item['path'] or 'racine'})"
