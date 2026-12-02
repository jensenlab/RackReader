"""The grid decoder reads dot-peened codes that libdmtx cannot, using a synthetic dot-peened symbol."""
import re

import cv2
import numpy as np
import pytest

pytest.importorskip("pylibdmtx.pylibdmtx", reason="needs libdmtx")
from pylibdmtx.pylibdmtx import encode  # noqa: E402

from rackreader.vision.grid import grid_decode  # noqa: E402

PATTERNS = (("thermo", re.compile(r"\d{10}")),)


def dot_peened(text=b"0448328376", size="12x12", pitch=5.7, angle=-40.0, glare=True, dpi_scale=1.0):
    """A dot-peened symbol as a flatbed sees it: separate bright dots on a dark curved tube bottom, turned, blurred."""
    e = encode(text, size=size)
    im = np.frombuffer(e.pixels, np.uint8).reshape(e.height, e.width, 3)[..., 0]
    ys, xs = np.nonzero(im < 128)
    x0, y0 = xs.min(), ys.min()
    n = int(size.split("x")[0])
    ms = (xs.max() + 1 - x0) / n
    out = np.zeros((160, 160), np.float32)
    for i in range(n):
        for j in range(n):
            if im[int(y0 + (i + .5) * ms), int(x0 + (j + .5) * ms)] < 128:
                cv2.circle(out, (int(round(30 + j * pitch * dpi_scale * 1.0 + 0)), int(round(30 + i * pitch * dpi_scale))), max(int(1.4 * dpi_scale), 1), 150, -1, cv2.LINE_AA)
    M = cv2.getRotationMatrix2D((80, 80), angle, 1.0)
    out = cv2.warpAffine(out, M, (160, 160), flags=cv2.INTER_CUBIC)
    out = cv2.GaussianBlur(out, (0, 0), 1.0 * dpi_scale) + 12
    if glare:
        yy, xx = np.mgrid[0:160, 0:160]
        ring = np.exp(-((np.hypot(xx - 80, yy - 80) - 62) ** 2) / 8.0) * 90 * (yy > 80)
        out += ring.astype(np.float32)
    return np.clip(out, 0, 255).astype(np.uint8)


@pytest.mark.parametrize("angle", [-40.0, 0.0, 17.0, 135.0])
def test_dot_peened_symbol_at_600_dpi(angle):
    got = grid_decode(dot_peened(angle=angle), 2.0, PATTERNS)
    assert got and got[0] == "0448328376" and got[1] == "thermo"


def test_nothing_is_invented_from_noise():
    rng = np.random.default_rng(1)
    assert grid_decode(rng.integers(0, 60, (160, 160)).astype(np.uint8), 2.0, PATTERNS) is None
    assert grid_decode(np.zeros((160, 160), np.uint8), 2.0, PATTERNS) is None
