import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

KEEP_DAYS = 30  # Home can list up to 30 days of dictations
MAX_ENTRIES = 5000  # keeps the file small even on very busy days

# notes and platform formats are stored as "[NOTE] ..." / "[gmail] ..."
_TAG = re.compile(r"^\[[A-Za-z]+\] ")


def append(text: str, duration_sec: float, history_path: Path) -> None:
    history_path = Path(history_path)
    history_path.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    if history_path.exists():
        lines = history_path.read_text().strip().splitlines()
    entry = {
        "ts": datetime.now(UTC).isoformat(timespec="seconds"),
        "text": text,
        "duration_sec": round(duration_sec, 2),
    }
    lines.append(json.dumps(entry, ensure_ascii=False))
    cutoff = datetime.now(UTC) - timedelta(days=KEEP_DAYS)
    lines = [line for line in lines if _newer_than(line, cutoff)]
    history_path.write_text("\n".join(lines[-MAX_ENTRIES:]) + "\n")


def entry_time(line: str) -> datetime | None:
    """When a history line was written, or None if it cannot be read."""
    try:
        ts = datetime.fromisoformat(json.loads(line)["ts"])
    except (json.JSONDecodeError, KeyError, TypeError, ValueError):
        return None
    return ts if ts.tzinfo else ts.replace(tzinfo=UTC)


def _newer_than(line: str, cutoff: datetime) -> bool:
    ts = entry_time(line)
    return ts is None or ts >= cutoff  # unreadable lines are kept, not lost


def last_text(history_path: Path) -> str | None:
    """Newest dictation's text without its note/format tag, or None."""
    history_path = Path(history_path)
    if not history_path.exists():
        return None
    for line in reversed(history_path.read_text().strip().splitlines()):
        try:
            return _TAG.sub("", json.loads(line)["text"], count=1)
        except (json.JSONDecodeError, KeyError, TypeError):
            continue
    return None
