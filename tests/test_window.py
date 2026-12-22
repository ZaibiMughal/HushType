import copy
import json
from datetime import UTC, datetime, timedelta

from hushtype import config, history, stats, window

NOW = datetime.now(UTC)


def test_state_has_everything_the_page_shows(tmp_path):
    cfg = copy.deepcopy(config.DEFAULTS)
    d = tmp_path / "dictionary.txt"
    d.write_text("Vercel\nHushType\n")
    cfg["dictionary_path"] = str(d)
    cfg["corrections"] = {"versal": "Vercel"}
    h = tmp_path / "history.jsonl"
    h.write_text(
        "\n".join(
            json.dumps(
                {
                    "ts": (NOW - timedelta(minutes=10 - i)).isoformat(),
                    "text": f"line {i}",
                    "duration_sec": 1,
                }
            )
            for i in range(3)
        )
        + "\n"
    )
    s = tmp_path / "stats.json"
    stats.record(s, "hello there", 1.0)
    state = window.build_state(cfg, h, s)
    assert state["dictionary"] == ["Vercel", "HushType"]
    assert state["corrections"] == {"versal": "Vercel"}
    assert [r["text"] for r in state["recent"]] == ["line 2", "line 1", "line 0"]
    assert state["stats"]["total_words"] == 2
    assert state["hotkey_label"] == "Right Option"
    assert {"context_awareness", "learn_from_edits", "polish"} <= set(state["settings"])
    json.dumps(state)  # must be plain JSON for the page


def test_custom_language_is_listed(tmp_path):
    cfg = copy.deepcopy(config.DEFAULTS)
    cfg["language"] = "ko"
    cfg["dictionary_path"] = str(tmp_path / "none.txt")
    state = window.build_state(cfg, tmp_path / "h.jsonl", tmp_path / "s.json")
    assert state["languages"][-1] == {"code": "ko", "name": "Korean"}


def test_page_never_loads_anything_from_the_network():
    html = window.UI.read_text()
    assert "default-src 'none'" in html
    assert "http://" not in html.replace("http-equiv", "")
    assert "innerHTML" not in html  # data is always set as text


class FakeApp:
    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        return lambda *a: self.calls.append((name, *a))


def bridge():
    w = window.MainWindow.__new__(window.MainWindow)
    w.app, w.pushed = FakeApp(), 0
    w.push_state = lambda: setattr(w, "pushed", w.pushed + 1)
    w._send = lambda payload: None
    return w


def test_page_messages_apply_settings_and_refresh():
    w = bridge()
    w.handle({"action": "set", "key": "polish", "value": True})
    w.handle({"action": "style", "styles": {"personal": "very_casual"}})
    w.handle({"action": "dictionary", "words": ["Vercel"]})
    w.handle({"action": "corrections", "corrections": {"Versal": "Vercel"}})
    assert w.app.calls == [
        ("set_option", "polish", True),
        ("set_option", "styles", {"personal": "very_casual"}),
        ("save_dictionary", ["Vercel"]),
        ("set_option", "corrections", {"versal": "Vercel"}),
    ]
    assert w.pushed == 4


def test_page_cannot_set_unknown_options_or_open_any_link():
    w = bridge()
    w.handle({"action": "set", "key": "dashboard_url", "value": "https://x.example"})
    w.handle({"action": "open_url", "url": "https://evil.example"})
    w.handle({"action": "open_url", "url": "https://ollama.com.evil.example/x"})
    w.handle({"action": "open_url", "url": "file:///etc/passwd"})
    w.handle({"action": "permission", "key": "camera"})
    w.handle({"action": "nonsense"})
    assert w.app.calls == [] and w.pushed == 0
    w.handle({"action": "open_url", "url": "https://ollama.com"})
    assert w.app.calls == [("open_url", "https://ollama.com")]


def test_page_settings_must_be_values_the_app_understands():
    w = bridge()
    w.handle({"action": "set", "key": "hotkey", "value": "caps_lock"})
    w.handle({"action": "set", "key": "hotkey", "value": ["alt_r"]})
    w.handle({"action": "set", "key": "language", "value": "klingon"})
    w.handle({"action": "set", "key": "polish", "value": "yes"})
    w.handle({"action": "set", "key": "autostart", "value": 1})
    assert w.app.calls == [] and w.pushed == 0
    w.handle({"action": "set", "key": "hotkey", "value": "cmd_r"})
    w.handle({"action": "set", "key": "language", "value": "ur"})
    w.handle({"action": "set", "key": "autostart", "value": False})
    assert w.app.calls == [
        ("set_option", "hotkey", "cmd_r"),
        ("set_option", "language", "ur"),
        ("set_option", "autostart", False),
    ]


def _history(path, ages_in_days):
    path.write_text(
        "".join(
            json.dumps(
                {
                    "ts": (NOW - timedelta(days=age)).isoformat(),
                    "text": f"{age} days ago",
                    "duration_sec": 1,
                }
            )
            + "\n"
            for age in sorted(ages_in_days, reverse=True)  # oldest first
        )
    )


def test_home_lists_the_chosen_number_of_days(tmp_path):
    h = tmp_path / "history.jsonl"
    _history(h, [0, 0.5, 3, 10, 20, 29])
    texts = lambda days: [r["text"] for r in window._recent(h, days, NOW)]  # noqa: E731
    assert texts(1) == ["0 days ago", "0.5 days ago"]
    assert texts(7) == ["0 days ago", "0.5 days ago", "3 days ago"]
    assert len(texts(30)) == 6


def test_recent_days_setting_is_checked(tmp_path):
    assert window._valid_setting("recent_days", 30)
    assert window._valid_setting("recent_days", 1)
    for bad in (0, 31, 365, "30", True, 7.0, None):
        assert not window._valid_setting("recent_days", bad)
    cfg = copy.deepcopy(config.DEFAULTS)
    assert history.keep_days(cfg) == 7
    cfg["recent_days"] = 999  # a hand edited settings file
    assert history.keep_days(cfg) == 7


def test_history_keeps_30_days(tmp_path):
    h = tmp_path / "history.jsonl"
    _history(h, [45, 31, 29, 2])
    h.write_text(h.read_text() + "not json\n")
    history.append("new", 1.0, h, days=30)
    lines = h.read_text().splitlines()
    texts = [json.loads(x)["text"] for x in lines if x.startswith("{")]
    assert texts == ["29 days ago", "2 days ago", "new"]
    assert "not json" in lines  # unreadable lines are kept, never lost


def test_thirty_days_of_heavy_use_are_all_listed(tmp_path):
    # 80 dictations a day for 30 days: more than the old 2000 cap
    path = tmp_path / "history.jsonl"
    lines = [
        json.dumps(
            {"ts": (NOW - timedelta(minutes=18 * i)).isoformat(), "text": f"d{i}"}
        )
        for i in range(2400, 0, -1)
    ]
    path.write_text("\n".join(lines) + "\n")
    shown = window._recent(path, 30, now=NOW)
    assert len(shown) == 2400
    assert shown[-1]["text"] == "d2400"


def test_history_keeps_only_the_chosen_span(tmp_path):
    h = tmp_path / "history.jsonl"
    _history(h, [20, 10, 6, 0.5])
    history.append("new", 1.0, h)  # the default span is 7 days
    texts = [json.loads(x)["text"] for x in h.read_text().splitlines()]
    assert texts == ["6 days ago", "0.5 days ago", "new"]


def test_page_can_ask_to_clear_history():
    w = bridge()
    w.handle({"action": "clear_history"})
    assert w.app.calls == [("clear_history",)]
    assert w.pushed == 1  # the page gets fresh state at once
