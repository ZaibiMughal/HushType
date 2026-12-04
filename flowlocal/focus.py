"""Where the user was typing when recording started.

A snapshot is taken at record start and again before pasting. If focus moved
(another app, another window or browser tab, another field), the app copies
the text instead of pasting it into the wrong place. Must not run on the main
thread: Accessibility calls wait on the target app.
"""
from dataclasses import dataclass

_AX_TIMEOUT_SEC = 0.5  # a hung target app must not stall the pipeline
_AX_SUCCESS = 0


@dataclass(frozen=True)
class Focus:
    pid: int | None
    window: str | None = None   # focused window title; carries the browser tab
    element: object | None = None  # focused AXUIElement, when the app exposes it


def _same(a, b) -> bool:
    from CoreFoundation import CFEqual  # AXUIElementRefs compare via CFEqual
    return bool(CFEqual(a, b))


def changed(before: Focus | None, after: Focus | None) -> bool:
    """True only on positive evidence that focus moved. Unknown parts are
    ignored, so a failed snapshot keeps the old always-paste behavior."""
    if before is None or after is None:
        return False
    if before.pid is not None and after.pid is not None and before.pid != after.pid:
        return True
    if before.window is not None and after.window is not None \
            and before.window != after.window:
        return True
    if before.element is not None and after.element is not None \
            and not _same(before.element, after.element):
        return True
    return False


def _attr(element, name: str):
    import ApplicationServices as AX
    err, value = AX.AXUIElementCopyAttributeValue(element, name, None)
    return value if err == _AX_SUCCESS else None


def snapshot() -> Focus | None:
    """Current focus, or None if it cannot be read."""
    try:
        import ApplicationServices as AX
        from AppKit import NSWorkspace
        app = NSWorkspace.sharedWorkspace().frontmostApplication()
        if app is None:
            return None
        pid = app.processIdentifier()
        ax_app = AX.AXUIElementCreateApplication(pid)
        AX.AXUIElementSetMessagingTimeout(ax_app, _AX_TIMEOUT_SEC)
        window = _attr(ax_app, "AXFocusedWindow")
        title = None
        if window is not None:
            AX.AXUIElementSetMessagingTimeout(window, _AX_TIMEOUT_SEC)
            title = _attr(window, "AXTitle")
        element = _attr(ax_app, "AXFocusedUIElement")
        return Focus(pid=pid,
                     window=str(title) if title is not None else None,
                     element=element)
    except Exception:
        return None
