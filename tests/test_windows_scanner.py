import sys

from rackreader.scanner import base, windows
from rackreader.scanner.base import ScannerError


def fake_helper(tmp_path, body):
    """A stand-in for the PowerShell helper: a Python script printing the JSON events the real one would."""
    f = tmp_path / "helper.py"
    f.write_text(body)
    return lambda *args: [sys.executable, str(f), *args]


def test_probe_and_scan_parse_events(tmp_path, monkeypatch):
    monkeypatch.setattr(windows, "_cmd", fake_helper(tmp_path, f'''
import json, sys
if sys.argv[1] == "probe":
    print(json.dumps({{"event": "ready", "name": "OpticBook"}}))
else:
    out = sys.argv[sys.argv.index("-Out") + 1]
    open(out, "wb").write(b"png")
    print(json.dumps({{"event": "saved", "path": out}}))
'''))
    s = windows.WindowsScanner()
    assert s.status().ready and s.status().name == "OpticBook"
    assert s.scan(tmp_path / "out", "abc", 300, (0, 0, 8, 11)).name == "abc.png"


def test_error_events_map_to_kinds(tmp_path, monkeypatch):
    monkeypatch.setattr(windows, "_cmd", fake_helper(tmp_path, '''
import json, sys
print(json.dumps({"event": "error", "kind": "busy", "message": "busy"}))
sys.exit(4)
'''))
    st = windows.WindowsScanner().status()
    assert not st.ready and st.kind == "busy"
    try:
        windows.WindowsScanner().scan(tmp_path, "x", 300)
        assert False
    except ScannerError as e:
        assert e.kind == "busy"


def test_missing_powershell_is_reported(monkeypatch):
    monkeypatch.setattr(windows, "_cmd", lambda *a: ["definitely-not-a-program-xyz", *a])
    assert windows.WindowsScanner().status().kind == "unsupported"


def test_helper_runs_without_a_console_window_on_windows(monkeypatch):
    seen = {}

    class Done:
        stdout, stderr, returncode = "", "", 0

    monkeypatch.setattr(base.subprocess, "run", lambda cmd, **kw: seen.update(kw) or Done())
    monkeypatch.setattr(base.sys, "platform", "win32")
    base.run_helper(["x"], 5)
    assert seen["creationflags"] == 0x08000000
    monkeypatch.setattr(base.sys, "platform", "darwin")
    base.run_helper(["x"], 5)
    assert seen["creationflags"] == 0


def test_status_is_cached_for_a_few_seconds(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(base, "run_helper", lambda cmd, timeout: calls.append(cmd) or [{"event": "ready", "name": "S"}])
    monkeypatch.setattr(windows, "run_helper", base.run_helper)
    s = windows.WindowsScanner()
    s.status(); s.status()
    assert len(calls) == 1
    s._seen = (s._seen[0] - 60, s._seen[1])
    s.status()
    assert len(calls) == 2


def test_service_without_console_streams_logs_to_a_file(tmp_path, monkeypatch):
    import rackreader.__main__ as m
    monkeypatch.setattr(m.sys, "stdout", None)
    monkeypatch.setattr(m.sys, "stderr", None)
    m.ensure_streams(tmp_path / "data")
    m.sys.stderr.write("hello\n")
    assert "hello" in (tmp_path / "data" / "service.log").read_text()
