"""Decode one Data Matrix from a small crop, trying progressively heavier preprocessing."""
import re
from dataclasses import dataclass
import cv2
import numpy as np
from pylibdmtx.pylibdmtx import decode as dmtx_decode


@dataclass(frozen=True)
class Decoded:
    text: str
    variant: str
    attempts: int
    valid: bool  # text matched an expected code pattern; False means a suspect read for review
    tube_type: str = ""


def _clahe(img):
    return cv2.createCLAHE(clipLimit=3.0, tileGridSize=(3, 3)).apply(img)


def _adaptive(img):
    blur = cv2.GaussianBlur(img, (3, 3), 0)
    return cv2.adaptiveThreshold(blur, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 25, -4)


def _up(img, f=2):
    return cv2.resize(img, None, fx=f, fy=f, interpolation=cv2.INTER_CUBIC)


# (name, preprocess, scale applied to symbol-size limits)
VARIANTS = (
    ("raw", lambda i: i, 1),
    ("clahe", _clahe, 1),
    ("clahe_x2", lambda i: _up(_clahe(i)), 2),
    ("inverted", lambda i: 255 - _clahe(i), 1),
    ("adaptive", _adaptive, 1),
    ("raw_x2", lambda i: _up(i), 2),
    ("blur_adaptive_x2", lambda i: cv2.adaptiveThreshold(cv2.GaussianBlur(_up(i), (0, 0), 1.5), 255,
                                                         cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, -3), 2),
    ("gamma", lambda i: cv2.LUT(i, (255 * (np.arange(256) / 255.0) ** 0.6).astype(np.uint8)), 1),
)


def decode_well(crop: np.ndarray, pitch: float, patterns=(),
                timeout_ms: int = 600) -> "Decoded | None":
    """Try each preprocessing variant until one yields a symbol matching one of ``patterns``
    (a sequence of ``(tube_type, compiled regex)``; empty accepts anything).

    ``pitch`` is the well pitch in pixels of ``crop``; it bounds the symbol size so libdmtx doesn't
    search impossible sizes. A read that matches no pattern is remembered and returned
    (``valid=False``) only if no later variant produces a matching read.
    """
    lo, hi = int(0.22 * pitch), int(0.95 * pitch)
    suspect = None
    for n, (name, prep, scale) in enumerate(VARIANTS, 1):
        img = prep(crop)
        r = dmtx_decode(img, max_count=1, timeout=timeout_ms, min_edge=lo * scale, max_edge=hi * scale)
        if not (r and r[0].data):
            continue
        try:
            text = r[0].data.decode("ascii")
        except UnicodeDecodeError:
            continue
        if not patterns:
            return Decoded(text, name, n, True)
        for tube_type, rx in patterns:
            if rx.fullmatch(text):
                return Decoded(text, name, n, True, tube_type)
        suspect = suspect or Decoded(text, name, n, False)
    return suspect


def rescue_well(crop: np.ndarray, pitch: float, patterns=(), timeout_ms: int = 400) -> "Decoded | None":
    """Last resort for a well that has a code in it but none of the usual variants read it. Dot-peened
    symbols (separate round dots rather than solid squares) need libdmtx told to bridge the gaps
    between dots (``gap_size``); strong glare also needs the dots blurred into modules before
    thresholding. Only a read that matches a known code pattern is accepted, so a hopeless well
    can't produce a bogus code."""
    lo, hi = int(0.22 * pitch), int(0.95 * pitch)

    def attempts():
        for f in (2, 1, 3):
            img = _clahe(_up(crop, f)) if f > 1 else _clahe(crop)
            for gap in (2, 4, 3):
                yield f"gap{gap}_clahe_x{f}", img, f, gap, timeout_ms
        up = _up(crop, 3)
        # dot-peened codes at the edge of what 300 dpi resolves read under different settings from one scan to the next, so sweep a spread
        for sigma, block, c in ((2.25, 45, -3), (3.0, 45, -3), (2.25, 61, -5), (1.75, 35, -5), (1.75, 45, -5), (2.0, 61, -5), (2.5, 61, -5), (3.5, 35, -3)):
            th = cv2.adaptiveThreshold(cv2.GaussianBlur(up, (0, 0), sigma), 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                       cv2.THRESH_BINARY, block, c)
            yield f"blur{sigma}_adaptive_x3", th, 3, 0, 1500
            yield f"blur{sigma}_adaptive_x3_inv", 255 - th, 3, 0, 1500
        # glare can leave only a narrow band of blur in which the dots merge into readable modules
        for f, sig in ((2, 1.5), (2, 1.25), (2, 1.75), (3, 1.2), (3, 1.0), (3, 1.5), (2, 1.0), (2, 2.0)):
            yield f"blur{sig}_x{f}", cv2.GaussianBlur(_up(crop, f), (0, 0), sig), f, 0, 800

    for n, (name, img, f, gap, to) in enumerate(attempts(), 1):
        kw = {"gap_size": gap} if gap else {}
        r = dmtx_decode(img, max_count=1, timeout=to, min_edge=lo * f, max_edge=hi * f, **kw)
        if not (r and r[0].data):
            continue
        try:
            text = r[0].data.decode("ascii")
        except UnicodeDecodeError:
            continue
        for tube_type, rx in patterns:
            if rx.fullmatch(text):
                return Decoded(text, "rescue_" + name, 8 + n, True, tube_type)
    return None
