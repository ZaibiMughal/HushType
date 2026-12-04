from flowlocal import paster


def test_clipboard_set_and_get_roundtrip():
    old = paster.get_clipboard()
    try:
        paster.set_clipboard("flowlocal-test-123")
        assert paster.get_clipboard() == "flowlocal-test-123"
    finally:
        if old is not None:
            paster.set_clipboard(old)
