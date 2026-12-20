"""Turn a native Appium session (iOS or Android) into a Capture.

Appium gives positions and texts but no style, so colors are measured on the screenshot.
Coordinates are points (iOS) or dp (Android), which makes screens of different densities comparable.
"""

import io
import re
import time
import xml.etree.ElementTree as ET
from hashlib import blake2b

from PIL import Image, ImageDraw

from . import pixels
from .capture import Capture, UnstableScreen, _unstable_message

IOS = {
    **dict.fromkeys(("Button", "TextField", "SecureTextField", "SearchField", "TextView", "Switch", "Slider", "Link",
                     "Stepper", "Picker", "PickerWheel", "MenuItem"), "control"),
    **dict.fromkeys(("Image", "Icon", "Map"), "image"),
    "StaticText": "text",
}
ANDROID_CONTROL = re.compile(r"(Button|EditText|AutoCompleteTextView|CheckBox|Switch|SwitchCompat|SwitchMaterial|Spinner|SeekBar|Chip)$")
SCROLLERS = re.compile(r"(ScrollView|Table|CollectionView|RecyclerView|ListView|GridView|ViewPager2?)$")


def is_native(driver) -> bool:
    return hasattr(driver, "page_source") and hasattr(driver, "capabilities")


def platform_of(driver) -> str:
    return driver.capabilities["platformName"].lower()


def capture_native(driver, ignore=(), timeout=10.0) -> Capture:
    context = getattr(driver, "current_context", None) or "NATIVE_APP"
    if context != "NATIVE_APP":
        raise ValueError(f"Contexte {context} : revenir à NATIVE_APP avant check().")
    scale, screen, bars = _geometry(driver)
    ignore = set(ignore)
    start = time.monotonic()
    items, masks = _parse(driver, screen, scale, ignore)
    shot = _screenshot(driver, masks + bars, screen)
    while True:
        items2, masks2 = _parse(driver, screen, scale, ignore)
        shot2 = _screenshot(driver, masks2 + bars, screen)
        waited = time.monotonic() - start
        # A blinking cursor never settles: after 3 s, stable positions are enough.
        if items == items2 and (waited > 3 or shot == shot2):
            return _crop(items2, shot2, screen)
        if waited > timeout:
            raise UnstableScreen(_unstable_message(items, items2))
        items, masks, shot = items2, masks2, shot2


def _screenshot(driver, masks, screen):
    """Hide what may change (clock, ignored elements) before any comparison."""
    shot = Image.open(io.BytesIO(driver.get_screenshot_as_png())).convert("RGB")
    density = shot.width / screen[0]
    draw = ImageDraw.Draw(shot)
    for l, t, r, b in masks:
        if r > l and b > t:
            l, t, r, b = (round(v * density) for v in (l, t, r, b))
            draw.rectangle([l, t, r - 1, b - 1], fill=(255, 0, 255))  # Pillow paints the last row and column too
    return shot


def _geometry(driver):
    """Source units per point, screen size in points, and system bars to hide."""
    from selenium.common.exceptions import WebDriverException

    size = driver.get_window_size()
    ios = platform_of(driver) == "ios"
    scale = 1.0
    if not ios:
        dpi = driver.capabilities.get("deviceScreenDensity") or driver.execute_script("mobile: getDisplayDensity")
        scale = dpi / 160
    bars = []
    try:  # the clock and battery change by themselves
        if ios:
            bar = driver.execute_script("mobile: deviceScreenInfo")["statusBarSize"]
            bars.append([0, 0, bar["width"], bar["height"]])
        else:
            for bar in driver.execute_script("mobile: getSystemBars").values():
                if bar.get("visible"):
                    bars.append([v / scale for v in (bar["x"], bar["y"], bar["x"] + bar["width"], bar["y"] + bar["height"])])
    except WebDriverException:
        pass  # older drivers do not have these commands
    return scale, (round(size["width"] / scale), round(size["height"] / scale)), bars


def _intersect(a, b):
    r = [max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])]
    return r if r[2] - r[0] >= 0.5 and r[3] - r[1] >= 0.5 else None


def _parse(driver, screen, scale, ignore):
    ios = platform_of(driver) == "ios"
    items, masks = [], []
    full = [0, 0, *screen]

    def rect_of(node):
        if ios:
            x, y, w, h = (float(node.get(k) or 0) for k in ("x", "y", "width", "height"))
            return [x, y, x + w, y + h]
        numbers = re.findall(r"-?\d+", node.get("bounds") or "")
        return [round(int(n) / scale, 1) for n in numbers] if len(numbers) == 4 else [0, 0, 0, 0]

    def visit(node, parent, path, scroller):
        kind = node.get("type", node.tag).removeprefix("XCUIElementType") if ios else (node.get("class") or node.tag)
        if kind in ("StatusBar", "Keyboard"):
            return
        rect = rect_of(node)
        identifier, name, text = _words_ios(node, kind) if ios else _words_android(node)
        if ignore & {identifier, name, node.get("resource-id")} - {"", None}:
            masks.append(rect)
            return
        role = IOS.get(kind) if ios else _role_android(node, kind, name, text)
        shown = node.get("visible", "true") == "true" if ios else node.get("displayed", "true") == "true"
        visible = _intersect(rect, full)
        if role and shown and visible and (rect[2] - rect[0]) * (rect[3] - rect[1]) > 4:
            cut = [0, 0, 0, 0]
            cut[0], cut[2] = max(0, -rect[0]), max(0, rect[2] - screen[0])
            if not scroller:
                cut[1], cut[3] = max(0, -rect[1]), max(0, rect[3] - screen[1])
            elif scroller[1]:
                cut[0] = cut[2] = 0
            item = {"kind": role, "tag": kind.split(".")[-1], "parent": parent, "path": ">".join(path), "rect": rect,
                    "cut": [round(c, 1) for c in cut], "cover": 0, "children": False, "wraps": False, "style": {}}
            if scroller:
                item["pin"] = "scroll"
                inside = _intersect(visible, scroller[0])
                if not inside:
                    return
                visible = inside
                if visible[1] <= scroller[0][1] + 1 or visible[3] >= scroller[0][3] - 1:
                    item["partial"] = True
            item["visible"] = visible
            if not ios:  # Android already trims the box: touching the screen edge is the only clue left
                item["edges"] = [rect[0] <= 0, rect[2] >= screen[0]]
            if identifier:
                item["testid"] = identifier
            if name:
                item["name"] = name[:80]
            if text:
                item["text"] = text
            if ios and kind == "Switch":
                item["checked"] = node.get("value") == "1"
            elif not ios and node.get("checkable") == "true":
                item["checked"] = node.get("checked") == "true"
            if parent >= 0:
                items[parent]["children"] = True
            items.append(item)
            parent, path = len(items) - 1, []
        if SCROLLERS.search(kind) and (area := _intersect(rect, full)):
            outside = any(r[0] >= area[2] or r[2] <= area[0] for r in map(rect_of, node.iter()) if r[2] - r[0] > 1)
            scroller = (area, outside)
        counts: dict = {}
        for child in node:
            short = (child.get("type") or child.get("class") or child.tag).removeprefix("XCUIElementType").split(".")[-1]
            counts[short] = counts.get(short, 0) + 1
            visit(child, parent, [*path, f"{short}:{counts[short]}"], scroller)

    visit(ET.fromstring(driver.page_source.encode("utf-8")), -1, [], None)
    return items, masks


def _clean(value):
    return re.sub(r"\s+", " ", value or "").strip()


def _words_ios(node, kind):
    name, label, value = (_clean(node.get(k)) for k in ("name", "label", "value"))
    identifier = name if name != label and name != value else ""
    if kind == "SecureTextField":
        return identifier, label, ""
    if kind in ("TextField", "TextView", "SearchField"):
        return identifier, label, value or label
    return identifier, label, "" if kind in ("Switch", "Slider", "Image", "Icon") else label or value


def _words_android(node):
    identifier = (node.get("resource-id") or "").split("/")[-1]
    text = "" if node.get("password") == "true" else _clean(node.get("text"))
    return identifier, _clean(node.get("content-desc")) or text, text


def _role_android(node, kind, name, text):
    if kind.endswith(("ImageView", "SurfaceView", "TextureView")):
        return "image"
    if ANDROID_CONTROL.search(kind) or node.get("clickable") == "true":
        return "control"
    if text:
        return "text"
    return "image" if name and len(node) == 0 else None  # Compose icon


def _crop(items, shot, screen) -> Capture:
    density = shot.width / screen[0]
    result = Capture(screen[0], items, height=screen[1])
    for item in items:
        sharp = shot.crop([round(v * density) for v in item["visible"]])
        if not sharp.width or not sharp.height:
            continue
        item["style"] = _measure(sharp, item, density)
        size = [max(1, round(item["visible"][k + 2]) - round(item["visible"][k])) for k in (0, 1)]
        crop = sharp.resize(size, Image.Resampling.BOX)
        digest = blake2b(repr(crop.size).encode() + crop.tobytes(), digest_size=10).hexdigest()
        item["image"] = digest
        result.images[digest] = crop
    return result


def _measure(image, item, density) -> dict:
    """Background and drawing colors, read at full resolution where strokes are solid."""
    style = {"measured": True}
    background, share = pixels.dominant(image)
    if share < 0.2:
        return style  # photo or gradient
    style["bg"] = [*map(int, background), 255]
    if item["kind"] == "image" and max(image.size) > 64 * density:
        return style
    if item["kind"] == "control":  # the page shows through rounded corners
        edge = round(min(12 * density, image.width / 4, image.height / 4))
        image = image.crop((edge, edge, image.width - edge, image.height - edge))
    color = pixels.ink_color(image, background)
    if color is not None:
        style["color"] = [*map(int, color), 255]
    return style
