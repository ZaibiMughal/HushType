"""Small picker shown when a "paste saved" search has no clear winner, so the
wrong recording is never pasted silently."""

from AppKit import (
    NSAlert,
    NSAlertFirstButtonReturn,
    NSApplication,
    NSFloatingWindowLevel,
    NSRunningApplication,
)


def ask(question: str, options: list[str]) -> int | None:
    """Main thread only. Returns the chosen index, or None if cancelled.
    Keys 1, 2, 3 pick an option and Esc cancels."""
    alert = NSAlert.alloc().init()
    alert.setMessageText_(question)
    alert.setInformativeText_(
        "\n\n".join(f"{i}.  {text}" for i, text in enumerate(options, 1))
    )
    # NSAlert lays buttons out right to left, so add them backwards to read
    # "1 2 3 Cancel" from the left
    alert.addButtonWithTitle_("Cancel").setKeyEquivalent_("\x1b")
    for i in reversed(range(len(options))):
        alert.addButtonWithTitle_(str(i + 1)).setKeyEquivalent_(str(i + 1))
    # a menu bar app must come forward, or the popup opens behind other windows
    app = NSApplication.sharedApplication()
    if hasattr(app, "activate"):
        app.activate()  # macOS 14 and later
    else:
        app.activateIgnoringOtherApps_(True)
    alert.window().setLevel_(NSFloatingWindowLevel)
    button = alert.runModal() - NSAlertFirstButtonReturn  # 0 is Cancel
    return len(options) - button if 1 <= button <= len(options) else None


def reactivate(pid: int) -> None:
    """Give focus back to the app the user was typing in."""
    app = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
    if app is not None:
        app.activateWithOptions_(0)
