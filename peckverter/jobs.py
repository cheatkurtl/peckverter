"""Job-Verwaltung und Single-Instance-IPC für Rechtsklick-Aufrufe."""
from __future__ import annotations

import json
import socket
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor

from . import engines

PORT = 47613


class Job:
    _ids = 0

    def __init__(self, src: str, target: str):
        Job._ids += 1
        self.id = Job._ids
        self.src = src
        self.target = target
        self.state = "wait"        # wait | run | done | error
        self.progress: float | None = 0.0
        self.text = "Wartet …"
        self.outputs: list[str] = []
        self.error = ""
        self.started = 0.0
        self.finished = 0.0


class Runner:
    def __init__(self, workers: int = 2):
        self.pool = ThreadPoolExecutor(max_workers=workers)

    def submit(self, job: Job):
        job.state = "wait"
        job.text = "Wartet …"
        job.progress = 0.0
        self.pool.submit(self._run, job)

    @staticmethod
    def _run(job: Job):
        job.state = "run"
        job.started = time.time()
        job.text = "Startet …"

        def prog(frac, text):
            job.progress = frac
            job.text = text

        try:
            job.outputs = engines.convert(job.src, job.target, prog)
            job.progress = 1.0
            job.state = "done"
            secs = time.time() - job.started
            job.text = f"Fertig in {secs:.1f} s" if secs < 60 else f"Fertig in {secs / 60:.1f} min"
        except Exception as e:  # noqa: BLE001
            job.state = "error"
            msg = str(e).strip() or e.__class__.__name__
            if not isinstance(e, engines.ConvertError):
                traceback.print_exc()
            job.error = msg
            job.text = msg.splitlines()[0][:120] if msg else "Fehler"
        job.finished = time.time()


# ---------------------------------------------------------------- IPC
def try_become_server(on_request) -> socket.socket | None:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", PORT))
    except OSError:
        s.close()
        return None
    s.listen(16)

    def loop():
        while True:
            try:
                conn, _ = s.accept()
            except OSError:
                return
            try:
                data = b""
                conn.settimeout(3)
                while True:
                    chunk = conn.recv(65536)
                    if not chunk:
                        break
                    data += chunk
                req = json.loads(data.decode("utf-8"))
                if req.get("app") == "peckverter":
                    on_request(req)
            except Exception:
                pass
            finally:
                conn.close()

    threading.Thread(target=loop, daemon=True).start()
    return s


def send_to_server(req: dict) -> bool:
    req = dict(req, app="peckverter")
    for _ in range(25):
        try:
            with socket.create_connection(("127.0.0.1", PORT), timeout=1) as c:
                c.sendall(json.dumps(req).encode("utf-8"))
            return True
        except OSError:
            time.sleep(0.2)
    return False
