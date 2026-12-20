"""Standalone HTML page showing each issue with its before and after images."""

import base64
import io
from html import escape

STYLE = """body{font:15px/1.5 system-ui;margin:2rem auto;max-width:70rem;padding:0 1rem;color:#1a1a1a;background:#fff}
table{border-collapse:collapse;width:100%}th,td{text-align:left;padding:.75rem;border-bottom:1px solid #ddd;vertical-align:top}
img{max-width:22rem;max-height:14rem;border:1px solid #bbb}"""


def _img(image, alt):
    if image is None:
        return "aucune image"
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return f'<img alt="{alt}" src="data:image/png;base64,{base64.b64encode(buffer.getvalue()).decode()}">'


def write(path, title, issues, load_image, current):
    def before(i):
        return load_image(i.ref["image"]) if i.ref and i.ref.get("image") else None

    def after(i):
        return current.images[i.cur["image"]] if i.cur and i.cur.get("image") else None

    rows = "".join(f"<tr><td>{escape(i.message)}</td><td>{_img(before(i), 'avant')}</td><td>{_img(after(i), 'après')}</td></tr>"
                   for i in issues)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f'<!doctype html><html lang="fr"><meta charset="utf-8"><title>{escape(title)}</title><style>{STYLE}</style>'
        f"<h1>{escape(title)}</h1><table><tr><th>Anomalie</th><th>Avant</th><th>Après</th></tr>{rows}</table></html>",
        encoding="utf-8")
