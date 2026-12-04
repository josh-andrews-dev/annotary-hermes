"""Regression test for #78: server.stop() returns stopped=True and deletes pid/launch files even when the server process is still running"""

import subprocess
import sys

from annotary_hermes import paths, server


def test_server_stop_reports_false_when_process_ignores_sigterm(tmp_path, monkeypatch):
    root = tmp_path / "hermes"
    root.mkdir()
    monkeypatch.setenv("HERMES_HOME", str(root))
    data = paths.data_dir(root)
    data.mkdir(parents=True, exist_ok=True)
    proc = subprocess.Popen(
        [sys.executable, "-c",
         "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); print('ready', flush=True); "
         "time.sleep(30)",
         "annotary", "serve", "--data-dir", str(data)],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
    )
    try:
        assert proc.stdout.readline().strip() == "ready"  # SIGTERM before the handler would kill it
        server._pid_file(root).write_text(str(proc.pid))
        server._launch_file(root).write_text(f"{proc.pid} minimal-env\n")
        monkeypatch.setattr(server.time, "sleep", lambda _s: None)
        res = server.stop(root)
        assert res["stopped"] is False
        assert server._pid_file(root).exists()
    finally:
        proc.kill()
        proc.wait(timeout=5)
        proc.stdout.close()


def test_server_stop_treats_a_process_gone_before_the_signal_as_stopped(tmp_path, monkeypatch):
    root = tmp_path / "hermes"
    root.mkdir()
    monkeypatch.setenv("HERMES_HOME", str(root))
    paths.data_dir(root).mkdir(parents=True, exist_ok=True)
    server._pid_file(root).write_text("4242")
    seen = iter([True, False])
    monkeypatch.setattr(server, "_is_our_server", lambda _pid, _root=None: next(seen))

    def gone(_pid, _sig):
        raise ProcessLookupError

    monkeypatch.setattr(server.os, "kill", gone)
    assert server.stop(root) == {"stopped": True, "pid": 4242}
    assert not server._pid_file(root).exists()
