"""Checks against the scans in testImages/. There is no ground truth for them, so the tests assert
properties that must hold if the reader is right: expected structure, and agreement between
independent reads of the same rack (other orientation, other resolution)."""
import os
from pathlib import Path

import cv2
import numpy as np
import pytest

pytest.importorskip("pylibdmtx.pylibdmtx", reason="needs libdmtx (brew install libdmtx / apt install libdmtx0b)")
from rackreader.vision import read_rack
from rackreader.vision.pipeline import render  # noqa: E402

IMAGES = Path(__file__).resolve().parent.parent / "testImages"


def gray(name):
    g = cv2.imread(str(IMAGES / name), cv2.IMREAD_GRAYSCALE)
    assert g is not None, name
    return g


def codes(scan):
    return {w.well: w.code for w in scan.wells if w.code}


@pytest.fixture(scope="module")
def thermo():
    return read_rack(gray("thermo_rack_300dpi.png"), 300)


@pytest.fixture(scope="module")
def altemis_a():
    return read_rack(gray("Image0004.png"), 300)


@pytest.fixture(scope="module")
def altemis_b():
    return read_rack(gray("Image0005.png"), 300)


def test_thermo_structure(thermo):
    assert len(thermo.wells) == 96
    assert thermo.box_code == "TS02021580"
    assert thermo.orientation == "rotated_180"  # this image has the box code at the top-left, i.e. the H12 corner
    assert thermo.lattice["quality"] > 2
    assert thermo.counts().get("ok", 0) == 96  # includes B11 (G2 when the rack is read the other way up), a dot-peened code read only by the rescue pass
    assert {w.well: w.variant for w in thermo.wells}["B11"].startswith(("rescue", "grid"))
    assert thermo.counts().get("suspect", 0) == 0  # a read that fails the code pattern is never silently ok
    assert all(len(c) == 10 and c.isdigit() for c in codes(thermo).values())
    assert not any("duplicate" in w.flags for w in thermo.wells)


def test_altemis_same_rack_both_orientations(altemis_a, altemis_b):
    assert altemis_a.box_code == altemis_b.box_code == "ALT00044386"
    assert {altemis_a.orientation, altemis_b.orientation} == {"normal", "rotated_180"}
    a, b = codes(altemis_a), codes(altemis_b)
    both = set(a) & set(b)
    assert len(both) >= 94
    assert all(a[k] == b[k] for k in both), "same well name must hold the same code in either orientation"


def test_resolution_independent(thermo):
    g = gray("thermo_rack_300dpi.png")
    up = cv2.resize(g, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)  # as if scanned at 600 dpi
    scan = read_rack(up, 600)
    a, b = codes(thermo), codes(scan)
    assert len(set(a) & set(b)) >= 93
    assert all(a[k] == b[k] for k in set(a) & set(b))
    assert scan.box_code == thermo.box_code


def test_shifted_rack_is_still_found(thermo):
    """The holder is only taped down: a rack that lands a few mm off must still read the same."""
    g = gray("thermo_rack_300dpi.png")
    M = np.float32([[1, 0, 24], [0, 1, -18]])
    shifted = cv2.warpAffine(g, M, (g.shape[1], g.shape[0]), borderValue=int(np.median(g)))
    scan = read_rack(shifted, 300)
    a, b = codes(thermo), codes(scan)
    assert len(b) >= 93 and all(a[k] == b[k] for k in set(a) & set(b))


def test_removed_tube_is_empty_not_unreadable(thermo):
    g = gray("thermo_rack_300dpi.png").copy()
    w = next(w for w in thermo.wells if w.well == "C5")
    cv2.circle(g, (int(w.center[0]), int(w.center[1])), int(0.42 * thermo.lattice["pitch"]), 10, -1)
    scan = read_rack(g, 300)
    assert {w.well: w.status for w in scan.wells}["C5"] == "empty"
    assert scan.counts().get("ok", 0) >= 93


def test_any_way_up_reads_the_same_and_the_picture_is_upright():
    """A box laid on the glass any of four ways gives the same wells, and the picture of it is always the same way up."""
    base = gray("newTestImage.png")
    ref = read_rack(base, 300)
    assert ref.counts() == {"ok": 96} and ref.turn == 0
    views = []
    for name, rot in (("180", cv2.ROTATE_180), ("cw", cv2.ROTATE_90_CLOCKWISE), ("ccw", cv2.ROTATE_90_COUNTERCLOCKWISE)):
        g = cv2.rotate(base, rot)
        scan = read_rack(g, 300)
        assert codes(scan) == codes(ref), name
        img = render(g, scan.to_dict(), None, scan.orientation == "rotated_180")
        views.append(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
    r = render(base, ref.to_dict(), None, ref.orientation == "rotated_180")
    assert r.shape[1] > r.shape[0]  # landscape like a plate map: A-H down, 1-12 across
    for v in views:  # same size, and the same picture as the upright one within resampling noise
        assert v.shape == cv2.cvtColor(r, cv2.COLOR_BGR2GRAY).shape
        assert np.abs(v.astype(float) - cv2.cvtColor(r, cv2.COLOR_BGR2GRAY)).mean() < 12


def _on_glass(g, ang, pad=300):
    """The rack image laid on a larger glass, turned by ``ang`` degrees."""
    big = cv2.copyMakeBorder(g, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=int(np.median(g)))
    M = cv2.getRotationMatrix2D((big.shape[1] / 2, big.shape[0] / 2), ang, 1.0)
    return cv2.warpAffine(big, M, (big.shape[1], big.shape[0]), flags=cv2.INTER_CUBIC, borderValue=int(np.median(g)))


@pytest.mark.parametrize("ang", [-8, 6, 15])
def test_crooked_holder_is_read(thermo, ang):
    """A holder that sits a few degrees off square on the glass reads as well as a straight one."""
    scan = read_rack(_on_glass(gray("thermo_rack_300dpi.png"), ang), 300)
    a, b = codes(thermo), codes(scan)
    assert len(b) >= 93 and all(a[k] == b[k] for k in set(a) & set(b))


@pytest.mark.parametrize("k", [1, 3])
def test_holder_turned_a_quarter_either_way_is_read(thermo, k):
    scan = read_rack(np.ascontiguousarray(np.rot90(gray("thermo_rack_300dpi.png"), k)), 300)
    a, b = codes(thermo), codes(scan)
    assert len(b) >= 93 and all(a[w] == b[w] for w in set(a) & set(b))
