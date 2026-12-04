from flowlocal.tapstate import TapState


def test_normal_hold_and_release_processes():
    s = TapState()
    assert s.press(0.0) == "start"
    assert s.release(1.5) == "stop_process"
    assert s.state == "idle"


def test_single_quick_tap_discards():
    s = TapState()
    assert s.press(0.0) == "start"
    assert s.release(0.1) == "stop_discard"
    assert s.state == "idle"


def test_double_tap_latches_hands_free():
    s = TapState()
    s.press(0.0)
    assert s.release(0.1) == "stop_discard"
    assert s.press(0.3) == "start"
    assert s.release(0.4) is None  # latched: recording continues
    assert s.state == "latched"


def test_latched_stops_on_next_press_release():
    s = TapState()
    s.press(0.0); s.release(0.1); s.press(0.3); s.release(0.4)  # latch
    assert s.press(5.0) is None
    assert s.release(5.1) == "stop_process"
    assert s.state == "idle"


def test_slow_second_tap_does_not_latch():
    s = TapState()
    s.press(0.0); s.release(0.1)
    s.press(2.0)
    assert s.release(2.1) == "stop_discard"  # too late for double-tap
    assert s.state == "idle"


def test_cancel_while_holding_discards():
    s = TapState()
    s.press(0.0)
    assert s.cancel() == "stop_discard"
    assert s.state == "idle"


def test_cancel_while_latched_discards():
    s = TapState()
    s.press(0.0); s.release(0.1); s.press(0.3); s.release(0.4)  # latch
    assert s.cancel() == "stop_discard"
    assert s.state == "idle"


def test_hold_after_tap_still_processes():
    s = TapState()
    s.press(0.0); s.release(0.1)         # tap, discarded
    s.press(0.3)                          # second press...
    assert s.release(1.0) == "stop_process"  # ...but held long: normal PTT
