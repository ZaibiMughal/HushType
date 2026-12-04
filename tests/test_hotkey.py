from flowlocal.hotkey import HotkeyListener


def _held_listener(monkeypatch, physically_down: bool):
    actions = []
    hk = HotkeyListener("alt_r", actions.append)
    monkeypatch.setattr(hk, "_modifier_down", lambda: physically_down)
    hk._down = True
    hk._state.press(0.0)  # holding since long ago
    return hk, actions


def test_resync_fires_release_missed_while_tap_was_disabled(monkeypatch):
    hk, actions = _held_listener(monkeypatch, physically_down=False)
    hk.resync()
    assert actions == ["stop_process"]
    assert hk._down is False


def test_resync_does_nothing_while_key_still_held(monkeypatch):
    hk, actions = _held_listener(monkeypatch, physically_down=True)
    hk.resync()
    assert actions == [] and hk._down is True


def test_resync_is_idempotent(monkeypatch):
    hk, actions = _held_listener(monkeypatch, physically_down=False)
    hk.resync()
    hk.resync()
    assert actions == ["stop_process"]
