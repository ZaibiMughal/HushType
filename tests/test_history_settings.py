"""Shortening the span and clearing history, as the Settings window does."""

import copy
import json
import threading
from datetime import UTC, datetime, timedelta

import pytest

from hushtype import config, history, menu, window

NOW = datetime.now(UTC)


def _write(path, ages_in_days):
    path.write_text(
        "".join(
            json.dumps({"ts": (NOW - timedelta(days=a)).isoformat(), "text": f"{a}d"})
            + "\n"
            for a in sorted(ages_in_days, reverse=True)
        )
    )


def _texts(path):
    return [json.loads(x)["text"] for x in path.read_text().splitlines()]


class App(menu.MenuMixin):
    def __init__(self):
        self.cfg = copy.deepcopy(config.DEFAULTS)
        self.cfg["recent_days"] = 30


@pytest.fixture
def app(tmp_path, monkeypatch):
    h = tmp_path / "history.jsonl"
    _write(h, [25, 10, 3, 0.5])
    monkeypatch.setattr(menu, "HISTORY_PATH", h)
    monkeypatch.setattr(menu, "save_config", lambda cfg: None)
    a = App()
    a.history, a.asked = h, []
    return a


def _answer(monkeypatch, app, yes):
    def confirm(question, detail, action):
        app.asked.append(question)
        return yes

    monkeypatch.setattr(menu.chooser, "confirm", confirm)


def test_shorter_span_asks_then_deletes_older_dictations(app, monkeypatch):
    _answer(monkeypatch, app, True)
    app.set_option("recent_days", 7)
    assert app.asked == ["Delete 2 older dictations?"]
    assert app.cfg["recent_days"] == 7
    assert _texts(app.history) == ["3d", "0.5d"]


def test_cancel_keeps_the_span_and_every_dictation(app, monkeypatch):
    _answer(monkeypatch, app, False)
    app.set_option("recent_days", 1)
    assert app.cfg["recent_days"] == 30
    assert _texts(app.history) == ["25d", "10d", "3d", "0.5d"]


def test_longer_span_or_nothing_to_delete_does_not_ask(app, monkeypatch):
    _answer(monkeypatch, app, False)
    app.set_option("recent_days", 30)
    app.cfg["recent_days"] = 14
    app.set_option("recent_days", 30)
    assert app.asked == []
    assert app.cfg["recent_days"] == 30


def test_clear_empties_history_and_the_home_page_state(app, monkeypatch, tmp_path):
    dictionary = tmp_path / "dictionary.txt"
    dictionary.write_text("Vercel\n")
    _answer(monkeypatch, app, True)
    app.clear_history()
    assert app.history.read_text() == ""
    state = window.build_state(app.cfg, app.history, tmp_path / "stats.json")
    assert state["recent"] == []
    assert history.last_text(app.history) is None  # Fix a word has nothing left either
    assert dictionary.read_text() == "Vercel\n"


def test_clear_cancelled_keeps_history(app, monkeypatch):
    _answer(monkeypatch, app, False)
    app.clear_history()
    assert len(_texts(app.history)) == 4


def test_prune_never_loses_a_dictation_saved_at_the_same_time(tmp_path, monkeypatch):
    # every other dictation counts as old for the pruning thread only, so
    # prune keeps rewriting the file while dictations are being saved
    h = tmp_path / "history.jsonl"
    stop = threading.Event()
    real = history._newer_than

    def newer_than(line, cutoff):
        if threading.current_thread().name == "settings" and '"old' in line:
            return False
        return real(line, cutoff)

    monkeypatch.setattr(history, "_newer_than", newer_than)

    def settings_window():
        while not stop.is_set():
            history.prune(h, 1)

    t = threading.Thread(target=settings_window, name="settings")
    t.start()
    try:
        for i in range(300):
            history.append(f"keep{i}", 1.0, h, days=30)
            history.append(f"old{i}", 1.0, h, days=30)
    finally:
        stop.set()
        t.join()
    kept = [x for x in _texts(h) if x.startswith("keep")]
    assert kept == [f"keep{i}" for i in range(300)]
    assert not list(tmp_path.glob(".history.*"))  # no temp files left behind


def test_writes_replace_the_file_in_one_step(tmp_path, monkeypatch):
    h = tmp_path / "history.jsonl"
    history.append("kept", 1.0, h)

    def broken_replace(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr(history.os, "replace", broken_replace)
    with pytest.raises(OSError):
        history.clear(h)
    assert _texts(h) == ["kept"]  # the old file is untouched
    assert not list(tmp_path.glob(".history.*"))


@pytest.fixture
def upgraded(tmp_path, monkeypatch):
    """Settings saved before the span setting, with a 60 day old dictation."""
    h = tmp_path / "history.jsonl"
    _write(h, [60, 10, 0.5])
    monkeypatch.setattr(menu, "HISTORY_PATH", h)
    monkeypatch.setattr(menu, "save_config", lambda cfg: None)
    a = App()
    a.cfg["recent_days"] = None  # what load_config gives an upgraded file
    a.history, a.asked = h, []
    return a


def test_upgrade_keeps_old_dictations_until_a_span_is_confirmed(
    upgraded, monkeypatch, tmp_path
):
    history.append("new", 1.0, upgraded.history, history.keep_days(upgraded.cfg))
    assert _texts(upgraded.history) == ["60d", "10d", "0.5d", "new"]
    state = window.build_state(upgraded.cfg, upgraded.history, tmp_path / "s.json")
    assert state["recent_days"] == 30  # Home lists 30 days meanwhile
    assert [r["text"] for r in state["recent"]] == ["new", "0.5d", "10d"]

    _answer(monkeypatch, upgraded, False)
    upgraded.set_option("recent_days", 7)
    assert upgraded.cfg["recent_days"] is None  # cancelled: still the old rule
    assert "60d" in _texts(upgraded.history)

    upgraded.asked.clear()
    _answer(monkeypatch, upgraded, True)
    upgraded.set_option("recent_days", 30)
    assert upgraded.asked == ["Delete 1 older dictation?"]
    assert _texts(upgraded.history) == ["10d", "0.5d", "new"]
    history.append("next", 1.0, upgraded.history, history.keep_days(upgraded.cfg))
    assert upgraded.cfg["recent_days"] == 30  # from now on the age rule applies


def test_deletes_exactly_the_dictations_it_asked_about(app, monkeypatch):
    # the dialog can stay open a while: any clock read after the count is
    # 5 days later, so only a cutoff fixed at the count keeps "3d"
    calls = []

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            calls.append(1)
            return NOW + (timedelta(days=5) if len(calls) > 1 else timedelta())

    monkeypatch.setattr(menu, "datetime", Clock)
    monkeypatch.setattr(history, "datetime", Clock)
    _answer(monkeypatch, app, True)
    app.set_option("recent_days", 7)
    assert app.asked == ["Delete 2 older dictations?"]
    assert _texts(app.history) == ["3d", "0.5d"]
