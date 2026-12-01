"""python -m rackreader.cli SCAN.png --dpi 300 [--json out.json] [--overlay out.png]"""
import argparse
import json
import time
import cv2

from .vision import read_rack, draw_overlay


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("image")
    ap.add_argument("--dpi", type=float, default=300)
    ap.add_argument("--json")
    ap.add_argument("--overlay")
    ap.add_argument("--workers", type=int)
    a = ap.parse_args(argv)
    g = cv2.imread(a.image, cv2.IMREAD_GRAYSCALE)
    if g is None:
        raise SystemExit(f"cannot read {a.image}")
    t = time.time()
    scan = read_rack(g, a.dpi, workers=a.workers)
    print(f"{a.image}: {time.time() - t:.1f}s box={scan.box_code or '-'} orientation={scan.orientation} {scan.counts()}")
    for w in scan.warnings:
        print("  warning:", w)
    for w in scan.wells:
        if w.status != "ok" or w.flags:
            print(f"  {w.well}: {w.status} {w.code} {w.flags or ''}")
    if a.json:
        json.dump(scan.to_dict(), open(a.json, "w"), indent=1)
    if a.overlay:
        cv2.imwrite(a.overlay, draw_overlay(g, scan))


if __name__ == "__main__":
    main()
