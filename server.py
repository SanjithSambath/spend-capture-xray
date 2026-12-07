"""Local server for the live run: serves site/ and streams pipeline progress (SSE).

    uv run python server.py            # http://localhost:8765
"""
from __future__ import annotations

import json
import os
import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from xray import pipeline  # noqa: E402
from xray.config import data_dir  # noqa: E402

PORT = int(os.environ.get("PORT", "8765"))


class RunState:
    def __init__(self):
        self.lock = threading.Condition()
        self.events = []
        self.running = False
        self.gen = 0

    def start(self, offline: bool):
        with self.lock:
            if self.running:
                return
            self.running = True
            self.events = []
            self.gen += 1
        threading.Thread(target=self._run, args=(offline,), daemon=True).start()

    def _sink(self, ev):
        with self.lock:
            self.events.append(ev)
            self.lock.notify_all()

    def _run(self, offline):
        try:
            r1 = pipeline.run("default", 1, offline, sink=self._sink)
            p0 = data_dir("default") / "out" / "result_v0.json"
            r0 = json.loads(p0.read_text()) if p0.exists() else None
            pipeline.export(r1, r0)
            self._sink({"stage": "export", "status": "done", "msg": "site data refreshed", "t": r1["meta"]["runtime_s"]})
        except Exception as ex:  # surface errors to the UI
            self._sink({"stage": "run", "status": "error", "msg": f"{type(ex).__name__}: {ex}"})
        finally:
            with self.lock:
                self.running = False
                self.lock.notify_all()


STATE = RunState()


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):
        if "/api/" in (args[0] if args else ""):
            super().log_message(fmt, *args)

    def end_headers(self):
        if self.path.startswith("/data/"):
            self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_GET(self):
        if self.path.startswith("/api/health"):
            body = json.dumps({"live": True, "running": STATE.running}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path.startswith("/api/run"):
            STATE.start(offline="offline=1" in self.path)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            i = 0
            gen = STATE.gen
            try:
                while True:
                    with STATE.lock:
                        while i >= len(STATE.events) and STATE.running and STATE.gen == gen:
                            STATE.lock.wait(timeout=15)
                        batch = STATE.events[i:]
                        finished = not STATE.running
                    for ev in batch:
                        self.wfile.write(f"data: {json.dumps(ev, default=str)}\n\n".encode())
                    i += len(batch)
                    self.wfile.flush()
                    if finished and i >= len(STATE.events):
                        self.wfile.write(b"event: end\ndata: {}\n\n")
                        self.wfile.flush()
                        return
            except (BrokenPipeError, ConnectionResetError):
                return
        return super().do_GET()


def main():
    handler = partial(Handler, directory=str(ROOT / "site"))
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), handler)
    print(f"X-Ray running at http://localhost:{PORT}  (Ctrl+C to stop)")
    srv.serve_forever()


if __name__ == "__main__":
    main()
