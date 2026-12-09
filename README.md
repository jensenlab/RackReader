# RackReader

Reads the Data Matrix barcodes on a 96-tube rack (Thermo Matrix and Altemis tubes) from a flatbed scan,
lets a technician review and correct the result, and saves/exports it. Runs as a small web app on the
lab computer that the scanner (Plustek OpticBook 4800) is attached to.

## Install (once) and use

On the lab computer, in a terminal, once:

```bash
git clone https://github.com/jensenlab/RackReader && cd RackReader
./install/install-macos.sh
```

This installs libdmtx and the Python dependencies and registers a background service that starts at every
login (no terminal needed afterwards). Then just open **https://jensenlab.github.io/RackReader/**.
The page is a static site (deployed by `.github/workflows/deploy.yml`, like PlateTagsWebApp); it talks to
the service on the same computer at `http://127.0.0.1:8000`, which holds the scanner, decoding and data
(`~/RackReaderData`). Use Chrome, Edge or Firefox: Safari blocks an https page from reaching localhost
(use `http://127.0.0.1:8000` there; the service also serves the app itself once `frontend` is built).
Chrome may ask once to allow the site to connect to devices on your network: allow it.
Remove with `./install/uninstall-macos.sh`. On Windows see [INSTALL-WINDOWS.md](INSTALL-WINDOWS.md). Close the Image Capture app: it holds the scanner.

Development: `python -m rackreader` (needs `DYLD_LIBRARY_PATH=/opt/homebrew/lib` on macOS), and
`cd frontend && npm run dev`. The Pages site only works for browsers on the computer running the service.

Settings (environment variables): `RACKREADER_DATA` (default `~/RackReaderData`), `RACKREADER_SCANNER`
(`auto|macos|windows|mock`), `RACKREADER_DPI` (600), `RACKREADER_SCAN_AREA` (`x,y,w,h` in inches, to
scan only the holder), `RACKREADER_HOST`/`RACKREADER_PORT`, `RACKREADER_ORIGINS` (allowed web origins),
`CHESSINV_URL` (read-only barcode lookup). `RACKREADER_SCANNER=mock` replays `testImages/`.

The rack is found wherever it sits on the glass, crooked by up to about 30° or turned a quarter either way, so nothing needs
setting up. To scan only the part of the glass around the holder (faster, smaller images), open Settings, put the holder on the
scanner and press **Calibrate**; it scans the whole glass once, shows the area it found, and saves it when you accept.
Calibrate again if the holder is moved. A saved calibration overrides `RACKREADER_SCAN_AREA`.

## The inventory (standalone)

No other system is needed. It is built around **box spreadsheets**: one sheet per real 96-position box listing what is in each
position. Import them under **Settings** (.xlsx or .csv): a list with `Box` and `Box Position` columns (plus optionally `Scan Barcode`,
`Name`/`Culture ID`, `Description`), or a plate-map grid (columns 1-12, rows A-H). Every other column is kept as a searchable field.
Boxes listed this way wait as *pending* until a scan of the physical box is confirmed and linked ("Which box is this?"), which
attaches each tube's barcode to the position it sits in. Stock lists of containers that cannot be scanned are not what this is for.

- **Boxes** browses boxes like files, as icons or a list (your choice is remembered). **+** makes a new box (8×12, 9×9, 10×10 or 5×5), a new
  folder, or imports a spreadsheet. Folders are just labels for freezers and shelves (`/-80 Freezer/Shelf 2`): make, rename and delete
  empty ones, and drag a box onto a folder or a breadcrumb to move it. Opening a box shows an editable grid. To put a tube in a box
  without a flatbed scan, pick a position and type or hand-scan its barcode (a USB scanner is just keyboard input); the cursor moves on
  to the next empty position. A tube already in another box moves here. The camera reader itself still reads 8×12 racks only.
- **Table** is a spreadsheet of all stocks with a search box on top (scan a tube barcode, or type a name, strain, media; every word must
  match somewhere). Click a cell to edit it (name, box, position, any column), click a header to sort, type under
  a header to filter, add or delete rows.
- **Tubes move.** Before you confirm a scan, the Saved racks tab shows what will change in the inventory: tubes moved inside the box, moved in
  from another box, new tubes, tubes no longer in the box. Confirming records every tube at the position the scan found it (a tube is in
  one place at a time; a tube that left the box keeps its record but has no box). Export it all as CSV.

## CHESSInventory (optional add-on)

Enter the server address and a user token under Settings. After a rack is confirmed, **Preview moves** lists the tubes that would be
moved into the rack's container there (`POST /api/locations/ID/move`), and **Move** does it. The rack and tubes must already exist
there under their barcodes; this tool creates nothing in CHESSInventory and models nothing of it. Untested against a real server.

## Windows

**Step-by-step install guide: [INSTALL-WINDOWS.md](INSTALL-WINDOWS.md).**

`install\install-windows.ps1` (PowerShell; Python 3.10+ from python.org with "Add to PATH") sets up a virtual environment,
installs the dependencies, checks that the barcode library loads, registers a logon task and waits until the service answers.
The task starts at every logon, restarts on failure and keeps running on battery. Remove it with `install\uninstall-windows.ps1`.

**Getting it onto the PC:** `install/package-release.sh` (on the Mac; needs Node) writes `release/RackReader.zip` with the web app
built in, so the PC needs only Python. Pushing a `v*` tag builds the same zip as a GitHub release. Unzip it, then run the installer.

Scanning uses WIA (built into Windows, nothing to install) through `rackreader/scanner/native/windows_scan.ps1`. The service has
no console window, so its log is `%USERPROFILE%\RackReaderData\service.log`. **None of this has run on Windows yet**; the
command-line handling, status caching and log redirection are covered by tests with a stand-in helper.

If something does not work, in order:

1. `.venv\Scripts\python.exe -m rackreader` in a PowerShell window shows errors directly. "barcode library did not load" means
   the Microsoft Visual C++ Redistributable (x64) is missing: https://aka.ms/vs/17/release/vc_redist.x64.exe
2. `powershell -File rackreader\scanner\native\windows_scan.ps1 probe` prints `{"event":"ready","name":...}` when WIA sees the
   scanner. "No scanner found" points at the driver or the cable; check that the scanner works in "Windows Fax and Scan".
3. `powershell -File rackreader\scanner\native\windows_scan.ps1 inspect` lists every property the driver exposes (with ranges and
   allowed values). Run it first on a new PC: it shows whether 600 dpi, grayscale and a scan area are accepted. The service also
   refuses a scan whose size does not match the requested area, saying that the driver ignored it.
4. `powershell -File rackreader\scanner\native\windows_scan.ps1 scan -Dpi 300 -Out C:\temp\test.png` makes a test scan.
   If the image is the wrong size or colour, a property name in the helper does not match what the OpticBook driver exposes
   (the helper ignores properties a driver lacks, so this is the likeliest fix: print `$item.Properties` to see the names).
5. Close any other scanning program (including Plustek's own software): WIA allows one at a time.
6. The Pages site must reach `http://127.0.0.1:8000` from the browser; a security product that blocks localhost would stop it.

## How it works

- `rackreader/vision/`: finds the dark holder, fits the 8x12 well lattice, decodes each well with a
  cascade of image variants, validates codes against the tube formats (`\d{10}` Thermo, `AL\d{8}` Altemis),
  reads the rack's box code (it sits in the H12 corner) to decide orientation (A1 top-left, or loaded 180°). Scans are normalized to
  300 dpi for locating and decoding; dot-peened codes that fail are re-read from the scan at its full resolution, so
  scanning at 600 dpi (the default) is recommended. Wells are `ok`, `suspect`, `unreadable` or `empty`.
- `rackreader/scanner/`: macOS via a Swift ImageCaptureCore helper (compiled on first use); Windows (WIA) via a PowerShell helper (written, untested on real hardware).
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

Scanning from the web app on the real scanner after the rewrite, the whole Windows path (WIA helper, installer), 9x9 cryo boxes and UUID tube codes (the reader is built for 8x12 racks), the A1 naming convention against racks
with known contents, and the `empty` threshold on racks with missing tubes.
