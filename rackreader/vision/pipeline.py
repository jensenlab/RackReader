"""Read a whole rack scan: locate it, find the box code and orientation, decode every well."""
import os
import re
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field, asdict
import cv2
import numpy as np
from pylibdmtx.pylibdmtx import decode as dmtx_decode

from ..labware import LabwareSpec, RACK_96, name_well
from .decode import Decoded, decode_well, rescue_well
from .grid import grid_decode
from .locate import Lattice, find_rack_window, fit_lattice, holder_geometry

# status values
OK, SUSPECT, UNREADABLE, EMPTY = "ok", "suspect", "unreadable", "empty"
EMPTY_TEXTURE_FRACTION = 0.35  # of the median texture of decoded wells; uncalibrated, see README


@dataclass
class WellResult:
    well: str
    status: str
    code: str = ""
    center: tuple = (0, 0)
    variant: str = ""
    attempts: int = 0
    texture: float = 0.0
    tube_type: str = ""
    node: tuple = (0, 0)  # (i across, j down) in the lattice as scanned; stable if the orientation is corrected later
    flags: list = field(default_factory=list)


@dataclass
class RackScan:
    box_code: str
    orientation: str  # normal | rotated_180 | unknown
    dpi: float
    work_scale: float  # coordinates below are in the scan resampled by this factor (to 300 dpi)
    lattice: dict
    wells: list
    warnings: list = field(default_factory=list)
    turn: int = 0  # quarter turns (clockwise) applied to the scan so the holder is upright; coordinates are after it
    view: tuple = (0, 0, 0, 0)  # (x0, y0, x1, y1) of the box in those coordinates; everything else is cropped away

    def counts(self) -> dict:
        return dict(Counter(w.status for w in self.wells))

    def to_dict(self) -> dict:
        d = asdict(self)
        d["counts"] = self.counts()
        return d


def _crop(g: np.ndarray, cx: float, cy: float, h: int) -> np.ndarray:
    x0, y0 = int(round(cx)) - h, int(round(cy)) - h
    H, W = g.shape
    if x0 >= 0 and y0 >= 0 and x0 + 2 * h <= W and y0 + 2 * h <= H:
        return g[y0:y0 + 2 * h, x0:x0 + 2 * h]
    out = np.zeros((2 * h, 2 * h), g.dtype)
    sx0, sy0 = max(x0, 0), max(y0, 0)
    sx1, sy1 = min(x0 + 2 * h, W), min(y0 + 2 * h, H)
    if sx1 > sx0 and sy1 > sy0:
        out[sy0 - y0:sy1 - y0, sx0 - x0:sx1 - x0] = g[sy0:sy1, sx0:sx1]
    return out


def _texture(crop: np.ndarray) -> float:
    gx = cv2.Sobel(crop, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(crop, cv2.CV_32F, 0, 1, ksize=3)
    mag = cv2.magnitude(gx, gy)
    h, w = mag.shape
    yy, xx = np.ogrid[:h, :w]
    disk = (yy - h / 2) ** 2 + (xx - w / 2) ** 2 <= (0.4 * min(h, w)) ** 2
    return float(mag[disk].mean())


def _read_well(args):
    crop, pitch, patterns = args
    d = decode_well(crop, pitch, patterns)
    return d, _texture(crop)


def _rescue(args):
    crop, pitch, patterns, native, s = args
    # a dot-peened code is best read from the scan at its own resolution (a 600 dpi scan is shrunk to 300 for the rest)
    g = grid_decode(native, s, patterns)
    if g:
        return Decoded(g[0], f"grid{'' if not g[2] else '_flip%d' % g[2]}", 0, True, g[1])
    return rescue_well(crop, pitch, patterns)


BOX_CODE = re.compile(r"[A-Za-z0-9]{6,20}")


def _find_box_code(g: np.ndarray, lattice: Lattice, window, pitch: float):
    """Find the box code near one of the four lattice corners. The code sits in the H12 corner of the box, so
    the corner it is nearest tells the orientation (for a Thermo box; read_rack reverses it for an Altemis box,
    whose code is at the A1 side): code at the bottom-right means A1 is top-left (normal), code at the
    top-left means the rack is turned 180 degrees (the other two would mean the rack was flipped
    over). Returns (text, orientation)."""
    nc, nr = lattice.n_cols, lattice.n_rows
    corners = {"rotated_180": (0, 0), "normal": (nc - 1, nr - 1), "mirrored_a": (nc - 1, 0), "mirrored_b": (0, nr - 1)}
    reach = int(1.6 * pitch)
    found = {}
    for name, (ci, cj) in corners.items():
        cx, cy = lattice.node(ci, cj)
        x0, y0 = int(cx) - reach, int(cy) - reach
        # the box code can sit in a margin (Thermo) or on a grid crossing between wells (Altemis),
        # so blank the wells' own codes and decode what remains
        win = _crop(g, cx, cy, reach).copy()
        for i in range(nc):
            for j in range(nr):
                nx, ny = lattice.node(i, j)
                if abs(nx - cx) < 2 * reach and abs(ny - cy) < 2 * reach:
                    cv2.circle(win, (int(nx - x0), int(ny - y0)), int(0.36 * pitch), 0, -1)
        # the box code's modules can be only ~2.5 px at 300 dpi (Altemis sticker), so also try upscaled
        for prep, scale in ((lambda i: i, 1), (lambda i: cv2.resize(i, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC), 2),
                            (lambda i: cv2.createCLAHE(3.0, (3, 3)).apply(cv2.resize(i, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)), 3)):
            r = dmtx_decode(prep(win), max_count=1, timeout=1200,
                            min_edge=int(0.15 * pitch * scale), max_edge=int(1.1 * pitch * scale))
            if r and r[0].data:
                found[name] = r[0].data.decode("ascii", "replace")
                break
        if name in found and name in ("normal", "rotated_180"):
            break  # a rack has one box code; no need to search the other corners
    if len(set(found.values())) == 1 and len(found) >= 1:
        # one code seen from one or more corner windows: take the corner it sits nearest
        text = next(iter(found.values()))
        return text, ("normal" if "normal" in found else "rotated_180" if "rotated_180" in found else next(iter(found)))
    return ("", "unknown") if not found else (";".join(sorted(set(found.values()))), "unknown")


def normalize(gray: np.ndarray, dpi: float) -> np.ndarray:
    """Resample to the working resolution the locator and decoder are tuned for."""
    k = 300.0 / dpi
    if abs(k - 1) < 1e-3:
        return gray
    return cv2.resize(gray, None, fx=k, fy=k, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)


def canvas(gray: np.ndarray, dpi: float, turn: int = 0) -> np.ndarray:
    """The scan at working resolution, turned upright (a rack laid on the glass sideways is read as is)."""
    work = normalize(gray, dpi)
    return np.ascontiguousarray(np.rot90(work, -turn)) if turn % 4 else work


def read_rack(gray: np.ndarray, dpi: float, spec: LabwareSpec = RACK_96, workers: int = None) -> RackScan:
    warnings = []
    work = normalize(gray, dpi)
    def holder(img):
        win = find_rack_window(img, 300)
        if win is not None and (win[2] - win[0]) * (win[3] - win[1]) < 0.2 * img.shape[0] * img.shape[1] and min(img.shape) < 1500:
            return None  # a tight crop of the box with no holder around it: the "opening" found is just a gap between tubes
        return win

    window = holder(work)
    turn = 0
    w, h = (window[2] - window[0], window[3] - window[1]) if window is not None else (work.shape[1], work.shape[0])
    if w > 1.15 * h:
        turn = 1  # the holder lies sideways on the glass: turn it upright before reading
        work = canvas(gray, dpi, turn)
        window = holder(work)
    if window is None:
        warnings.append("holder window not found; searched the whole image")
        window = (0, 0, work.shape[1], work.shape[0])
    tilt = 0.0
    if window is not None:
        geo = holder_geometry(work, 300)
        if geo and 0.75 < abs(geo["tilt_deg"]) <= 30:
            tilt = geo["tilt_deg"]    # the holder sits crooked on the glass: look for the wells along its angle
    lat = fit_lattice(work, 300, spec, window, angle0=tilt)
    if lat.quality < 1.5:
        warnings.append(f"well lattice fit is weak (quality {lat.quality:.2f}); is a rack on the scanner?")
    pitch = lat.pitch

    box_code, orientation = _find_box_code(work, lat, window, pitch)
    if orientation not in ("normal", "rotated_180"):
        why = "box code not found" if not box_code else "box code is at a mirrored corner (rack flipped over?)"
        warnings.append(f"{why}; orientation unknown, A1 assumed top-left")
        orientation = "unknown"
    elif not BOX_CODE.fullmatch(box_code):
        warnings.append(f"box code {box_code!r} looks unusual")

    h = int(0.58 * pitch)
    nodes = [(i, j, *lat.node(i, j)) for j in range(lat.n_rows) for i in range(lat.n_cols)]
    patterns = tuple((t, re.compile(p)) for t, p in spec.code_patterns)
    jobs = [(_crop(work, x, y, h), pitch, patterns) for _, _, x, y in nodes]
    k = dpi / 300.0
    nat = gray if not turn else np.ascontiguousarray(np.rot90(gray, -turn))

    def native_crop(n):
        _, _, x, y = nodes[n]
        x, y, hh = int(round(x * k)), int(round(y * k)), int(round(h * k))
        return nat[max(y - hh, 0):y + hh, max(x - hh, 0):x + hh], k
    workers = workers or min(8, os.cpu_count() or 1)
    ex = ProcessPoolExecutor(workers) if workers > 1 else None
    pmap = (lambda fn, js: list(ex.map(fn, js, chunksize=4))) if ex else (lambda fn, js: [fn(j) for j in js])
    try:
        res = pmap(_read_well, jobs)
        textures = [t for d, t in res if d and d.valid]
        floor = EMPTY_TEXTURE_FRACTION * float(np.median(textures)) if textures else 0.0
        # a well with something in it that no ordinary variant read gets the slower rescue sweep
        hard = [n for n, (d, t) in enumerate(res) if not (d and d.valid) and t >= floor]
        for n, d in zip(hard, pmap(_rescue, [(*jobs[n], *native_crop(n)) for n in hard])):
            if d:
                res[n] = (d, res[n][1])
    finally:
        if ex:
            ex.shutdown()
    # the box code sits in the H12 corner of a Thermo box but at the A1 side of an Altemis box
    kinds = Counter(d.tube_type for d, _ in res if d and d.valid)
    if orientation in ("normal", "rotated_180") and (kinds["altemis"] > kinds["thermo"] or (not kinds and box_code.upper().startswith("ALT"))):
        orientation = "rotated_180" if orientation == "normal" else "normal"
    rotated = orientation == "rotated_180"
    wells = []
    for (i, j, x, y), (d, tex) in zip(nodes, res):
        name = name_well(i, j, spec, rotated)
        if d and d.valid:
            status, code = OK, d.text
        elif d:
            status, code = SUSPECT, d.text
        else:
            status, code = (EMPTY if tex < floor else UNREADABLE), ""
        wells.append(WellResult(name, status, code, (round(x, 1), round(y, 1)),
                                d.variant if d else "", d.attempts if d else 0, round(tex, 1),
                                d.tube_type if d else "", (i, j)))
    seen = Counter(w.code for w in wells if w.code)
    for w in wells:
        if w.code and seen[w.code] > 1:
            w.flags.append("duplicate")
    if any("duplicate" in w.flags for w in wells):
        warnings.append("the same code was read in more than one well")
    types = {w.tube_type for w in wells if w.tube_type}
    if len(types) > 1:
        warnings.append(f"mixed tube types in one rack: {sorted(types)}")

    wells.sort(key=lambda w: (w.well[0], int(w.well[1:])))
    # the picture shows just the box: the holder opening plus the lattice, with a small margin
    x0, y0, x1, y1 = window
    m = int(0.3 * pitch)
    xs = [lat.node(i, j) for i in (0, lat.n_cols - 1) for j in (0, lat.n_rows - 1)]
    view = (max(min(x0, min(p[0] for p in xs) - m), 0), max(min(y0, min(p[1] for p in xs) - m), 0),
            min(max(x1, max(p[0] for p in xs) + m), work.shape[1]), min(max(y1, max(p[1] for p in xs) + m), work.shape[0]))
    return RackScan(box_code, orientation, dpi, 300.0 / dpi,
                    dict(pitch=float(lat.pitch), angle_deg=float(lat.angle_deg), quality=float(lat.quality),
                         origin=(float(lat.origin[0]), float(lat.origin[1]))), wells, warnings, turn,
                    tuple(int(v) for v in view))


_COLORS = {OK: (0, 200, 0), "manual": (255, 140, 40), SUSPECT: (0, 165, 255), UNREADABLE: (0, 0, 255), EMPTY: (160, 160, 160)}


def render(gray: np.ndarray, result: dict, wells=None, rotated: bool = False, circles: bool = True) -> np.ndarray:
    """The box alone, laid out like a plate map (SBS landscape): A1 at the top left, letters A-H down, 1-12 across.
    (The scanner looks at the tube bottoms, so this is the box as seen from below, transposed to read like the grid.)
    ``wells`` (dicts with well/status/center) add coordinates along the top (1-12) and left side (A-H), and,
    when ``circles`` is true, a status ring on each well. No per-well names are drawn on the picture."""
    img = canvas(gray, result["dpi"], result.get("turn", 0))
    x0, y0, x1, y1 = result.get("view") or (0, 0, img.shape[1], img.shape[0])
    if x1 <= x0 or y1 <= y0:
        x0, y0, x1, y1 = 0, 0, img.shape[1], img.shape[0]
    img = img[y0:y1, x0:x1]
    if rotated:
        img = cv2.rotate(img, cv2.ROTATE_180)
    vis = cv2.cvtColor(cv2.transpose(img), cv2.COLOR_GRAY2BGR)
    if not wells:
        return vis
    H, W = img.shape
    pitch = result["lattice"]["pitch"]
    r = int(0.4 * pitch)
    pts = []  # (well, status, x, y) in the transposed picture
    for w in wells:
        cx, cy = w["center"][0] - x0, w["center"][1] - y0
        if rotated:
            cx, cy = W - cx, H - cy
        pts.append((w["well"], w["status"], cy, cx))
    m = int(0.5 * pitch)  # margin that carries the coordinates
    vis = cv2.copyMakeBorder(vis, m, 0, m, 0, cv2.BORDER_CONSTANT, value=(40, 40, 40))
    if circles:
        for _, status, x, y in pts:
            cv2.circle(vis, (int(x) + m, int(y) + m), r, _COLORS.get(status, (160, 160, 160)), max(2, r // 14))
    font, scale, thick = cv2.FONT_HERSHEY_SIMPLEX, m / 40, max(1, m // 20)

    def put(text, cx, cy):
        (tw, th), _ = cv2.getTextSize(text, font, scale, thick)
        cv2.putText(vis, text, (int(cx - tw / 2), int(cy + th / 2)), font, scale, (230, 230, 230), thick)

    cols, rows = {}, {}
    for name, _, x, y in pts:
        cols.setdefault(int(name[1:]), []).append(x)
        rows.setdefault(name[0], []).append(y)
    for n, xs in cols.items():
        put(str(n), sum(xs) / len(xs) + m, m / 2)
    for l, ys in rows.items():
        put(l, m / 2, sum(ys) / len(ys) + m)
    return vis


def layout(gray: np.ndarray, result: dict, wells, rotated: bool = False) -> dict:
    """Where each well sits in the picture ``render`` draws (its size and a ring radius, all in that picture's pixels), so the
    browser can draw and click the status rings itself."""
    img = canvas(gray, result["dpi"], result.get("turn", 0))
    x0, y0, x1, y1 = result.get("view") or (0, 0, img.shape[1], img.shape[0])
    if x1 <= x0 or y1 <= y0:
        x0, y0, x1, y1 = 0, 0, img.shape[1], img.shape[0]
    H, W = y1 - y0, x1 - x0
    pitch = result["lattice"]["pitch"]
    m = int(0.5 * pitch)
    points = {}
    for w in wells:
        cx, cy = w["center"][0] - x0, w["center"][1] - y0
        if rotated:
            cx, cy = W - cx, H - cy
        points[w["well"]] = [round(cy + m, 1), round(cx + m, 1)]
    return {"width": H + m, "height": W + m, "radius": round(0.4 * pitch, 1), "points": points}


def draw_overlay(gray: np.ndarray, scan: RackScan) -> np.ndarray:
    return render(gray, scan.to_dict(), [asdict(w) for w in scan.wells], scan.orientation == "rotated_180", circles=True)
