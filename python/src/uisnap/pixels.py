"""Image comparisons that tolerate antialiasing and one-pixel shifts."""

import numpy as np
from PIL import Image, ImageFilter


def lab(rgb):
    c = np.asarray(rgb, dtype=np.float32) / 255
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    m = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]], dtype=np.float32)
    xyz = c @ m.T / np.array([0.95047, 1, 1.08883], dtype=np.float32)
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], axis=-1)


def delta_e(a, b) -> float:
    return float(np.linalg.norm(lab(a[:3]) - lab(b[:3])))


def mismatch(a: Image.Image, b: Image.Image, radius=1, threshold=32, blur=False) -> int:
    """Count pixels of one image with no counterpart within `radius` pixels in the other.

    `blur` cancels sub-pixel positioning, which spreads a thin line over two pixels.
    """
    if blur:
        a, b = (im.filter(ImageFilter.BoxBlur(1)) for im in (a, b))
    size = 2 * radius + 1

    def outside(x, y):
        low = np.asarray(y.filter(ImageFilter.MinFilter(size)), dtype=np.int16)
        high = np.asarray(y.filter(ImageFilter.MaxFilter(size)), dtype=np.int16)
        x = np.asarray(x, dtype=np.int16)
        return np.maximum(x - high, low - x).max(axis=-1) > threshold

    return int((outside(a, b) | outside(b, a)).sum())


def palette(image):
    """Distinct colors and their pixel counts: an interface has few, so later steps stay cheap."""
    counts, colors = zip(*image.getcolors(image.width * image.height))
    return np.array(colors, dtype=np.uint8), np.array(counts)


def dominant(image):
    """Most frequent color and the share of pixels close to it."""
    colors, counts = palette(image)
    codes = (colors >> 3).astype(np.int32) @ np.array([1024, 32, 1])
    group = codes == np.bincount(codes, weights=counts).argmax()
    color = colors[group][counts[group].argmax()]
    return color, share(image, color)


def _far(colors, color):
    return np.linalg.norm(lab(colors) - lab(color), axis=-1)


def share(image, color, limit=3.0) -> float:
    colors, counts = palette(image)
    return float(counts[_far(colors, color) <= limit].sum() / counts.sum())


def ink(image, background) -> int:
    """Number of pixels that clearly stand out from the background: the drawing itself."""
    colors, counts = palette(image)
    return int(counts[_far(colors, background) > 15].sum())


def ink_color(image, background):
    """Color of the drawing, read on its most contrasted quarter, where strokes are solid."""
    colors, counts = palette(image)
    far = _far(colors, background)
    drawn = far > 15
    if counts[drawn].sum() <= 20:
        return None
    order = np.argsort(-far[drawn])
    colors, counts = colors[drawn][order], counts[drawn][order]
    solid = np.cumsum(counts) - counts < counts.sum() / 4
    return colors[solid][counts[solid].argmax()]
