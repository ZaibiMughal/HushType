from flowlocal.focus import Focus, changed


def test_same_app_same_element_is_unchanged():
    a = Focus(pid=10, window="Inbox", element="field-1")
    assert not changed(a, Focus(pid=10, window="Inbox", element="field-1"))


def test_different_app_is_changed():
    a = Focus(pid=10, window="Inbox", element="field-1")
    assert changed(a, Focus(pid=11, window="Inbox", element="field-1"))


def test_different_element_in_same_app_is_changed():
    a = Focus(pid=10, window="Doc", element="field-1")
    assert changed(a, Focus(pid=10, window="Doc", element="field-2"))


def test_browser_tab_switch_changes_window_title():
    # tab switches stay in the same app; the window title carries the tab
    a = Focus(pid=10, window="Linear - Issue", element=None)
    assert changed(a, Focus(pid=10, window="YouTube", element=None))


def test_title_change_counts_even_when_element_matches():
    a = Focus(pid=10, window="Tab A", element="web-area")
    assert changed(a, Focus(pid=10, window="Tab B", element="web-area"))


def test_unknown_parts_are_ignored():
    a = Focus(pid=10, window=None, element="field-1")
    assert not changed(a, Focus(pid=10, window="Doc", element=None))


def test_missing_snapshot_keeps_old_paste_behavior():
    a = Focus(pid=10, window="Doc", element="field-1")
    assert not changed(None, a)
    assert not changed(a, None)
