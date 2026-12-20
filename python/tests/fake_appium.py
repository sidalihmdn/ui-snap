"""Fake Appium driver: draws a small app and describes it in the iOS or Android page source format.

It follows the documented formats of XCUITest and UiAutomator2. It does not replace a run on a device.
"""

import copy
import io
from xml.sax.saxutils import quoteattr

from PIL import Image, ImageDraw, ImageFont

IOS_TYPES = {"text": "StaticText", "button": "Button", "icon": "Button", "image": "Image", "switch": "Switch",
             "field": "TextField", "scroll": "ScrollView", "bar": "Other"}
ANDROID_TYPES = {"text": "android.widget.TextView", "button": "android.widget.Button", "icon": "android.widget.ImageButton",
                 "image": "android.widget.ImageView", "switch": "android.widget.Switch", "field": "android.widget.EditText",
                 "scroll": "androidx.recyclerview.widget.RecyclerView", "bar": "android.view.ViewGroup"}


def screen(width, height):
    """The healthy app, laid out for a given screen size in points."""
    rows = []
    for n, (name, price) in enumerate([("Lampe", "49 €"), ("Chaise", "89 €"), ("Table", "199 €"), ("Tapis", "75 €"),
                                       ("Miroir", "60 €"), ("Vase", "25 €"), ("Horloge", "45 €"), ("Plante", "15 €"),
                                       ("Cadre", "20 €"), ("Coussin", "18 €"), ("Rideau", "55 €"), ("Bougie", "9 €")]):
        y = 250 + n * 60
        rows.append(dict(kind="text", id="row_title", text=name, box=[16, y + 18, 90, 22], color="#222222"))
        rows.append(dict(kind="text", id="row_price", text=price, box=[width - 140, y + 18, 60, 22], color="#222222"))
        rows.append(dict(kind="switch", id="row_switch", label=f"Suivre {name}", on=n == 0, box=[width - 66, y + 14, 50, 30]))
    return [
        dict(kind="text", id="title", text="Boutique", box=[16, 64, 110, 30], color="#222222"),
        dict(kind="icon", id="menu", label="Menu", shape="burger", color="#222222", box=[width - 60, 58, 44, 44]),
        dict(kind="image", id="banner", label="Promo", color="#3366cc", box=[16, 110, width - 32, 80]),
        dict(kind="field", id="search", text="Rechercher", color="#555555", box=[16, 200, width - 32, 40]),
        dict(kind="scroll", id="list", box=[0, 250, width, height - 250 - 90], children=rows),
        dict(kind="button", id="pay", text="Payer", color="#ffffff", fill="#0055ff", box=[16, height - 76, width - 32, 50]),
    ]


def find(widgets, ident, n=0):
    flat = [w for top in widgets for w in (top, *top.get("children", ()))]
    return [w for w in flat if w["id"] == ident][n]


class FakeDriver:
    current_context = "NATIVE_APP"

    def __init__(self, platform, width, height, density, change=None):
        self.ios, self.size, self.density = platform == "iOS", (width, height), density
        self.capabilities = {"platformName": platform, "platformVersion": "1", "deviceScreenDensity": round(density * 160)}
        self.widgets = copy.deepcopy(screen(width, height))
        self.clock = 0
        if change:
            change(self.widgets, width)

    def get_window_size(self):
        k = 1 if self.ios else self.density
        return {"width": round(self.size[0] * k), "height": round(self.size[1] * k)}

    def execute_script(self, name):
        if name == "mobile: deviceScreenInfo":
            return {"statusBarSize": {"width": self.size[0], "height": 50}}
        bar = {"visible": True, "x": 0, "y": 0, "width": round(self.size[0] * self.density), "height": round(50 * self.density)}
        return {"statusBar": bar}

    @property
    def page_source(self):
        w, h = self.size
        body = "".join(self._xml(i, [0, 0, w, h]) for i in self.widgets)
        if self.ios:
            return (f'<?xml version="1.0" encoding="UTF-8"?><XCUIElementTypeApplication type="XCUIElementTypeApplication" name="Demo" '
                    f'label="Demo" visible="true" x="0" y="0" width="{w}" height="{h}">{body}</XCUIElementTypeApplication>')
        return f'<?xml version="1.0" encoding="UTF-8"?><hierarchy rotation="0">{body}</hierarchy>'

    def _xml(self, i, area):
        x, y, w, h = i["box"]
        l, t, r, b = max(x, area[0]), max(y, area[1]), min(x + w, area[2]), min(y + h, area[3])
        shown = r > l and b > t
        inner = "".join(self._xml(c, [l, t, r, b]) for c in i.get("children", ()))
        text, label = i.get("text", ""), i.get("label", "")
        if self.ios:
            kind = "XCUIElementType" + IOS_TYPES[i["kind"]]
            value = {"switch": "1" if i.get("on") else "0", "field": text}.get(i["kind"], "")
            return (f'<{kind} type="{kind}" name={quoteattr(i["id"])} label={quoteattr(label or text)} value={quoteattr(value)} '
                    f'enabled="true" visible="{str(shown).lower()}" x="{x}" y="{y}" width="{w}" height="{h}">{inner}</{kind}>')
        if not shown:
            return ""
        kind, k = ANDROID_TYPES[i["kind"]], self.density
        bounds = "[%d,%d][%d,%d]" % tuple(round(v * k) for v in (l, t, r, b))
        return (f'<{kind} class="{kind}" resource-id="demo:id/{i["id"]}" text={quoteattr(text)} content-desc={quoteattr(label)} '
                f'checkable="{str(i["kind"] == "switch").lower()}" checked="{str(bool(i.get("on"))).lower()}" displayed="true" '
                f'password="false" clickable="{str(i["kind"] in ("button", "icon", "switch")).lower()}" bounds="{bounds}">{inner}</{kind}>')

    def get_screenshot_as_png(self):
        k, (w, h) = self.density, self.size
        image = Image.new("RGB", (round(w * k), round(h * k)), "#ffffff")
        self.clock += 1
        ImageDraw.Draw(image).text((10 * k, 15 * k), f"9:{self.clock:02}", "#000000", ImageFont.load_default(14 * k))
        for i in self.widgets:
            self._draw(image, i)
        out = io.BytesIO()
        image.save(out, "PNG", compress_level=1)
        return out.getvalue()

    def _draw(self, image, i):
        k = self.density
        x, y, w, h = (round(v * k) for v in i["box"])
        tile = Image.new("RGB", (w, h), "#ffffff")
        d = ImageDraw.Draw(tile)
        kind, color = i["kind"], i.get("color")
        if kind == "scroll":
            for c in i["children"]:
                cx, cy, cw, ch = c["box"]
                self._draw(tile, {**c, "box": [cx - i["box"][0], cy - i["box"][1], cw, ch]})
        elif kind == "button":
            d.rounded_rectangle((0, 0, w - 1, h - 1), i.get("radius", 10) * k, i["fill"])
            d.text((w / 2, h / 2), i["text"], color, ImageFont.load_default(17 * k), anchor="mm")
        elif kind == "field":
            d.rounded_rectangle((0, 0, w - 1, h - 1), 8 * k, "#eeeeee")
            d.text((10 * k, h / 2), i["text"], color, ImageFont.load_default(16 * k), anchor="lm")
        elif kind == "text":
            d.text((0, h / 2), i["text"], color, ImageFont.load_default(17 * k), anchor="lm")
        elif kind == "switch":
            d.rounded_rectangle((0, 0, w - 1, h - 1), h / 2, "#34c759" if i["on"] else "#cccccc")
            cx = w - h / 2 if i["on"] else h / 2
            d.ellipse((cx - h * .4, h * .1, cx + h * .4, h * .9), "#ffffff")
        elif kind == "image":
            d.rectangle((0, 0, w, h), "#dde3f0")
            d.ellipse((w / 2 - h * .35, h * .15, w / 2 + h * .35, h * .85), color)
        elif i["shape"] == "burger":
            for n in (14, 21, 28):
                d.rectangle((11 * k, n * k, 33 * k, (n + 2) * k), color)
        elif i["shape"] == "cross":
            d.line((12 * k, 12 * k, 32 * k, 32 * k), color, round(2 * k))
            d.line((32 * k, 12 * k, 12 * k, 32 * k), color, round(2 * k))
        if i.get("veil"):
            tile = Image.blend(tile, Image.new("RGB", tile.size, "#ffffff"), 0.5)
        image.paste(tile, (x, y))
