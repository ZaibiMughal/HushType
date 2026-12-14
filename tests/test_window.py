import copy
import json

from hushtype import config, stats, window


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
                    "ts": f"2026-12-07T10:0{i}:00+00:00",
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
