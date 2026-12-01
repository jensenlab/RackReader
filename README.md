# RackReader

Reads the Data Matrix barcodes on a 96-tube rack (Thermo Matrix and Altemis tubes) from a flatbed scan,
lets a technician review and correct the result, and saves/exports it. Runs as a small web app on the
lab computer that the scanner (Plustek OpticBook 4800) is attached to.

## Run

```bash
brew install libdmtx            # macOS (Windows: the pylibdmtx wheel bundles it)
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
(cd frontend && npm install && npm run build)
python -m rackreader            # http://127.0.0.1:8000
```

macOS may need `DYLD_LIBRARY_PATH=/opt/homebrew/lib`. Close the Image Capture app first: it holds the scanner.

Settings (environment variables): `RACKREADER_DATA` (default `data/`), `RACKREADER_SCANNER`
(`auto|macos|windows|mock`), `RACKREADER_DPI` (300), `RACKREADER_SCAN_AREA` (`x,y,w,h` in inches, to
scan only the holder), `RACKREADER_HOST`/`RACKREADER_PORT`, `CHESSINV_URL` (read-only barcode lookup).
`RACKREADER_SCANNER=mock` replays the images in `testImages/` for development without hardware.

## How it works

- `rackreader/vision/`: finds the dark holder, fits the 8x12 well lattice, decodes each well with a
  cascade of image variants, validates codes against the tube formats (`\d{10}` Thermo, `AL\d{8}` Altemis),
  reads the rack's box code to decide orientation (A1 top-left or loaded 180°). Scans are normalized to
  300 dpi, which decodes best. Wells are `ok`, `suspect`, `unreadable` or `empty`.
- `rackreader/scanner/`: macOS via a Swift ImageCaptureCore helper (compiled on first use); Windows (WIA)
  is not implemented yet.
- `rackreader/review.py`: corrections are stored against lattice positions, so changing the orientation
  renames wells correctly. A rack can only be confirmed when every well is resolved, the box code and
  orientation are set, and no code appears twice. An expected layout (CSV `well,code`) can be compared.
- Data is kept in `data/rackreader.db` (SQLite) and `data/images/`.

## Export format

`GET /api/scans/<id>/export.json` gives schema `rackreader.rack/1`:
`{rack_barcode, orientation, wells: {A1: {tube_barcode, status, source, tube_type}, ...}}`;
`export.csv` has one row per well. Nothing is written into CHESSInventory: it has no rack/tube-position
model yet, so that integration needs a design decision there first.

## Tests

`pytest` (the vision tests take about 30 s).

## Not yet verified on hardware

Scanning from the web app on the real scanner after the rewrite, the A1 naming convention against racks
with known contents, and the `empty` threshold on racks with missing tubes.
