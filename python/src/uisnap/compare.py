"""Compare a reference with a capture that may have another width."""

from collections import Counter
from dataclasses import dataclass

from . import pixels
from .capture import Capture, label

COLOR_LIMIT = 3.0
SIDES = ("à gauche", "en haut", "à droite", "en bas")
EXACT_STYLES = {
    "radius": "arrondi", "shadow": "ombre", "border": "bordure", "clipPath": "découpe", "filter": "filtre",
    "bgImage": "image de fond", "font": "police", "weight": "graisse", "italic": "italique",
    "align": "alignement du texte", "transform": "casse", "decoration": "soulignement",
}
COLOR_STYLES = {"color": "couleur du contenu", "bg": "couleur de fond"}


@dataclass
class Issue:
    code: str
    message: str
    ref: dict | None = None
    cur: dict | None = None


def match(ref: list[dict], cur: list[dict]) -> dict[int, int]:
    """Map current index -> reference index, from the strongest identity to the weakest."""
    found: dict[int, int] = {}
    used: set[int] = set()

    def in_order(key):
        waiting: dict = {}
        for i, item in enumerate(ref):
            if i not in used and (k := key(item)) is not None:
                waiting.setdefault(k, []).append(i)
        for j, item in enumerate(cur):
            if j not in found and (k := key(item)) is not None and waiting.get(k):
                found[j] = waiting[k].pop(0)
                used.add(found[j])

    def words(item):
        return item.get("text") or item.get("name")

    in_order(lambda e: (e["tag"], e["testid"], words(e)) if e.get("testid") else None)
    # Rows of a native list share their ids: an id alone is an identity only when it is unique.
    counts = [Counter((e["tag"], e.get("testid")) for e in side) for side in (ref, cur)]
    in_order(lambda e: k if e.get("testid") and all(c[k := (e["tag"], e["testid"])] == 1 for c in counts) else None)
    in_order(lambda e: (e["tag"], words(e), e["parent"], e["path"]) if words(e) else None)
    in_order(lambda e: (e["tag"], words(e)) if words(e) else None)

    by_place: dict = {}
    for i, item in enumerate(ref):
        if i not in used:
            by_place.setdefault((item["kind"], item["parent"], item["path"]), []).append(i)
    for j, item in enumerate(cur):  # parents come first, so their match is already known
        if j in found:
            continue
        parent = found.get(item["parent"]) if item["parent"] >= 0 else -1
        if waiting := by_place.get((item["kind"], parent, item["path"])):
            found[j] = waiting.pop(0)
            used.add(found[j])
    return found


def compare(ref: Capture, cur: Capture, load_image) -> list[Issue]:
    same_width = ref.key == cur.key
    pairs = match(ref.items, cur.items)
    back = {i: j for j, i in pairs.items()}
    issues: list[Issue] = []
    flagged: dict[int, set[str]] = {}
    said: set[tuple[int, str]] = set()

    def add(code, message, i=None, j=None):
        # One bug on a container must not be repeated on everything inside it.
        parent = cur.items[j]["parent"] if j is not None else -1
        while code in ("opacity", "cover") and parent >= 0:
            if code in flagged.get(parent, ()):
                flagged.setdefault(j, set()).add(code)
                return
            parent = cur.items[parent]["parent"]
        parent = cur.items[j]["parent"] if j is not None else -1
        while code == "color" and parent >= 0:
            if (parent, message) in said:
                flagged.setdefault(j, set()).add(code)
                return
            parent = cur.items[parent]["parent"]
        if j is not None:
            flagged.setdefault(j, set()).add(code)
            said.add((j, message))
        item = cur.items[j] if j is not None else ref.items[i]
        issues.append(Issue(code, f"{label(item)} : {message}",
                            ref.items[i] if i is not None else None, cur.items[j] if j is not None else None))

    # Another screen height shows more or fewer rows: what follows the last common row is below the fold.
    def below(items, matched, k):
        return not same_width and items[k].get("pin") == "scroll" and not any(
            m > k and items[m].get("pin") == "scroll" for m in matched)

    for i, item in enumerate(ref.items):
        if i not in back and not below(ref.items, back, i) and (item["parent"] < 0 or item["parent"] in back):
            add("missing", "absent ou invisible", i=i)
    for j, item in enumerate(cur.items):
        if j not in pairs and not below(cur.items, pairs, j) and (item["parent"] < 0 or item["parent"] in pairs):
            add("added", "nouvel élément, absent de la référence", j=j)

    for j, i in sorted(pairs.items()):
        _check_element(ref.items[i], cur.items[j], same_width, lambda c, m: add(c, m, i, j))
    _check_layout(ref.items, cur.items, back, same_width, add)

    # Deepest first: an icon reports its own change, then the button around it stays silent.
    for j, i in sorted(pairs.items(), reverse=True):
        a, b = ref.items[i], cur.items[j]
        if a.get("image") and b.get("image") and a["image"] != b["image"]:
            inherited, parent = False, b["parent"]
            while parent >= 0:
                inherited |= bool(flagged.get(parent, set()) & {"color", "opacity", "cover", "cut"})
                parent = cur.items[parent]["parent"]
            known = bool(flagged.get(j))
            if not same_width and (a.get("partial") or b.get("partial")):
                continue  # cut by the scrolling area, not at the same place
            if not flagged.get(j, set()) & {"cut", "cover", "broken", "text"}:
                message = _check_pixels(a, b, load_image(a["image"]), cur.images[b["image"]], same_width, inherited or known)
                if message:
                    add("pixels", message, i, j)
        if flagged.get(j) and b["parent"] >= 0:
            flagged.setdefault(b["parent"], set()).add("child")
    return issues


def _color_changed(a, b, limit=COLOR_LIMIT):
    return abs(a[3] - b[3]) > 12 or (max(a[3], b[3]) > 0 and pixels.delta_e(a, b) > limit)


def _hex(c):
    return "#%02X%02X%02X" % tuple(c[:3]) + ("" if c[3] == 255 else f" ({c[3] / 255:.0%})")


def _check_element(a, b, same_width, add):
    for key, what in (("cut", "coupé"), ("textCut", "texte coupé")):
        if key not in a or key not in b:
            continue
        was_cut = max(a[key]) > 1
        lost = [(n - o, side) for o, n, side in zip(a[key], b[key], SIDES)
                if n > 1 and n - o > (2 if was_cut else 1) and (same_width or not was_cut)]
        if lost:
            add("cut", f"{what} de " + ", ".join(f"{px:.0f} px {side}" for px, side in lost))
            break
    if any(new and not old for old, new in zip(a.get("edges", ()), b.get("edges", ()))):
        add("cut", "collé au bord de l'écran, probablement coupé")
    if b["cover"] - a["cover"] > 0.1:
        add("cover", f"recouvert à {b['cover']:.0%} par « {b['coveredBy']} »")
    if b.get("broken") and not a.get("broken"):
        add("broken", "image non chargée")
    if "stretch" in a and "stretch" in b and abs(b["stretch"] / a["stretch"] - 1) > 0.03:
        add("shape", "image déformée")
    if a.get("text") != b.get("text"):
        add("text", f"texte « {a.get('text') or ''} » devenu « {b.get('text') or ''} »")
    if a.get("checked") != b.get("checked"):
        add("state", "case cochée ou décochée")

    sa, sb = a["style"], b["style"]
    for key, what in COLOR_STYLES.items():
        if key not in sa or key not in sb or (
                key == "color" and (a.get("text") != b.get("text") or not (a.get("text") or sa.get("measured")))):
            continue
        # A color read on pixels depends a little on glyph smoothing.
        if _color_changed(sa[key], sb[key], 10 if key == "color" and sa.get("measured") else COLOR_LIMIT):
            add("color", f"{what} {_hex(sa[key])} devenue {_hex(sb[key])}")
    if sa.get("border") == sb.get("border") and any(
            x and _color_changed(x, y) for x, y in zip(sa.get("borderColor", ()), sb.get("borderColor", ()))):
        add("color", "couleur de bordure modifiée")
    if abs(sa.get("opacity", 1) - sb.get("opacity", 1)) > 0.03:
        add("opacity", f"opacité {sa['opacity']} devenue {sb['opacity']}")
    pa, pb = a.get("paint", []), b.get("paint", [])
    if len(pa) == len(pb) and any(_color_changed(x, y) for x, y in zip(pa, pb)):
        add("color", f"couleur {', '.join(map(_hex, pa))} devenue {', '.join(map(_hex, pb))}")
    for key, what in EXACT_STYLES.items():
        if sa.get(key) != sb.get(key) and not (key in ("font",) and not a.get("text")):
            add("shape", f"{what} « {sa.get(key)} » devenu « {sb.get(key)} »")
    if "fontSize" in sa and "fontSize" in sb:
        ratio = sb["fontSize"] / sa["fontSize"] if sa["fontSize"] else 1
        if abs(ratio - 1) > (0.02 if same_width else 0.25):
            add("size", f"taille du texte {sa['fontSize']:g} px devenue {sb['fontSize']:g} px")

    if same_width and not b["children"] and a.get("text") == b.get("text"):
        (wa, ha), (wb, hb) = _size(a), _size(b)
        if abs(wa - wb) > 2 or abs(ha - hb) > 2:
            add("size", f"taille {wa:.0f}×{ha:.0f} devenue {wb:.0f}×{hb:.0f}")


def _size(item):
    l, t, r, b = item["rect"]
    return r - l, b - t


def _relation(a, b):
    """Where `a` stands relative to `b`."""
    al, at, ar, ab = a["rect"]
    bl, bt, br, bb = b["rect"]
    if ab <= bt + 1:
        return "above"
    if bb <= at + 1:
        return "below"
    if ar <= bl + 1:
        return "left"
    if br <= al + 1:
        return "right"
    return "overlap"


RELATION = {"above": "au-dessus de", "below": "en dessous de", "left": "à gauche de", "right": "à droite de",
            "overlap": "superposé à"}


def _check_layout(ref, cur, back, same_width, add):
    previous: dict[int, int] = {}
    for i, b in enumerate(ref):
        if i not in back:
            continue
        p = previous.get(b["parent"])
        previous[b["parent"]] = i
        if p is None:
            continue
        a, a2, b2 = ref[p], cur[back[p]], cur[back[i]]
        # Fixed elements follow the screen, not the page; text flowing over several lines has no stable box.
        flowing = not same_width and any(e.get("fragmented") for e in (a, b, a2, b2))
        if flowing or a.get("pin") != b.get("pin"):
            continue
        old, new = _relation(a, b), _relation(a2, b2)
        wrapped = not same_width and b.get("wraps") and {old, new} == {"left", "above"}
        if old != new:
            if not wrapped:
                add("layout", f"était {RELATION[old]} {label(b2)}, maintenant {RELATION[new]}", p, back[p])
            continue
        if old == "overlap":
            continue
        axis = 0 if old in ("above", "below") else 1
        first, second = (a, b) if old in ("above", "left") else (b, a)
        first2, second2 = (a2, b2) if old in ("above", "left") else (b2, a2)
        near, far = (1, 3) if axis == 0 else (0, 2)
        if same_width:
            gap = second["rect"][near] - first["rect"][far]
            gap2 = second2["rect"][near] - first2["rect"][far]
            if abs(gap - gap2) > 2:
                add("layout", f"espace avec {label(b2)} de {gap:.0f} px devenu {gap2:.0f} px", p, back[p])
                continue
            shifts = [(b2["rect"][k] - a2["rect"][k]) - (b["rect"][k] - a["rect"][k]) for k in (axis, axis + 2)]
            if min(map(abs, shifts)) > 2 and a.get("text") == a2.get("text") and b.get("text") == b2.get("text"):
                add("layout", f"décalé de {shifts[0]:.0f} px par rapport à {label(a2)}", i, back[i])
                continue
        offsets, offsets2 = _offsets(a, b, axis), _offsets(a2, b2, axis)
        aligned = [k for k, v in enumerate(offsets) if v <= 1]
        if not same_width and any(e.get("text", e.get("name")) and abs(_size(e)[1] - _size(e2)[1]) > 2
                                  for e, e2 in ((a, a2), (b, b2))):
            continue  # text wrapped differently: its right edge and center mean nothing
        if aligned and not (b.get("wraps") and not same_width) and all(offsets2[k] > 2 for k in aligned):
            add("layout", f"n'est plus aligné avec {label(b2)}", p, back[p])


def _offsets(a, b, axis):
    (a0, a1), (b0, b1) = (a["rect"][axis::2], b["rect"][axis::2])
    return abs(a0 - b0), abs((a0 + a1) - (b0 + b1)) / 2, abs(a1 - b1)


def _inside(image, item):
    """Drop the border: its pixel count grows with the box, the text does not."""
    border = item["style"].get("border", [0])
    edge = round(max(border)) + 1 if any(border) else 0
    if 2 * edge >= min(image.size):
        return image
    return image.crop((edge, edge, image.width - edge, image.height - edge))


def _check_pixels(a, b, old, new, same_width, only_blank) -> str | None:
    background, old_share = pixels.dominant(old)
    plain = old_share > 0.2  # photos and gradients have no meaningful background
    # The box of a text flowing over several lines also contains its neighbors.
    flowing = not same_width and bool(a.get("fragmented") or b.get("fragmented"))
    before = after = 0
    if plain and a["kind"] != "control" or a.get("text"):
        before, after = pixels.ink(old, background), pixels.ink(new, pixels.dominant(new)[0])
        if before > 8 and after < (1 if flowing else before * 0.1):
            return "n'est plus affiché : zone vide à l'image"
    if only_blank or flowing:
        return None
    if plain and pixels.share(new, background) < old_share * 0.4:
        color = pixels.dominant(new)[0]
        return "couleur affichée #%02X%02X%02X devenue #%02X%02X%02X" % (*map(int, background), *map(int, color))

    (w, h), (w2, h2) = old.size, new.size
    decorated = a["style"].get("bg", [0] * 4)[3] > 0 or any(a["style"].get("border", ()))
    same_size = abs(w - w2) <= 1 and abs(h - h2) <= 1
    if a.get("text") and not same_width:
        # Words, font and colors are already compared exactly. Glyph smoothing depends on the position,
        # so only check that the same amount of text is drawn.
        before, after = (pixels.ink(_inside(im, e), background) for im, e in ((old, a), (new, b)))
        if before > 30 and plain and not 0.6 < after / before < 1.7:
            return f"texte affiché à {after / before:.0%} de la référence"
        # A native icon button only exposes its label: the drawing itself must be checked too.
        if same_size and a["kind"] == "control" and a["style"].get("measured"):
            size = (min(w, w2), min(h, h2))
            wrong = pixels.mismatch(old.crop((0, 0, *size)), new.crop((0, 0, *size)), blur=True)
            if wrong > max(4, size[0] * size[1] * 0.02):
                return f"rendu différent ({wrong} pixels)"
    elif b["children"] and not same_width:
        pass  # each child is compared on its own
    elif same_size:
        size = (min(w, w2), min(h, h2))
        wrong = pixels.mismatch(old.crop((0, 0, *size)), new.crop((0, 0, *size)), blur=not same_width)
        limit = max(4, size[0] * size[1] * (0.002 if same_width else min(0.05, 20 / (size[0] * size[1]) + 0.002)))
        # The source changed too: two clues agree, so any visible difference counts.
        if wrong > (0 if a.get("src") != b.get("src") else limit):
            return f"rendu différent ({wrong} pixels)"
    elif a["kind"] == "image":
        if abs((w / h) / (w2 / h2) - 1) < 0.05:
            size = (min(w, w2), min(h, h2))
            wrong = pixels.mismatch(old.resize(size), new.resize(size), radius=2, threshold=48)
            if wrong > max(6, size[0] * size[1] * 0.01):
                return f"dessin différent ({wrong} pixels)"
        elif a.get("src") != b.get("src"):
            return f"image « {a.get('src')} » devenue « {b.get('src')} »"
    if not same_width and a["kind"] == "control" and decorated:
        s = min(12, h // 3, h2 // 3, w // 4, w2 // 4)
        for x, y, side in ((0, 0, "haut gauche"), (1, 0, "haut droit"), (0, 1, "bas gauche"), (1, 1, "bas droit")):
            if s < 6:
                break
            corners = [im.crop((x * (im.width - s), y * (im.height - s), x * (im.width - s) + s, y * (im.height - s) + s))
                       for im in (old, new)]
            # Rounding a stretched box to whole pixels can move its corner by up to two pixels.
            if (wrong := pixels.mismatch(*corners, radius=2, threshold=64)) > s * s * 0.1:
                return f"coin {side} différent ({wrong} pixels)"
    return None
