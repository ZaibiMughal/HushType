"""Pasting at the cursor: put the text on the clipboard, press Cmd+V, then
put back what was on the clipboard before.

Everything that was copied is put back, not only text, so an image or a file
copied before a dictation survives it. The old clipboard is only restored if
nothing new was copied in the meantime. Pasted dictations are marked as
transient, so clipboard history apps do not keep them.
"""

import threading

import Quartz
from AppKit import (
    NSData,
    NSPasteboard,
    NSPasteboardItem,
    NSPasteboardTypeString,
)

_KEY_V = 9
_KEY_RETURN = 36
# The nspasteboard.org convention clipboard managers follow: do not record.
TRANSIENT_TYPE = "org.nspasteboard.TransientType"


def _general():
    return NSPasteboard.generalPasteboard()


def get_clipboard(pb=None) -> str | None:
    return (pb or _general()).stringForType_(NSPasteboardTypeString)


def set_clipboard(text: str, pb=None, transient: bool = False) -> int:
    """Replace the clipboard with text. Returns the clipboard's change count
    after the write, which identifies this content."""
    pb = pb or _general()
    pb.clearContents()
    pb.setString_forType_(text, NSPasteboardTypeString)
    if transient:
        pb.setData_forType_(NSData.data(), TRANSIENT_TYPE)
    return pb.changeCount()


def snapshot(pb=None) -> list[dict]:
    """Every item on the clipboard, with the data of every type it offers."""
    items = []
    for item in (pb or _general()).pasteboardItems() or []:
        data = {}
        for kind in item.types() or []:
            value = item.dataForType_(kind)
            if value is not None:
                data[kind] = value
        if data:
            items.append(data)
    return items


def restore(items: list[dict], expected_change: int, pb=None) -> bool:
    """Put a snapshot back, unless the clipboard changed since our write
    (expected_change): then something new was copied and it is kept."""
    pb = pb or _general()
    if pb.changeCount() != expected_change:
        return False
    pb.clearContents()
    new = []
    for data in items:
        item = NSPasteboardItem.alloc().init()
        for kind, value in data.items():
            item.setData_forType_(value, kind)
        new.append(item)
    if new:
        pb.writeObjects_(new)
    return True


def _press_cmd_v() -> None:
    src = Quartz.CGEventSourceCreate(Quartz.kCGEventSourceStateHIDSystemState)
    for down in (True, False):
        ev = Quartz.CGEventCreateKeyboardEvent(src, _KEY_V, down)
        Quartz.CGEventSetFlags(ev, Quartz.kCGEventFlagMaskCommand)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)


def press_enter() -> None:
    src = Quartz.CGEventSourceCreate(Quartz.kCGEventSourceStateHIDSystemState)
    for down in (True, False):
        ev = Quartz.CGEventCreateKeyboardEvent(src, _KEY_RETURN, down)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)


def paste_text(text: str, restore_delay_sec: float) -> None:
    old = snapshot()
    ours = set_clipboard(text, transient=True)
    _press_cmd_v()
    if old:
        timer = threading.Timer(restore_delay_sec, restore, args=(old, ours))
        timer.daemon = True
        timer.start()
