"""Permissions board: a small window listing each permission with live status
and an Open Settings button. Main-thread only (use AppHelper.callAfter)."""

import objc
from AppKit import (
    NSBackingStoreBuffered,
    NSBezelStyleRounded,
    NSButton,
    NSColor,
    NSFloatingWindowLevel,
    NSFont,
    NSMakeRect,
    NSObject,
    NSPanel,
    NSTextField,
    NSWindowStyleMaskClosable,
    NSWindowStyleMaskTitled,
)

from hushtype import permissions

_ROWS = [
    ("microphone", "Microphone", "Hear your voice while you hold the hotkey"),
    ("input_monitoring", "Input Monitoring", "Detect the Right-Option hotkey anywhere"),
    ("accessibility", "Accessibility", "Paste the text into the app you're using"),
]
_W, _ROW_H, _PAD = 470, 64, 16


class _Actions(NSObject):
    def initWithBoard_(self, board):
        self = objc.super(_Actions, self).init()
        self.board = board
        return self

    def openSettings_(self, sender):
        key = _ROWS[sender.tag()][0]
        permissions.open_settings(key)
        if key == "microphone":
            permissions.request_microphone()
        elif key == "input_monitoring":
            permissions.request_input_monitoring()

    def refresh_(self, sender):
        self.board.refresh()


class PermissionBoard:
    def __init__(self):
        h = _PAD * 3 + _ROW_H * len(_ROWS) + 40
        self._panel = NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, _W, h),
            NSWindowStyleMaskTitled | NSWindowStyleMaskClosable,
            NSBackingStoreBuffered,
            False,
        )
        self._panel.setTitle_("HushType — Permissions")
        self._panel.setLevel_(NSFloatingWindowLevel)
        self._panel.setReleasedWhenClosed_(False)
        # stay visible while the user is over in System Settings granting things
        self._panel.setHidesOnDeactivate_(False)
        self._panel.center()
        self._actions = _Actions.alloc().initWithBoard_(self)
        self._status_labels = {}
        content = self._panel.contentView()

        intro = NSTextField.labelWithString_(
            "HushType needs three one-time permissions. Grant each, then Refresh."
        )
        intro.setFrame_(NSMakeRect(_PAD, h - 30, _W - 2 * _PAD, 18))
        intro.setFont_(NSFont.systemFontOfSize_(12))
        content.addSubview_(intro)

        for i, (key, title, why) in enumerate(_ROWS):
            y = h - 40 - _ROW_H * (i + 1)
            name = NSTextField.labelWithString_(title)
            name.setFont_(NSFont.boldSystemFontOfSize_(13))
            name.setFrame_(NSMakeRect(_PAD + 26, y + 34, 200, 18))
            content.addSubview_(name)

            desc = NSTextField.labelWithString_(why)
            desc.setFont_(NSFont.systemFontOfSize_(11))
            desc.setTextColor_(NSColor.secondaryLabelColor())
            desc.setFrame_(NSMakeRect(_PAD + 26, y + 14, 300, 16))
            content.addSubview_(desc)

            dot = NSTextField.labelWithString_("❌")
            dot.setFrame_(NSMakeRect(_PAD, y + 32, 22, 20))
            content.addSubview_(dot)
            self._status_labels[key] = dot

            btn = NSButton.buttonWithTitle_target_action_(
                "Open Settings", self._actions, "openSettings:"
            )
            btn.setBezelStyle_(NSBezelStyleRounded)
            btn.setTag_(i)
            btn.setFrame_(NSMakeRect(_W - 130 - _PAD, y + 18, 130, 28))
            content.addSubview_(btn)

        refresh = NSButton.buttonWithTitle_target_action_(
            "Refresh status", self._actions, "refresh:"
        )
        refresh.setBezelStyle_(NSBezelStyleRounded)
        refresh.setFrame_(NSMakeRect(_W - 130 - _PAD, _PAD - 6, 130, 28))
        content.addSubview_(refresh)

    def refresh(self) -> dict:
        st = permissions.status()
        for key, label in self._status_labels.items():
            label.setStringValue_("✅" if st[key] else "❌")
        return st

    def show(self) -> None:
        self.refresh()
        self._panel.makeKeyAndOrderFront_(None)

    def close(self) -> None:
        self._panel.orderOut_(None)
