"""Clipboard helpers, on a private pasteboard: the real clipboard is never
touched."""

import pytest
from AppKit import NSData, NSPasteboard

from hushtype import paster

PNG = "public.png"


@pytest.fixture
def pb():
    board = NSPasteboard.pasteboardWithUniqueName()
    yield board
    board.releaseGlobally()


def test_set_and_get_roundtrip(pb):
    paster.set_clipboard("hushtype-test-123", pb)
    assert paster.get_clipboard(pb) == "hushtype-test-123"


def test_transient_marker_only_when_asked(pb):
    paster.set_clipboard("pasted", pb, transient=True)
    assert paster.TRANSIENT_TYPE in pb.types()
    paster.set_clipboard("copied for you", pb)
    assert paster.TRANSIENT_TYPE not in pb.types()


def test_restore_brings_back_non_text_content(pb):
    image = NSData.dataWithBytes_length_(b"\x89PNG fake", 9)
    pb.clearContents()
    pb.setData_forType_(image, PNG)
    saved = paster.snapshot(pb)
    ours = paster.set_clipboard("dictated", pb, transient=True)
    assert paster.restore(saved, ours, pb)
    assert bytes(pb.dataForType_(PNG)) == b"\x89PNG fake"
    assert paster.get_clipboard(pb) is None


def test_restore_keeps_something_copied_meanwhile(pb):
    paster.set_clipboard("before", pb)
    saved = paster.snapshot(pb)
    ours = paster.set_clipboard("dictated", pb, transient=True)
    paster.set_clipboard("copied during the paste", pb)
    assert not paster.restore(saved, ours, pb)
    assert paster.get_clipboard(pb) == "copied during the paste"


def test_restore_text(pb):
    paster.set_clipboard("before", pb)
    saved = paster.snapshot(pb)
    ours = paster.set_clipboard("dictated", pb, transient=True)
    assert paster.restore(saved, ours, pb)
    assert paster.get_clipboard(pb) == "before"
