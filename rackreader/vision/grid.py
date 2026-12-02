"""Read a dot-peened Data Matrix by fitting its module grid, for codes libdmtx cannot find on its own.

A dot-peened code is a grid of separate dots, one per dark module, with glare and a curved glossy surface in the way.
libdmtx looks for solid edges and often gives up. Here the grid size is known (a few sizes at most), so we find the dot cloud, fit the module lattice to the finder pattern (solid L on two sides, alternating dots
on the other two), measure every module, and hand libdmtx a clean synthetic image of the symbol. When a few modules are
doubtful the least certain ones are flipped, a few at a time, until the Reed-Solomon check passes.
"""
from itertools import combinations

import cv2
import numpy as np
from pylibdmtx.pylibdmtx import decode as dmtx_decode
from scipy import ndimage as ndi

SIZES = (12, 14)    # Thermo tubes carry 12x12 symbols; Altemis codes (letters and digits) need 14x14


def _masks(n):
    dark = np.zeros((n, n), bool)
    light = np.zeros((n, n), bool)
    dark[:, 0] = True          # solid L: left column and bottom row
    dark[n - 1, :] = True
    for j in range(n - 1):     # timing pattern along the top, dark at even columns
        (dark if j % 2 == 0 else light)[0, j] = True
    for i in range(n - 1):     # and up the right side, counted from the bottom
        (dark if i % 2 == 0 else light)[n - 1 - i, n - 1] = True
    light[0, n - 1] = True
    return dark, light


_MASKS = {n: _masks(n) for n in SIZES}


def find_cloud(crop: np.ndarray, s: float):
    """(x, y, angle, pitch, count): where the dots are, which way the lattice runs and how far apart the dots sit.
    ``s`` is the resolution relative to 300 dpi."""
    f = crop.astype(np.float32)
    dog = cv2.GaussianBlur(f, (0, 0), 0.8 * s) - cv2.GaussianBlur(f, (0, 0), 2.0 * s)
    top = np.percentile(dog, 99.5)
    if top <= 0:
        return None
    k = int(2 * s + 1)
    peaks = (dog == cv2.dilate(dog, np.ones((k, k)))) & (dog > 0.25 * top)
    ys, xs = np.nonzero(peaks)
    if len(xs) < 20:
        return None
    pts = np.stack([xs, ys], 1).astype(np.float32)
    dens = np.zeros(f.shape, np.float32)
    dens[ys, xs] = 1
    cy, cx = np.unravel_index(cv2.GaussianBlur(dens, (0, 0), 6 * s).argmax(), dens.shape)
    near = pts[np.hypot(pts[:, 0] - cx, pts[:, 1] - cy) < 22 * s]
    if len(near) < 20:
        return None
    dist = np.hypot(*(near[:, None, :] - near[None, :, :]).transpose(2, 0, 1))
    np.fill_diagonal(dist, 1e9)
    j = dist.argmin(1)
    d = dist[np.arange(len(near)), j]
    v = near - near[j]
    ang = np.arctan2(v[:, 1], v[:, 0]) * 4
    theta = np.arctan2(np.sin(ang).mean(), np.cos(ang).mean()) / 4
    c = near.mean(0)
    for _ in range(4):      # glare and the rim add stray points that drag the centroid; re-centre on the dots near it
        inside = near[np.hypot(near[:, 0] - c[0], near[:, 1] - c[1]) < 45.0 * s]
        if len(inside) < 20:
            break
        c = inside.mean(0)
    return float(c[0]), float(c[1]), float(theta), float(np.median(d)), len(near)


def _sample(img, cx, cy, p, theta, n):
    c, s = np.cos(theta), np.sin(theta)
    u = (np.arange(n) - (n - 1) / 2) * p
    U, V = np.meshgrid(u, u)
    return ndi.map_coordinates(img, [cy + U * s + V * c, cx + U * c - V * s], order=1, mode="constant")


def _search(img, cx, cy, pitch, theta, n, dths, ps, offs, keep=1):
    """Best (or the ``keep`` best) lattice placements by how well the finder pattern shows: (score, (dth, p, ox, oy), values)."""
    dark, light = _MASKS[n]
    found = []
    for dth in dths:
        for p in ps:
            for ox in offs:
                for oy in offs:
                    v = _sample(img, cx + ox * p, cy + oy * p, p, theta + dth, n)
                    for k in range(4):
                        r = np.rot90(v, k)
                        found.append((r[dark].mean() - r[light].mean(), (dth, p, ox, oy), r))
    found.sort(key=lambda t: -t[0])
    return found[:keep] if keep > 1 else found[0]


def sample_grid(crop: np.ndarray, s: float, n: int = 12):
    """Module values of the symbol in ``crop`` (n x n, finder pattern at the left and bottom, bright = dark module)
    and how well the finder pattern fits, or None if there is no dot cloud."""
    found = find_cloud(crop, s)
    if found is None:
        return None
    cx, cy, theta, pitch, _ = found
    f = crop.astype(np.float32)
    img = np.clip(f - cv2.GaussianBlur(f, (0, 0), 6 * s), 0, None)
    img = cv2.GaussianBlur(img, (0, 0), max(pitch * 0.28, 0.6))
    deg = np.pi / 180
    coarse = _search(img, cx, cy, pitch, theta, n, np.arange(-4, 4.1, 2.0) * deg,
                     pitch * np.arange(0.8, 1.26, 0.05), np.arange(-3.0, 3.01, 0.5), keep=8)
    best = None
    for sc, (dth, p, ox, oy), r in coarse:     # the coarse winner is not always the true lattice, so refine several
        fine = _search(img, cx + ox * p, cy + oy * p, p, theta + dth, n, np.arange(-1.5, 1.51, 0.5) * deg,
                       p * np.arange(0.94, 1.061, 0.02), np.arange(-0.4, 0.41, 0.1))
        if best is None or fine[0] > best[0]:
            best = fine
    return best[2], best[0]


def _render(bits: np.ndarray, scale: int = 10, quiet: int = 3) -> np.ndarray:
    n = bits.shape[0]
    img = np.full(((n + 2 * quiet) * scale,) * 2, 255, np.uint8)
    big = np.kron(bits.astype(np.uint8), np.ones((scale, scale), np.uint8))
    img[quiet * scale:(quiet + n) * scale, quiet * scale:(quiet + n) * scale][big > 0] = 0
    return img


def _try(bits, patterns):
    r = dmtx_decode(_render(bits), max_count=1, timeout=40)
    if r and r[0].data:
        try:
            text = r[0].data.decode("ascii")
        except UnicodeDecodeError:
            return None
        for tube_type, rx in patterns:
            if rx.fullmatch(text):
                return text, tube_type
    return None


def grid_decode(crop: np.ndarray, s: float, patterns=(), sizes=SIZES, flips: int = 2, doubtful: int = 14, min_fit: float = 0.88):
    """(text, tube_type, modules_flipped) or None. ``crop`` is at native scan resolution, ``s`` that resolution over 300 dpi.
    Only a read matching a known code pattern is accepted, and only when the lattice fits the finder pattern well."""
    for n in sizes:
        got = sample_grid(crop, s, n)
        if got is None:
            continue
        r, _ = got
        dark, light = _MASKS[n]
        thr = 0.5 * (r[dark].mean() + r[light].mean())
        bits = r > thr
        fit = (bits[dark].sum() + (~bits[light]).sum()) / (dark.sum() + light.sum())
        if fit < min_fit:
            continue
        hit = _try(bits, patterns)
        if hit:
            return (*hit, 0)
        if fit < 0.95:
            continue
        # only the data modules can be wrong: flip the ones whose value is closest to the threshold, a few at a time
        free = ~(dark | light)
        idx = np.argwhere(free)
        order = np.argsort(np.abs(r[free] - thr))[:doubtful]
        for k in range(1, flips + 1):
            for combo in combinations(order, k):
                alt = bits.copy()
                for c in combo:
                    i, j = idx[c]
                    alt[i, j] = ~alt[i, j]
                hit = _try(alt, patterns)
                if hit:
                    return (*hit, k)
    return None
