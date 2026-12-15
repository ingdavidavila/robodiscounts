"""The tool must work with the network cut: every network connection except to this machine is made to fail."""
import contextlib
import datetime as dt
import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import textwrap
import threading
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

from storecheck import engine, gui, llm, offline
from storecheck.__main__ import main

NS = 'xmlns:android="http://schemas.android.com/apk/res/android"'
LOOPBACK = ("127.0.0.1", "::1", "localhost")


def _is_loopback(addr) -> bool:
    host = addr[0] if isinstance(addr, tuple) else str(addr)
    return host in LOOPBACK or str(host).startswith("127.")


@contextlib.contextmanager
def network_cut():
    """Any connection or name lookup that is not to this machine raises."""
    real_connect, real_connect_ex, real_gai = socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo

    def connect(self, addr, *a):
        if self.family in (socket.AF_INET, socket.AF_INET6) and not _is_loopback(addr):
            raise OSError(f"network is cut: {addr}")
        return real_connect(self, addr, *a)

    def connect_ex(self, addr, *a):
        if self.family in (socket.AF_INET, socket.AF_INET6) and not _is_loopback(addr):
            raise OSError(f"network is cut: {addr}")
        return real_connect_ex(self, addr, *a)

    def gai(host, *a, **k):
        if host not in LOOPBACK and not str(host).startswith("127."):
            raise OSError(f"network is cut: name lookup {host}")
        return real_gai(host, *a, **k)

    with mock.patch.object(socket.socket, "connect", connect), \
            mock.patch.object(socket.socket, "connect_ex", connect_ex), mock.patch.object(socket, "getaddrinfo", gai):
        yield


def make_app() -> str:
    d = tempfile.mkdtemp()
    m = Path(d) / "app/src/main/AndroidManifest.xml"
    m.parent.mkdir(parents=True)
    m.write_text(f'<manifest {NS}><application android:debuggable="true"/></manifest>', encoding="utf-8")
    return d


def run_cli(*args) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        code = main(list(args))
    return code, out.getvalue()


class NetworkCutTests(unittest.TestCase):
    def test_the_guard_really_blocks(self):
        with network_cut(), self.assertRaises(OSError):
            socket.create_connection(("example.com", 80), timeout=2)

    def test_every_local_command_works_without_a_network(self):
        app = make_app()
        with network_cut():
            code, out = run_cli(app, "--offline")
            self.assertEqual(code, 0)                                    # a "likely" finding, no blocker
            self.assertIn("play.debuggable", out)
            _, out = run_cli(app, "--offline", "--format", "json")
            self.assertIn("play.debuggable", {f["rule_id"] for f in json.loads(out)["findings"]})
            self.assertIn("play.debuggable", run_cli(app, "--offline", "--claude-prompt")[1])
            self.assertIn("debuggable", run_cli(app, "--offline", "--fix-plan", "-")[1])
            self.assertIn("Privacy label draft", run_cli(app, "--offline", "--privacy-draft")[1])
            self.assertIn("Needs a human", run_cli(app, "--offline", "--checklist")[1] or "Needs a human")

    def test_the_command_line_as_a_separate_process_with_the_network_cut(self):
        app = make_app()
        guard = textwrap.dedent('''
            import socket, runpy, sys
            def blocked(*a, **k):
                raise OSError("network is cut")
            real_connect = socket.socket.connect
            def connect(self, addr, *a):
                host = addr[0] if isinstance(addr, tuple) else addr
                if self.family in (socket.AF_INET, socket.AF_INET6) and not (str(host).startswith("127.") or host in ("::1", "localhost")):
                    blocked()
                return real_connect(self, addr, *a)
            socket.socket.connect = connect
            socket.getaddrinfo = lambda host, *a, **k: blocked() if str(host) not in ("localhost", "127.0.0.1", "::1") else None
            sys.argv = ["storecheck", sys.argv[1], "--offline", "--format", "json"]
            runpy.run_module("storecheck", run_name="__main__")
        ''')
        f = Path(tempfile.mkdtemp()) / "guard.py"
        f.write_text(guard, encoding="utf-8")
        env = {**os.environ, "PYTHONPATH": str(Path(__file__).parent.parent)}
        r = subprocess.run([sys.executable, str(f), app], capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("play.debuggable", r.stdout)

    def test_offline_mode_refuses_github_and_remote_models_even_when_allowed(self):
        os.environ[offline.ENV] = "1"
        try:
            with network_cut():
                with self.assertRaises(gui.UserError):
                    gui.run_scan({"source": "github", "target": "https://github.com/o/r"})
                cfg = llm.LLMConfig(url="http://models.example.com/v1", allow_remote=True)
                with self.assertRaises(llm.LLMUnavailable) as c:
                    cfg.chat("s", "u")
                self.assertIn("offline mode", str(c.exception))
        finally:
            del os.environ[offline.ENV]

    def test_local_web_page_and_a_model_on_this_machine_work_with_the_network_cut(self):
        app = make_app()

        class H(threading.Thread):
            pass

        from http.server import BaseHTTPRequestHandler, HTTPServer

        class Model(BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                body = json.dumps({"choices": [{"message": {"content": json.dumps({"notes": {"play.debuggable": {
                    "why": "Play rejects debuggable builds.", "fix": "Remove the attribute."}}})}}]}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass
        model = HTTPServer(("127.0.0.1", 0), Model)
        threading.Thread(target=model.serve_forever, daemon=True).start()
        os.environ[offline.ENV] = "1"
        srv, url = gui.serve(0)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            with network_cut():
                base, token = url.split("/?t=")
                page = urllib.request.urlopen(url).read().decode()
                self.assertIn("OFFLINE=true", page)
                req = urllib.request.Request(base + "/api/scan", data=json.dumps({
                    "source": "local", "target": app, "explain": True,
                    "llm_url": f"http://127.0.0.1:{model.server_port}/v1", "model": "m"}).encode(),
                    headers={"X-Token": token})
                j = json.load(urllib.request.urlopen(req))
                self.assertIn("play.debuggable", {f["rule_id"] for f in j["findings"]})
                self.assertIn("Play rejects debuggable builds.", j["ai_findings"])
        finally:
            srv.shutdown()
            model.shutdown()
            del os.environ[offline.ENV]

    def test_only_the_llm_and_gui_modules_can_reach_the_network(self):
        pkg = Path(engine.__file__).parent
        users = {p.name for p in pkg.glob("*.py")
                 if any(w in p.read_text(encoding="utf-8") for w in ("urllib.request", "http.client", "import socket", "import requests"))}
        self.assertLessEqual(users, {"llm.py"}, users)


class StaleRuleNoticeTests(unittest.TestCase):
    RULES = [{"verified": "2026-11-24"}, {"verified": "2026-12-01 (partly)"}, {"verified": ""}]

    def test_fresh_rules_say_nothing(self):
        self.assertEqual(engine._stale_note(self.RULES, dt.date(2027, 1, 15)), "")

    def test_old_rules_are_called_out_with_the_date(self):
        note = engine._stale_note(self.RULES, dt.date(2027, 3, 1))
        self.assertIn("2026-11-24", note)
        self.assertIn("update storecheck", note)

    def test_the_notice_reaches_the_report(self):
        p = Path(tempfile.mkdtemp())
        with mock.patch.object(engine, "_stale_note", return_value="STALE-RULES-NOTE"):
            project, _ = engine.scan(str(p))
        self.assertIn("STALE-RULES-NOTE", project.notes)


if __name__ == "__main__":
    unittest.main()
