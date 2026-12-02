"""Where the rack holder sits on the scanner glass.

The reader finds the rack in whatever image it gets, so this is optional: scanning only the part of the glass around the
holder is faster and gives smaller images. A calibration scan of the whole bed finds the holder's dark frame and proposes
that area (plus a margin); the operator accepts it, and it is stored and used for every later scan until they redo it.
"""
import json
from pathlib import Path

import numpy as np

from .vision.locate import holder_geometry

MARGIN_IN = 0.5     # kept around the holder so a nudged rack is still inside the scan
DPI = 100           # the calibration scan only needs to find a big dark shape


def analyze(gray: np.ndarray, dpi: float, margin: float = MARGIN_IN) -> dict:
    """Find the holder in a whole-bed scan. Areas are in inches from the top-left corner of the glass: [x, y, w, h]."""
    H, W = gray.shape
    bed = [round(W / dpi, 2), round(H / dpi, 2)]
    geo = holder_geometry(gray, dpi, outer=True)
    if geo is None:
        return {"found": False, "bed": bed, "reason": "No dark rack holder was found. Put the holder with a rack in it on the glass and try again."}
    x0, y0, x1, y1 = geo["bounds"]
    m = margin * dpi
    x0, y0, x1, y1 = max(x0 - m, 0), max(y0 - m, 0), min(x1 + m, W), min(y1 + m, H)
    area = [round(v / dpi, 2) for v in (x0, y0, x1 - x0, y1 - y0)]
    long, short = (v / dpi for v in geo["size"])
    out = {"found": True, "bed": bed, "area": area, "tilt_deg": round(geo["tilt_deg"], 1), "portrait": geo["portrait"],
           "holder_in": [round(long, 2), round(short, 2)], "fraction": round(area[2] * area[3] / (bed[0] * bed[1]), 2)}
    if not (short > 3.4 and long < 14 and long / short < 2.2):
        out["warning"] = "The dark shape found does not look like a rack holder (wrong size or shape); check what is on the glass."
    elif abs(geo["tilt_deg"]) > 5:
        out["warning"] = f"The holder is turned {abs(geo['tilt_deg']):.0f}° on the glass. Racks still read, but straighter is better."
    return out


class CalibrationFile:
    def __init__(self, path: Path):
        self.path = path

    def load(self):
        try:
            return json.loads(self.path.read_text())
        except (OSError, ValueError):
            return None

    def save(self, data: dict):
        self.path.write_text(json.dumps(data))

    def clear(self):
        self.path.unlink(missing_ok=True)
