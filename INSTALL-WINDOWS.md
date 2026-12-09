# Installing RackReader on a Windows lab computer

This sets up RackReader so it starts by itself every time you log in. You need the Plustek OpticBook 4800 scanner attached by USB.

> **Status:** the Windows scanner path has not yet been run on real hardware. Step 7 says what to send back if something fails.

## Before you start

- Windows 10 or 11, 64-bit.
- **Python 3.10 or newer** from <https://www.python.org/downloads/windows/>. In the installer, tick **"Add python.exe to PATH"**. Python from the Microsoft Store also works.
- The scanner's Windows driver installed, and the scanner working in **Windows Fax and Scan** (or Plustek's own software). Then **close** that program: only one program can use the scanner at a time.

## 1. Get RackReader

Pick one:

- **Zip (easiest, includes the web app):** download `RackReader.zip` from the [Releases page](https://github.com/jensenlab/RackReader/releases), or copy it from whoever built it with `install/package-release.sh`. Right-click it, choose **Extract All**, and put the folder somewhere permanent, such as `C:\RackReader`.
- **Git:** `git clone https://github.com/jensenlab/RackReader C:\RackReader`. The clone does not contain the built web app, so the zip is the better route.

## 2. Run the installer

Open **PowerShell** (Start menu, type "PowerShell"). If you just installed Python, open a new window so it is found. Then:

```powershell
cd C:\RackReader
powershell -ExecutionPolicy Bypass -File install\install-windows.ps1
```

It takes a minute or two. It creates a private Python environment, installs the packages, checks that the barcode library loads, registers a logon task and starts the service. At the end it prints **"RackReader is running and will start at every logon."**

If it says the barcode library did not load, install the [Microsoft Visual C++ Redistributable (x64)](https://aka.ms/vs/17/release/vc_redist.x64.exe) and run the installer again.

## 3. Open the app

Use **Chrome** or **Edge** and go to <http://127.0.0.1:8000>. The scanner pill at the top should show the scanner's name. If it says "no scanner", check the cable and power, and that no other scanning program is open.

## 4. Check what the driver supports (first time on a new computer)

```powershell
powershell -File rackreader\scanner\native\windows_scan.ps1 inspect
```

This prints every setting the scanner driver exposes. Look for the 600 dpi resolution, grayscale and scan-area settings. Keep the output; it is the first thing to send back if scans look wrong.

## 5. Set the scan area (calibration)

In the app open **Settings, Calibration** and run the calibration with the **empty holder** on the glass. It scans the whole glass, finds the holder and saves the area that every later scan will cover. Do this again whenever the holder is moved.

## 6. Scan a rack

Put the rack in the holder, press **Scan**, review the result, correct any unreadable wells and confirm. Scans are kept in `%USERPROFILE%\RackReaderData`.

## 7. If something does not work

| Symptom | What to do |
| --- | --- |
| The page does not load | In PowerShell run `C:\RackReader\.venv\Scripts\python.exe -m rackreader` to see the error directly. |
| "No scanner found" | Check cable and power; close Plustek software; run `windows_scan.ps1 probe`. |
| "the scanner returned ... px but ... was asked for" | The driver ignored the scan area or resolution. Send the `inspect` output. |
| Wrong size or colour in a test scan | `windows_scan.ps1 scan -Dpi 300 -Out C:\temp\test.png`, then send the image and the `inspect` output. |
| Anything else | Send `%USERPROFILE%\RackReaderData\service.log`. |

Send these to whoever maintains the tool, or open an issue at <https://github.com/jensenlab/RackReader/issues>.

## Updating and removing

- **Update:** unzip the new release over the same folder (or `git pull`), then run the installer again. Your scans and settings in `RackReaderData` are kept.
- **Remove:** `powershell -ExecutionPolicy Bypass -File install\uninstall-windows.ps1`. Scans stay in `%USERPROFILE%\RackReaderData`.
