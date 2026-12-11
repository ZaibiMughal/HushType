"""Floating status pill, top-center just below the menu bar.

Auto-sizes to its text with even padding. All methods must be called on the
main thread (use AppHelper.callAfter).
"""

from AppKit import (
    NSBackingStoreBuffered,
    NSColor,
    NSFont,
    NSFontWeightMedium,
    NSMakeRect,
    NSPanel,
    NSScreen,
    NSStatusWindowLevel,
    NSTextField,
    NSWindowStyleMaskBorderless,
)

_H = 36  # pill height
_PAD = 22  # horizontal padding each side
_MARGIN = 10  # gap below the menu bar


class Overlay:
    def __init__(self):
        self._panel = NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, 200, _H),
            NSWindowStyleMaskBorderless,
            NSBackingStoreBuffered,
            False,
        )
        self._panel.setLevel_(NSStatusWindowLevel)
        self._panel.setHidesOnDeactivate_(False)
        self._panel.setOpaque_(False)
        self._panel.setBackgroundColor_(NSColor.clearColor())
        self._panel.setIgnoresMouseEvents_(True)
        self._panel.setCollectionBehavior_(1 << 0)  # can join all spaces

        content = self._panel.contentView()
        content.setWantsLayer_(True)
        layer = content.layer()
        layer.setCornerRadius_(_H / 2)
        layer.setBackgroundColor_(
            NSColor.colorWithCalibratedWhite_alpha_(0.08, 0.92).CGColor()
        )

        self._label = NSTextField.labelWithString_("")
        self._label.setFont_(NSFont.systemFontOfSize_weight_(13, NSFontWeightMedium))
        self._label.setTextColor_(NSColor.whiteColor())
        content.addSubview_(self._label)

    def show(self, text: str) -> None:
        self._label.setStringValue_(text)
        self._label.sizeToFit()
        size = self._label.frame().size
        w = size.width + 2 * _PAD
        visible = NSScreen.mainScreen().visibleFrame()
        x = visible.origin.x + (visible.size.width - w) / 2
        y = visible.origin.y + visible.size.height - _H - _MARGIN
        self._panel.setFrame_display_(NSMakeRect(x, y, w, _H), True)
        self._label.setFrame_(
            NSMakeRect(_PAD, (_H - size.height) / 2, size.width, size.height)
        )
        self._panel.orderFrontRegardless()

    def hide(self) -> None:
        self._panel.orderOut_(None)
