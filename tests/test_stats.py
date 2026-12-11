import json
from datetime import date

from hushtype import stats

TODAY = date(2026, 12, 7)


def test_record_and_summary(tmp_path):
    p = tmp_path / "stats.json"
    stats.record(p, "one two three four five six", 3.0, day=TODAY)
    stats.record(p, "seven eight", 1.0, day=TODAY)
    stats.record(p, "nine ten", 1.0, day=date(2026, 12, 6))
    s = stats.summary(p, today=TODAY)
    assert s["total_words"] == 10 and s["dictations"] == 3
    assert s["week_words"] == 10 and s["streak_days"] == 2
    assert s["week"][-1] == {"day": "2026-12-07", "words": 8}
    assert len(s["week"]) == 7
    assert "two" not in p.read_text()  # counts only, never text


def test_streak_survives_until_today_is_dictated(tmp_path):
    p = tmp_path / "stats.json"
    stats.record(p, "hello", 1.0, day=date(2026, 12, 6))
    assert stats.summary(p, today=TODAY)["streak_days"] == 1
    assert stats.summary(p, today=date(2026, 12, 9))["streak_days"] == 0


def test_speed_and_time_saved(tmp_path):
    p = tmp_path / "stats.json"
    stats.record(p, " ".join(["word"] * 150), 60.0, day=TODAY)  # 150 wpm
    s = stats.summary(p, today=TODAY)
    assert s["wpm"] == 150
    assert s["minutes_saved"] == round(150 / stats.TYPING_WPM - 1)


def test_seed_from_history_skips_tagged_entries(tmp_path):
    h = tmp_path / "history.jsonl"
    h.write_text(
        "\n".join(
            json.dumps(e)
            for e in [
                {
                    "ts": "2026-12-07T10:00:00+00:00",
                    "text": "hello there",
                    "duration_sec": 1,
                },
                {
                    "ts": "2026-12-07T11:00:00+00:00",
                    "text": "[NOTE] buy milk",
                    "duration_sec": 1,
                },
                {"ts": "bad", "text": "x"},
            ]
        )
        + "\n"
    )
    p = tmp_path / "stats.json"
    stats.seed_from_history(p, h)
    assert stats.summary(p, today=TODAY)["total_words"] == 2
    stats.seed_from_history(p, h)  # never twice
    assert stats.summary(p, today=TODAY)["dictations"] == 1


def test_empty_summary(tmp_path):
    s = stats.summary(tmp_path / "none.json", today=TODAY)
    assert s["total_words"] == 0 and s["wpm"] == 0 and s["streak_days"] == 0
