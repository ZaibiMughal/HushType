import json
import os
import re
import tempfile
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

DAY_CHOICES = (1, 7, 14, 30)  # how long history is kept, which Home also lists
DEFAULT_DAYS = 7
# settings saved before the span setting: keep the old rule (no age limit,
# only MAX_ENTRIES) until the person picks a span; Home lists this many days
LEGACY_LIST_DAYS = 30
MAX_ENTRIES = 5000  # keeps the file small even on very busy days

# one writer at a time: a dictation saved while Settings prunes or clears
_LOCK = threading.Lock()

# notes and platform formats are stored as "[NOTE] ..." / "[gmail] ..."
_TAG = re.compile(r"^\[[A-Za-z]+\] ")


def keep_days(cfg: dict) -> int | None:
    """Days of history to keep, or None for settings saved before the span
    setting (no age limit). Any other bad value falls back to the default."""
    days = cfg.get("recent_days")
    if days is None and "recent_days" in cfg:
        return None
    return days if type(days) is int and days in DAY_CHOICES else DEFAULT_DAYS


def list_days(cfg: dict) -> int:
    """Days of dictations Home lists."""
    return keep_days(cfg) or LEGACY_LIST_DAYS


def append(
    text: str,
    duration_sec: float,
    history_path: Path,
    days: int | None = DEFAULT_DAYS,
) -> None:
    """Add a dictation and drop lines older than days (None: no age limit)."""
    history_path = Path(history_path)
    entry = {
        "ts": datetime.now(UTC).isoformat(timespec="seconds"),
        "text": text,
        "duration_sec": round(duration_sec, 2),
    }
    with _LOCK:
        lines = _read(history_path)
        lines.append(json.dumps(entry, ensure_ascii=False))
        if days is not None:
            cutoff = datetime.now(UTC) - timedelta(days=days)
            lines = [line for line in lines if _newer_than(line, cutoff)]
        _write(history_path, lines[-MAX_ENTRIES:])


def count_older(history_path: Path, days: int, now: datetime | None = None) -> int:
    """How many dictations keeping only the last days would delete."""
    cutoff = (now or datetime.now(UTC)) - timedelta(days=days)
    return sum(not _newer_than(line, cutoff) for line in _read(Path(history_path)))


def prune(history_path: Path, days: int, now: datetime | None = None) -> int:
    """Delete dictations older than days; returns how many were deleted."""
    history_path = Path(history_path)
    cutoff = (now or datetime.now(UTC)) - timedelta(days=days)
    with _LOCK:
        lines = _read(history_path)
        kept = [line for line in lines if _newer_than(line, cutoff)]
        if len(kept) < len(lines):
            _write(history_path, kept)
        return len(lines) - len(kept)


def clear(history_path: Path) -> None:
    """Delete every dictation."""
    with _LOCK:
        _write(Path(history_path), [])


def _read(history_path: Path) -> list[str]:
    if not history_path.exists():
        return []
    return history_path.read_text().strip().splitlines()


def _write(history_path: Path, lines: list[str]) -> None:
    """Replace the file in one step, so a reader never sees half of it."""
    history_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=history_path.parent, prefix=".history.")
    try:
        with os.fdopen(fd, "w") as f:
            f.write("\n".join(lines) + "\n" if lines else "")
        os.replace(tmp, history_path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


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


def recent(history_path: Path, n: int) -> list[dict]:
    """The newest n readable entries, newest first, as {"ts", "text"} with
    the note/format tag stripped like last_text. Broken lines are skipped."""
    history_path = Path(history_path)
    if not history_path.exists():
        return []
    found = []
    for line in reversed(history_path.read_text().strip().splitlines()):
        if len(found) == n:
            break
        try:
            entry = json.loads(line)
            text = _TAG.sub("", entry["text"], count=1)
        except (json.JSONDecodeError, KeyError, TypeError):
            continue
        if isinstance(text, str) and text:
            found.append({"ts": str(entry.get("ts", "")), "text": text})
    return found
