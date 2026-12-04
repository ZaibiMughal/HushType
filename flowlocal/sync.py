"""Offline-first Supabase sync: writes queue to a local JSONL outbox and a
background worker flushes them to PostgREST in order.

Rules:
- Network/5xx failure: keep the row and everything after it (order preserved),
  retry on the next flush.
- 4xx failure (bad row, constraint): move that row to a dead-letter file and
  continue, so one bad row can never wedge the queue.
"""
import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

from flowlocal.config import CONFIG_DIR

OUTBOX_PATH = CONFIG_DIR / "outbox.jsonl"
DEADLETTER_PATH = CONFIG_DIR / "outbox.dead.jsonl"


def _post(url: str, key: str, row: dict, timeout: float = 10) -> None:
    req = urllib.request.Request(
        url, data=json.dumps(row).encode(), method="POST",
        headers={
            "Content-Type": "application/json",
            "apikey": key,
            "Authorization": f"Bearer {key}",
            "Prefer": "return=minimal",
        })
    urllib.request.urlopen(req, timeout=timeout).read()


def enqueue(table: str, row: dict, outbox_path: Path = None) -> None:
    path = Path(outbox_path or OUTBOX_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        f.write(json.dumps({"table": table, "row": row}, ensure_ascii=False) + "\n")


def flush(supabase_url: str, key: str, outbox_path: Path = None,
          post=_post, deadletter_path: Path = None) -> int:
    """Send queued rows in order. Returns number successfully sent."""
    path = Path(outbox_path or OUTBOX_PATH)
    dead = Path(deadletter_path or DEADLETTER_PATH)
    if not path.exists():
        return 0
    lines = path.read_text().splitlines()
    remaining, sent = [], 0
    stopped = False
    for i, line in enumerate(lines):
        if stopped:
            remaining.append(line)
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue  # drop corrupt line
        try:
            post(f"{supabase_url}/rest/v1/{item['table']}", key, item["row"])
            sent += 1
        except urllib.error.HTTPError as e:
            if 400 <= e.code < 500:
                dead.parent.mkdir(parents=True, exist_ok=True)
                with dead.open("a") as f:
                    f.write(line + "\n")
            else:
                remaining.append(line)
                stopped = True
        except Exception:
            remaining.append(line)
            stopped = True
    path.write_text("\n".join(remaining) + ("\n" if remaining else ""))
    return sent


class SyncWorker:
    """Periodic background flusher; never blocks the dictation pipeline."""

    def __init__(self, supabase_url: str, key: str, interval_sec: float = 30):
        self._url, self._key = supabase_url, key
        self._interval = interval_sec
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def _run(self):
        while not self._stop.wait(self._interval):
            try:
                flush(self._url, self._key)
            except Exception:
                pass  # never let sync kill the worker

    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
