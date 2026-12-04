import threading

import Quartz
from AppKit import NSPasteboard, NSPasteboardTypeString

_KEY_V = 9
_KEY_RETURN = 36


def get_clipboard() -> str | None:
    pb = NSPasteboard.generalPasteboard()
    return pb.stringForType_(NSPasteboardTypeString)


def set_clipboard(text: str) -> None:
    pb = NSPasteboard.generalPasteboard()
    pb.clearContents()
    pb.setString_forType_(text, NSPasteboardTypeString)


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
    old = get_clipboard()
    set_clipboard(text)
    _press_cmd_v()
    if old is not None:
        threading.Timer(restore_delay_sec, set_clipboard, args=(old,)).start()
