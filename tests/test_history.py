import json

from hushtype import history


def test_append_creates_file_and_entry(tmp_path):
    p = tmp_path / "history.jsonl"
    history.append("hello world", 1.2, p)
    lines = p.read_text().strip().splitlines()
    assert len(lines) == 1
    entry = json.loads(lines[0])
    assert entry["text"] == "hello world"
    assert entry["duration_sec"] == 1.2
    assert "ts" in entry


def test_caps_at_max_entries(tmp_path):
    p = tmp_path / "history.jsonl"
    n = history.MAX_ENTRIES + 5
    for i in range(n):
        history.append(f"entry {i}", 0.5, p)
    lines = p.read_text().strip().splitlines()
    assert len(lines) == history.MAX_ENTRIES
    assert json.loads(lines[-1])["text"] == f"entry {n - 1}"
    assert json.loads(lines[0])["text"] == "entry 5"


def test_keeps_far_more_than_twenty_entries():
    assert history.MAX_ENTRIES >= 500


def test_last_text_returns_newest_entry(tmp_path):
    p = tmp_path / "history.jsonl"
    history.append("first", 1, p)
    history.append("second", 1, p)
    assert history.last_text(p) == "second"


def test_last_text_strips_note_and_format_tags(tmp_path):
    p = tmp_path / "history.jsonl"
    history.append("[NOTE] buy milk", 1, p)
    assert history.last_text(p) == "buy milk"
    history.append("[gmail] Subject: Hi", 1, p)
    assert history.last_text(p) == "Subject: Hi"


def test_last_text_none_when_no_history(tmp_path):
    assert history.last_text(tmp_path / "missing.jsonl") is None


def test_recent_is_newest_first_tag_stripped_and_skips_broken_lines(tmp_path):
    p = tmp_path / "history.jsonl"
    p.write_text(
        '{"ts": "t1", "text": "one"}\n'
        "{broken\n"
        '["a", "list"]\n'
        '{"ts": "t2", "text": "[gmail] two"}\n'
        '{"ts": "t3", "text": ""}\n'
        '{"ts": "t4", "text": "three"}\n'
    )
    assert history.recent(p, 2) == [
        {"ts": "t4", "text": "three"},
        {"ts": "t2", "text": "two"},
    ]
    assert [e["text"] for e in history.recent(p, 10)] == ["three", "two", "one"]


def test_recent_without_history_is_empty(tmp_path):
    assert history.recent(tmp_path / "none.jsonl", 5) == []
