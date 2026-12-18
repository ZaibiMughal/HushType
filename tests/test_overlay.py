"""The status bubble: what it draws is decided by small pure functions, so
those are tested directly; the panel itself gets a smoke test."""

from hushtype.overlay import BARS, Overlay, bar_heights


def test_bar_heights_follow_the_recent_levels():
    heights = bar_heights([0.0] * BARS)
    assert len(heights) == BARS
    quiet = max(heights)
    loud = max(bar_heights([1.0] * BARS))
    assert quiet < loud  # silence is low, speech is tall
    assert min(heights) > 0  # a bar never disappears


def test_bar_heights_newest_level_is_on_the_left():
    heights = bar_heights([1.0] + [0.0] * (BARS - 1))
    assert heights[0] == max(heights)


def test_bar_heights_pad_a_short_history():
    assert len(bar_heights([0.5])) == BARS


def test_overlay_modes_do_not_raise():
    from AppKit import NSApplication

    NSApplication.sharedApplication()
    o = Overlay()
    o.show_recording()
    for v in (0.0, 0.4, 1.0):
        o.set_level(v)
    o.show("Transcribing…", busy=True)
    o.show("Copied")
    o.hide()
