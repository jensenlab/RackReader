"""Find the rack in a scan and fit the well lattice to it.

Nothing here depends on fixed pixel coordinates: the rack window is found from the dark holder,
and the 8x12 lattice is fitted by maximising code texture at the nodes, so a holder that was
nudged or a different scan resolution still works.
"""
from dataclasses import dataclass
import cv2
import numpy as np

from ..labware import LabwareSpec

WORK_DPI = 300.0
HOLDER_DARK = 45  # gray level below which a pixel counts as the black holder


@dataclass(frozen=True)
class Lattice:
    origin: tuple  # (x, y) of node (0, 0) in full-resolution image pixels
    pitch: float  # pixels
    angle_deg: float
    n_cols: int
    n_rows: int
    quality: float  # lattice texture / background texture; >~1.5 is a real fit

    def node(self, i: int, j: int) -> tuple:
        a = np.deg2rad(self.angle_deg)
        c, s = np.cos(a), np.sin(a)
        return (self.origin[0] + i * self.pitch * c - j * self.pitch * s,
                self.origin[1] + i * self.pitch * s + j * self.pitch * c)


def _holder_mask(gray: np.ndarray, dpi: float, adaptive: bool = False):
    """(mask of the biggest dark shape, i.e. the holder, scale of the downsized image) or None."""
    f = 75.0 / dpi
    small = cv2.GaussianBlur(cv2.resize(gray, None, fx=f, fy=f, interpolation=cv2.INTER_AREA), (5, 5), 0)
    limit = HOLDER_DARK
    if adaptive:    # a dim cover over the rest of the glass sits near the fixed limit: split holder from background by Otsu instead
        limit = min(HOLDER_DARK, cv2.threshold(small.astype(np.uint8), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[0])
    dark = (small < limit).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(dark)
    if n < 2:
        return None
    i = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
    return (lab == i).astype(np.uint8), f


def _hole(gray: np.ndarray, dpi: float):
    """(contour of the opening in the dark holder, scale of the downsized image) or None."""
    found = _holder_mask(gray, dpi)
    if found is None:
        return None
    mask, f = found
    cnts, hier = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    holes = [c for c, h in zip(cnts, hier[0]) if h[3] >= 0]
    if not holes:
        return None
    return max(holes, key=cv2.contourArea), f


def find_rack_window(gray: np.ndarray, dpi: float):
    """Bounding box (x0, y0, x1, y1) of the opening in the dark holder, or None."""
    found = _hole(gray, dpi)
    if found is None:
        return None
    hole, f = found
    x, y, w, h = cv2.boundingRect(hole)
    pad = 0.25 * 9.0 * dpi / 25.4 * f  # a quarter well pitch, in downscaled pixels
    x0, y0 = max(int((x - pad) / f), 0), max(int((y - pad) / f), 0)
    return x0, y0, min(int((x + w + pad) / f), gray.shape[1]), min(int((y + h + pad) / f), gray.shape[0])


def holder_geometry(gray: np.ndarray, dpi: float, outer: bool = False):
    """Where the holder's opening is and how it sits: {"center": (x, y), "size": (long, short), "tilt_deg", "portrait"} in
    pixels of ``gray``, or None. ``tilt_deg`` is how far the opening is turned from square to the image, within +-45."""
    if outer:                      # the whole dark frame, whether or not a rack sits in it (it shows no opening when empty)
        m = _holder_mask(gray, dpi, adaptive=True)
        if m is None:
            return None
        mask, f = m
        cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        hole = max(cnts, key=cv2.contourArea)
    else:
        found = _hole(gray, dpi)
        if found is None:
            return None
        hole, f = found
    (cx, cy), (w, h), a = cv2.minAreaRect(hole)
    if w < h:                   # make the first side the one that runs roughly along x
        w, h, a = h, w, a + 90
    tilt = ((a + 45) % 90) - 45 if min(w, h) > 0 else 0.0
    x, y, bw, bh = cv2.boundingRect(hole)
    return {"bounds": (x / f, y / f, (x + bw) / f, (y + bh) / f), "center": (cx / f, cy / f), "size": (max(w, h) / f, min(w, h) / f), "tilt_deg": float(tilt), "portrait": bw < bh}


def texture_map(gray: np.ndarray, sigma: float = 14.0) -> np.ndarray:
    g = gray.astype(np.float32)
    gx = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)
    return cv2.GaussianBlur(np.sqrt(gx * gx + gy * gy), (0, 0), sigma)


def _score(tex, ii, jj, origins, pitch, angle):
    c, s = np.cos(angle), np.sin(angle)
    ox, oy = ii * pitch * c - jj * pitch * s, ii * pitch * s + jj * pitch * c
    X = (origins[:, 0:1] + ox[None]).astype(int)
    Y = (origins[:, 1:2] + oy[None]).astype(int)
    H, W = tex.shape
    ok = (X >= 0) & (X < W) & (Y >= 0) & (Y < H)
    return np.where(ok, tex[np.clip(Y, 0, H - 1), np.clip(X, 0, W - 1)], 0).mean(1)


def fit_lattice(gray: np.ndarray, dpi: float, spec: LabwareSpec, window=None, pitch_tol: float = 0.06, angle0: float = 0.0):
    """Fit the n_letters x n_numbers lattice. Returns a Lattice in full-resolution coordinates."""
    if window is None:
        window = (0, 0, gray.shape[1], gray.shape[0])
    x0, y0, x1, y1 = window
    k = WORK_DPI / dpi
    crop = cv2.resize(gray[y0:y1, x0:x1], None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    tex = texture_map(crop)
    H, W = tex.shape
    nc, nr = spec.n_letters, spec.n_numbers
    ii, jj = [a.ravel().astype(np.float32) for a in np.meshgrid(np.arange(nc), np.arange(nr))]
    p0 = spec.pitch_px(WORK_DPI)

    def search(pitches, angles, xs, ys):
        XX, YY = np.meshgrid(xs, ys)
        S = np.stack([XX.ravel(), YY.ravel()], 1).astype(np.float32)
        best = (-1.0, None, None, None)
        for p in pitches:
            for a in angles:
                v = _score(tex, ii, jj, S, p, a)
                m = int(v.argmax())
                if v[m] > best[0]:
                    best = (float(v[m]), S[m].copy(), float(p), float(a))
        return best

    # where node (0, 0) may sit so the whole lattice stays inside the window, for a lattice turned by angle0
    c0, s0 = np.cos(np.deg2rad(angle0)), np.sin(np.deg2rad(angle0))
    ex = [0, (nc - 1) * p0 * c0, -(nr - 1) * p0 * s0, (nc - 1) * p0 * c0 - (nr - 1) * p0 * s0]
    ey = [0, (nc - 1) * p0 * s0, (nr - 1) * p0 * c0, (nc - 1) * p0 * s0 + (nr - 1) * p0 * c0]
    tol = 1 - pitch_tol if abs(angle0) < 1e-6 else 1.0
    xlo, xhi = -min(ex) * (1 if angle0 else 0), W - max(ex) * tol
    ylo, yhi = -min(ey) * (1 if angle0 else 0), H - max(ey) * tol
    sc, o, p, a = search(np.arange(p0 * (1 - pitch_tol), p0 * (1 + pitch_tol) + 0.1, 1.0),
                         np.deg2rad(angle0 + np.arange(-1.0, 1.01, 0.5)),
                         np.arange(max(xlo, 0), max(xhi, xlo + 1), 3), np.arange(max(ylo, 0), max(yhi, ylo + 1), 3))
    sc, o, p, a = search(np.arange(p - 1, p + 1.01, 0.25), np.deg2rad(np.arange(np.rad2deg(a) - 0.5, np.rad2deg(a) + 0.51, 0.125)),
                         np.arange(o[0] - 3, o[0] + 3.1, 1), np.arange(o[1] - 3, o[1] + 3.1, 1))
    quality = sc / max(float(tex.mean()), 1e-6)
    return Lattice(origin=(x0 + o[0] / k, y0 + o[1] / k), pitch=p / k, angle_deg=float(np.rad2deg(a)),
                   n_cols=nc, n_rows=nr, quality=quality)
