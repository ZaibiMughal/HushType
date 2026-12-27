from datetime import UTC, datetime

from hushtype.menu import PREVIEW_CHARS, recent_rows

NOW = datetime(2026, 12, 27, 15, 0, tzinfo=UTC)


def test_rows_always_show_the_date_and_local_time():
    rows = recent_rows(
        [
            {"ts": "2026-12-27T14:05:00+00:00", "text": "Today."},
            {"ts": "2026-12-26T09:30:00+00:00", "text": "Yesterday."},
        ],
        NOW,
    )
    assert rows == [
        ("27 Dec 14:05  Today.", "Today."),
        ("26 Dec 09:30  Yesterday.", "Yesterday."),
    ]


def test_rows_put_long_text_on_one_short_line_and_keep_the_full_text():
    text = "line one\n\nline two " + "word " * 30
    ((title, full),) = recent_rows([{"ts": "bad time", "text": text}], NOW)
    assert "\n" not in title
    assert title.endswith("…") and len(title) <= PREVIEW_CHARS + 1
    assert title.startswith("line one line two")
    assert full == text


def test_rows_with_the_same_title_stay_separate():
    entry = {"ts": "2026-12-27T14:05:00+00:00", "text": "Same."}
    titles = [t for t, _ in recent_rows([entry, entry, entry], NOW)]
    assert titles == [
        "27 Dec 14:05  Same.",
        "27 Dec 14:05  Same. (2)",
        "27 Dec 14:05  Same. (3)",
    ]
