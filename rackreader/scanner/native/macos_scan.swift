// Flatbed scanner helper for macOS (ImageCaptureCore). Prints one JSON object per line on stdout.
//   macos_scan probe
//   macos_scan scan --dpi 300 --out DIR --name NAME [--area x,y,w,h] [--timeout SECONDS]
// --area is in inches; the default is the whole bed. Exit codes: 0 ok, 3 timeout, 4 busy, 5 no scanner, 6 other.
import Foundation
import ImageCaptureCore

func emit(_ d: [String: Any]) {
    if let data = try? JSONSerialization.data(withJSONObject: d), let s = String(data: data, encoding: .utf8) {
        print(s); fflush(stdout)
    }
}
func fail(_ code: Int32, _ kind: String, _ message: String) -> Never {
    emit(["event": "error", "kind": kind, "message": message]); exit(code)
}

let args = CommandLine.arguments
guard args.count >= 2, ["probe", "scan"].contains(args[1]) else { fail(6, "usage", "usage: macos_scan probe | scan --dpi N --out DIR --name NAME") }
let mode = args[1]
func opt(_ name: String) -> String? { if let i = args.firstIndex(of: name), i + 1 < args.count { return args[i + 1] }; return nil }
let dpi = Int(opt("--dpi") ?? "300") ?? 300
let outDir = URL(fileURLWithPath: opt("--out") ?? ".")
let docName = opt("--name") ?? "scan"
let timeout = Double(opt("--timeout") ?? "180") ?? 180
let area = opt("--area")?.split(separator: ",").compactMap { Double($0) }

class Runner: NSObject, ICDeviceBrowserDelegate, ICScannerDeviceDelegate {
    var device: ICScannerDevice?
    var started = false
    var configured = false

    func deviceBrowser(_ b: ICDeviceBrowser, didAdd d: ICDevice, moreComing: Bool) {
        guard device == nil, let s = d as? ICScannerDevice else { return }
        device = s; s.delegate = self
        emit(["event": "found", "name": s.name ?? "scanner"])
        s.requestOpenSession()
    }
    func deviceBrowser(_ b: ICDeviceBrowser, didRemove d: ICDevice, moreGoing: Bool) {
        if d == device { fail(6, "removed", "the scanner was disconnected") }
    }
    func didRemove(_ device: ICDevice) {}
    func device(_ device: ICDevice, didCloseSessionWithError error: Error?) {}
    func device(_ device: ICDevice, didOpenSessionWithError error: Error?) {
        // -47 (fBusyErr): another app, usually Apple's Image Capture, holds the scanner
        if let e = error as NSError? {
            if Int32(truncatingIfNeeded: e.code) == -47 { fail(4, "busy", "the scanner is in use by another app; quit Image Capture and try again") }
            fail(6, "open", "could not open the scanner (\(e.code))")
        }
    }
    func deviceDidBecomeReady(_ device: ICDevice) {
        guard !started, let s = device as? ICScannerDevice else { return }
        started = true
        if mode == "probe" {
            let u = s.selectedFunctionalUnit
            emit(["event": "ready", "name": s.name ?? "scanner", "max_dpi": u.supportedResolutions.last ?? 0,
                  "width_in": u.physicalSize.width, "height_in": u.physicalSize.height])
            s.requestCloseSession(); exit(0)
        }
        s.requestSelect(.flatbed)
    }
    func scannerDevice(_ scanner: ICScannerDevice, didSelect functionalUnit: ICScannerFunctionalUnit, error: Error?) {
        if let e = error { fail(6, "select", "could not select the flatbed: \(e.localizedDescription)") }
        // the driver reports the unit twice and only fills in its limits a moment after the first
        guard !configured else { return }
        configured = true
        DispatchQueue.main.asyncAfter(deadline: .now() + 2) { self.beginScan(scanner) }
    }
    func beginScan(_ s: ICScannerDevice) {
        let u = s.selectedFunctionalUnit
        u.measurementUnit = .inches
        u.pixelDataType = .gray
        u.bitDepth = .depth8Bits
        u.resolution = dpi
        if let a = area, a.count == 4 {
            u.scanArea = NSRect(x: a[0], y: a[1], width: a[2], height: a[3])
        } else {
            u.scanArea = NSRect(x: 0, y: 0, width: u.physicalSize.width, height: u.physicalSize.height)
        }
        s.transferMode = .fileBased
        s.downloadsDirectory = outDir
        s.documentName = docName
        s.documentUTI = "public.png"
        emit(["event": "scanning", "dpi": dpi])
        s.requestScan()
    }
    func scannerDevice(_ scanner: ICScannerDevice, didScanTo url: URL) { emit(["event": "saved", "path": url.path]) }
    func scannerDevice(_ scanner: ICScannerDevice, didCompleteScanWithError error: Error?) {
        if let e = error { fail(6, "scan", "the scan failed: \(e.localizedDescription)") }
        scanner.requestCloseSession()
        emit(["event": "done"]); exit(0)
    }
}

let runner = Runner()
let browser = ICDeviceBrowser()
browser.delegate = runner
browser.browsedDeviceTypeMask = ICDeviceTypeMask(rawValue: ICDeviceTypeMask.scanner.rawValue | ICDeviceLocationTypeMask.local.rawValue)!
browser.start()
DispatchQueue.main.asyncAfter(deadline: .now() + 8) { if runner.device == nil { fail(5, "none", "no scanner found; is it plugged in and powered on?") } }
DispatchQueue.main.asyncAfter(deadline: .now() + timeout) { fail(3, "timeout", "the scanner did not finish within \(Int(timeout)) s") }
RunLoop.main.run()
