import json
import re
from datetime import UTC, datetime
from pathlib import Path

MAX_ENTRIES = 500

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
    history_path.write_text("\n".join(lines[-MAX_ENTRIES:]) + "\n")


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
