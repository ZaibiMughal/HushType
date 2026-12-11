"""Usage stats for the Home page: words dictated, speaking speed, time saved.

Daily totals live in ~/Library/Application Support/HushType/stats.json
(history keeps only the last
500 dictations, so lifetime totals need their own file). Only counts are
stored, never text.
"""
import json
from datetime import date, datetime, timedelta
from pathlib import Path

TYPING_WPM = 40  # average typing speed, for "time saved"


def _load(path: Path) -> dict:
    try:
        return json.loads(Path(path).read_text())
    except (OSError, json.JSONDecodeError):
        return {"days": {}}


def _save(path: Path, data: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1))


def _words(text: str) -> int:
    return len(text.split())


def record(path: Path, text: str, seconds: float, day: date | None = None) -> None:
    data = _load(path)
    key = (day or date.today()).isoformat()
    d = data.setdefault("days", {}).setdefault(key, {"words": 0, "seconds": 0.0,
                                                     "count": 0})
    d["words"] += _words(text)
    d["seconds"] = round(d["seconds"] + seconds, 2)
    d["count"] += 1
    _save(path, data)


def seed_from_history(path: Path, history_path: Path) -> None:
    """Build the stats file from existing history the first time."""
    if Path(path).exists() or not Path(history_path).exists():
        return
    data = {"days": {}}
    for line in Path(history_path).read_text().splitlines():
        try:
            entry = json.loads(line)
            day = datetime.fromisoformat(entry["ts"]).astimezone().date()
        except (ValueError, KeyError, TypeError):
            continue
        if entry["text"].startswith("["):
            continue  # notes, formats, saved recordings, edits
        d = data["days"].setdefault(day.isoformat(),
                                    {"words": 0, "seconds": 0.0, "count": 0})
        d["words"] += _words(entry["text"])
        d["seconds"] = round(d["seconds"] + float(entry.get("duration_sec", 0)), 2)
        d["count"] += 1
    _save(path, data)


def summary(path: Path, today: date | None = None) -> dict:
    today = today or date.today()
    days = _load(path).get("days", {})
    total_words = sum(d["words"] for d in days.values())
    total_seconds = sum(d["seconds"] for d in days.values())
    week_start = today - timedelta(days=6)
    week = [(today - timedelta(days=i)).isoformat() for i in range(6, -1, -1)]
    streak, day = 0, today
    if day.isoformat() not in days:
        day -= timedelta(days=1)  # today not dictated yet: streak still counts
    while day.isoformat() in days:
        streak += 1
        day -= timedelta(days=1)
    speaking_min = total_seconds / 60
    wpm = round(total_words / speaking_min) if speaking_min >= 0.5 else 0
    saved_min = max(0.0, total_words / TYPING_WPM - speaking_min)
    return {
        "total_words": total_words,
        "dictations": sum(d["count"] for d in days.values()),
        "week_words": sum(days[k]["words"] for k in days
                          if k >= week_start.isoformat()),
        "wpm": wpm,
        "minutes_saved": round(saved_min),
        "streak_days": streak,
        "week": [{"day": k, "words": days.get(k, {}).get("words", 0)} for k in week],
    }
