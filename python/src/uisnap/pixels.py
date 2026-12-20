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


def mismatch(a: Image.Image, b: Image.Image, radius=1, threshold=32) -> int:
    """Count pixels of one image with no counterpart within `radius` pixels in the other."""
    size = 2 * radius + 1

    def outside(x, y):
        low = np.asarray(y.filter(ImageFilter.MinFilter(size)), dtype=np.int16)
        high = np.asarray(y.filter(ImageFilter.MaxFilter(size)), dtype=np.int16)
        x = np.asarray(x, dtype=np.int16)
        return np.maximum(x - high, low - x).max(axis=-1) > threshold

    return int((outside(a, b) | outside(b, a)).sum())


def dominant(image):
    """Most frequent color and the share of pixels close to it."""
    pixels = np.asarray(image).reshape(-1, 3)
    codes = (pixels >> 3).astype(np.int32) @ np.array([1024, 32, 1])
    color = np.median(pixels[codes == np.bincount(codes).argmax()], axis=0)
    return color, share(image, color)


def share(image, color, limit=3.0) -> float:
    return float((np.linalg.norm(lab(np.asarray(image)) - lab(color), axis=-1) <= limit).mean())


def ink(image, background) -> int:
    """Number of pixels that clearly stand out from the background: the drawing itself."""
    return int((np.linalg.norm(lab(np.asarray(image)) - lab(background), axis=-1) > 15).sum())
