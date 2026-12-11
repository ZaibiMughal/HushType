"""Global hotkey via a Quartz event tap on the main run loop.

Why not pynput: its listener thread calls TIS/TSM input-source APIs, which
macOS asserts must run on the main dispatch queue -> SIGTRAP crash when run
as an app bundle. A listen-only CGEventTap reads raw keycodes, never touches
those APIs, and delivers events on the main run loop.
"""

import time
from collections.abc import Callable

import Quartz

from hushtype.tapstate import TapState

_ESC = 53

# keycode + the modifier-flag bit that reports its pressed state
_MODIFIERS = {
    "alt_r": (61, Quartz.kCGEventFlagMaskAlternate),
    "alt_l": (58, Quartz.kCGEventFlagMaskAlternate),
    "cmd_r": (54, Quartz.kCGEventFlagMaskCommand),
    "ctrl_r": (62, Quartz.kCGEventFlagMaskControl),
    "fn": (63, Quartz.kCGEventFlagMaskSecondaryFn),
}

LABELS = {
    "alt_r": "Right Option",
    "alt_l": "Left Option",
    "cmd_r": "Right Command",
    "ctrl_r": "Right Control",
    "fn": "Fn (Globe)",
}


_KEYSTROKES = [0]


def keystroke_count() -> int:
    """How many keys have been pressed since launch. Lets "learn from my
    edits" tell your typing apart from changes made by someone else."""
    return _KEYSTROKES[0]


class HotkeyListener:
    """Emits "start" / "stop_process" / "stop_discard" via on_action."""

    def __init__(self, hotkey_name: str, on_action: Callable[[str], None]):
        if hotkey_name not in _MODIFIERS:
            raise ValueError(
                f"unsupported hotkey {hotkey_name!r}; "
                f"choose one of {sorted(_MODIFIERS)}"
            )
        self._keycode, self._flagmask = _MODIFIERS[hotkey_name]
        self._on_action = on_action
        self._state = TapState()
        self._down = False
        self._tap = None
        self._source = None

    @property
    def hands_free(self) -> bool:
        return self._state.state == "latched"

    def _emit(self, action):
        if action:
            self._on_action(action)

    def _callback(self, proxy, type_, event, refcon):
        if type_ == Quartz.kCGEventFlagsChanged:
            keycode = Quartz.CGEventGetIntegerValueField(
                event, Quartz.kCGKeyboardEventKeycode
            )
            if keycode == self._keycode:
                pressed = bool(Quartz.CGEventGetFlags(event) & self._flagmask)
                if pressed and not self._down:
                    self._down = True
                    self._emit(self._state.press(time.monotonic()))
                elif not pressed and self._down:
                    self._down = False
                    self._emit(self._state.release(time.monotonic()))
        elif type_ == Quartz.kCGEventKeyDown:
            _KEYSTROKES[0] += 1  # a count only; which keys is never kept
            keycode = Quartz.CGEventGetIntegerValueField(
                event, Quartz.kCGKeyboardEventKeycode
            )
            if keycode == _ESC:
                self._emit(self._state.cancel())
        elif type_ in (
            Quartz.kCGEventTapDisabledByTimeout,
            Quartz.kCGEventTapDisabledByUserInput,
        ):
            Quartz.CGEventTapEnable(self._tap, True)  # re-arm
            self.resync()  # the release may have happened while disabled
        return event

    def _modifier_down(self) -> bool:
        """Physical key state, read from the HID system. Works even when the
        tap misses events (tap disabled, or Secure Input in a password field)."""
        flags = Quartz.CGEventSourceFlagsState(Quartz.kCGEventSourceStateHIDSystemState)
        return bool(flags & self._flagmask)

    def resync(self) -> None:
        """Deliver a hotkey release the tap never saw, so recording cannot
        get stuck on. Safe to call any time."""
        if self._down and not self._modifier_down():
            self._down = False
            self._emit(self._state.release(time.monotonic()))

    def start(self) -> None:
        import sys

        full = Quartz.CGEventMaskBit(
            Quartz.kCGEventFlagsChanged
        ) | Quartz.CGEventMaskBit(Quartz.kCGEventKeyDown)
        flags_only = Quartz.CGEventMaskBit(Quartz.kCGEventFlagsChanged)
        attempts = [
            ("session/flags+keydown", Quartz.kCGSessionEventTap, full),
            ("session/flags-only", Quartz.kCGSessionEventTap, flags_only),
            ("hid/flags-only", Quartz.kCGHIDEventTap, flags_only),
        ]
        for desc, location, mask in attempts:
            tap = Quartz.CGEventTapCreate(
                location,
                Quartz.kCGHeadInsertEventTap,
                Quartz.kCGEventTapOptionListenOnly,
                mask,
                self._callback,
                None,
            )
            if tap is None:
                print(f"[hotkey] {desc}: create FAILED", file=sys.stderr, flush=True)
                continue
            source = Quartz.CFMachPortCreateRunLoopSource(None, tap, 0)
            Quartz.CFRunLoopAddSource(
                Quartz.CFRunLoopGetMain(), source, Quartz.kCFRunLoopCommonModes
            )
            Quartz.CGEventTapEnable(tap, True)
            enabled = bool(Quartz.CGEventTapIsEnabled(tap))
            print(
                f"[hotkey] {desc}: created, enabled={enabled}",
                file=sys.stderr,
                flush=True,
            )
            if enabled:
                self._tap, self._source = tap, source
                self._esc_supported = mask == full
                return
            Quartz.CFRunLoopRemoveSource(
                Quartz.CFRunLoopGetMain(), source, Quartz.kCFRunLoopCommonModes
            )
        raise RuntimeError(
            "Could not enable any event tap - check Input Monitoring / "
            "Accessibility permission for HushType and relaunch."
        )

    def is_healthy(self) -> bool:
        return self._tap is not None and bool(Quartz.CGEventTapIsEnabled(self._tap))

    def restart(self) -> None:
        """Recreate the tap - macOS invalidates taps when permissions change."""
        self.stop()
        self.start()
        self.resync()

    def stop(self) -> None:
        if self._tap is not None:
            Quartz.CGEventTapEnable(self._tap, False)
            Quartz.CFRunLoopRemoveSource(
                Quartz.CFRunLoopGetMain(), self._source, Quartz.kCFRunLoopCommonModes
            )
            Quartz.CFMachPortInvalidate(self._tap)
            self._tap = self._source = None
