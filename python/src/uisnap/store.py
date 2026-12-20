"""Reference files: one readable JSON and one image folder per screen and platform."""

import json
from pathlib import Path

from PIL import Image

from .capture import Capture

VERSION = 1


class Store:
    def __init__(self, folder: Path, name: str):
        if not name or not all(c.isalnum() or c in "-_" for c in name):
            raise ValueError(f"Nom d'écran invalide : {name!r} (lettres, chiffres, - et _ uniquement)")
        self.path = folder / f"{name}.json"
        self.images = folder / name
        self.env: dict = {}
        self.captures: dict[str, Capture] = {}
        if self.path.exists():
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if data["version"] != VERSION:
                raise ValueError(f"{self.path} : format {data['version']}, attendu {VERSION}. Régénérer la référence.")
            self.env = data["env"]
            for key, items in data["captures"].items():
                width, _, height = key.partition("x")
                self.captures[key] = Capture(int(width), items, height=int(height) if height else None)

    def nearest(self, current: Capture, breakpoints: list[int]) -> Capture | None:
        """Closest reference in the same breakpoint range: another range may have another layout."""
        def zone(w):
            return sum(w >= b for b in breakpoints)
        same = [c for c in self.captures.values() if zone(c.width) == zone(current.width)]
        return min(same, key=lambda c: (abs(c.width - current.width), abs((c.height or 0) - (current.height or 0))), default=None)

    def load_image(self, digest: str) -> Image.Image:
        return Image.open(self.images / f"{digest}.png").convert("RGB")

    def delete(self):
        for file in [*self.images.glob("*.png"), self.path]:
            file.unlink(missing_ok=True)

    def save(self, capture: Capture, env: dict):
        self.captures[capture.key] = capture
        self.env = env
        self.images.mkdir(parents=True, exist_ok=True)
        for digest, image in capture.images.items():
            target = self.images / f"{digest}.png"
            if not target.exists():
                image.save(target, optimize=True)
        # One element per line: a changed color shows as one changed line in a pull request.
        dump = lambda v: json.dumps(v, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        blocks = [f'"{w}":[\n' + ",\n".join(map(dump, c.items)) + "\n]" for w, c in sorted(self.captures.items(), key=lambda e: (e[1].width, e[1].height or 0))]
        self.path.write_text(
            f'{{"version":{VERSION},\n"env":{dump(env)},\n"captures":{{\n' + ",\n".join(blocks) + "\n}}\n", encoding="utf-8")
        used = {item.get("image") for c in self.captures.values() for item in c.items}
        for file in self.images.glob("*.png"):
            if file.stem not in used:
                file.unlink()
