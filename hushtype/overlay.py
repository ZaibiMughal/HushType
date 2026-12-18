"""Floating status bubble, top-center just below the menu bar.

Three looks:
- recording: a pulsing red dot, "Recording", bars that follow the live
  microphone level, and a quiet "esc to cancel" hint;
- busy: a spinner and what is happening ("Transcribing…", "Polishing…");
- notice: plain text ("Copied").

The bars show real loudness, newest on the left, so a wrong or muted
microphone is visible at once. With Reduce Motion on, the dot does not pulse
and the bars jump instead of gliding.

All methods must be called on the main thread (use AppHelper.callAfter).
"""

from collections import deque

from AppKit import (
    NSAppearance,
    NSAppearanceNameDarkAqua,
    NSBackingStoreBuffered,
    NSColor,
    NSControlSizeSmall,
    NSFont,
    NSFontWeightMedium,
    NSFontWeightRegular,
    NSFontWeightSemibold,
    NSMakeRect,
    NSPanel,
    NSProgressIndicator,
    NSProgressIndicatorStyleSpinning,
    NSScreen,
    NSStatusWindowLevel,
    NSTextField,
    NSWindowStyleMaskBorderless,
    NSWorkspace,
)
from Quartz import CABasicAnimation, CALayer, CATransaction

_H = 36  # bubble height
_PAD = 22  # horizontal padding each side for plain text
_EDGE = 14  # padding at the start of the recording and busy looks
_GAP = 8  # between the parts inside the bubble
_MARGIN = 10  # gap below the menu bar
_DOT = 8
_SPIN = 14

BARS = 7
_BAR_W, _BAR_GAP = 3, 3
_BAR_MIN, _BAR_MAX = 4.0, 18.0
_PULSE_KEY = "pulse"


def bar_heights(levels) -> list[float]:
    """Bar heights in points for recent levels (0 to 1, newest first)."""
    values = list(levels)[:BARS]
    values += [0.0] * (BARS - len(values))
    return [_BAR_MIN + (_BAR_MAX - _BAR_MIN) * min(1.0, max(0.0, v)) for v in values]


def _label(size: float, weight, alpha: float) -> NSTextField:
    label = NSTextField.labelWithString_("")
    label.setFont_(NSFont.systemFontOfSize_weight_(size, weight))
    label.setTextColor_(NSColor.colorWithCalibratedWhite_alpha_(1.0, alpha))
    return label


def _reduce_motion() -> bool:
    return bool(NSWorkspace.sharedWorkspace().accessibilityDisplayShouldReduceMotion())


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

        self._label = _label(13, NSFontWeightMedium, 1.0)
        self._hint = _label(11, NSFontWeightRegular, 0.55)
        self._hint.setStringValue_("esc to cancel")
        content.addSubview_(self._label)
        content.addSubview_(self._hint)

        self._spinner = NSProgressIndicator.alloc().initWithFrame_(
            NSMakeRect(0, 0, _SPIN, _SPIN)
        )
        self._spinner.setStyle_(NSProgressIndicatorStyleSpinning)
        self._spinner.setControlSize_(NSControlSizeSmall)
        self._spinner.setDisplayedWhenStopped_(False)
        self._spinner.setAppearance_(
            NSAppearance.appearanceNamed_(NSAppearanceNameDarkAqua)
        )
        content.addSubview_(self._spinner)

        self._dot = CALayer.layer()
        self._dot.setCornerRadius_(_DOT / 2)
        self._dot.setBackgroundColor_(NSColor.systemRedColor().CGColor())
        layer.addSublayer_(self._dot)

        bar_color = NSColor.colorWithCalibratedRed_green_blue_alpha_(
            0.65, 0.71, 0.99, 1.0
        ).CGColor()
        self._bars = []
        for _ in range(BARS):
            bar = CALayer.layer()
            bar.setCornerRadius_(_BAR_W / 2)
            bar.setBackgroundColor_(bar_color)
            layer.addSublayer_(bar)
            self._bars.append(bar)

        self._levels: deque[float] = deque(maxlen=BARS)
        self._bars_x = 0.0
        self._recording = False
        self._show_parts(recording=False, busy=False)

    # -- public ------------------------------------------------------------
    def show(self, text: str, busy: bool = False) -> None:
        """Plain text, or with busy a spinner before it."""
        self._recording = False
        self._dot.removeAnimationForKey_(_PULSE_KEY)
        self._show_parts(recording=False, busy=busy)
        self._label.setFont_(NSFont.systemFontOfSize_weight_(13, NSFontWeightMedium))
        self._label.setStringValue_(text)
        self._label.sizeToFit()
        size = self._label.frame().size
        if busy:
            w = _EDGE + _SPIN + _GAP + size.width + _PAD
            self._spinner.setFrame_(NSMakeRect(_EDGE, (_H - _SPIN) / 2, _SPIN, _SPIN))
            self._spinner.startAnimation_(None)
            x = _EDGE + _SPIN + _GAP
        else:
            w = size.width + 2 * _PAD
            self._spinner.stopAnimation_(None)
            x = _PAD
        self._label.setFrame_(
            NSMakeRect(x, (_H - size.height) / 2, size.width, size.height)
        )
        self._place(w)

    def show_recording(self) -> None:
        """Red dot, "Recording", live level bars and the cancel hint."""
        self._recording = True
        self._levels.clear()
        self._spinner.stopAnimation_(None)
        self._show_parts(recording=True, busy=False)
        self._label.setFont_(NSFont.systemFontOfSize_weight_(13, NSFontWeightSemibold))
        self._label.setStringValue_("Recording")
        self._label.sizeToFit()
        self._hint.sizeToFit()
        label, hint = self._label.frame().size, self._hint.frame().size
        bars_w = BARS * _BAR_W + (BARS - 1) * _BAR_GAP

        x = _EDGE
        CATransaction.begin()
        CATransaction.setDisableActions_(True)  # place parts without gliding
        self._dot.setFrame_(((x, (_H - _DOT) / 2), (_DOT, _DOT)))
        x += _DOT + _GAP
        self._label.setFrame_(
            NSMakeRect(x, (_H - label.height) / 2, label.width, label.height)
        )
        x += label.width + _GAP + 2
        self._bars_x = x
        self._draw_bars()
        CATransaction.commit()
        x += bars_w + _GAP + 2
        self._hint.setFrame_(
            NSMakeRect(x, (_H - hint.height) / 2, hint.width, hint.height)
        )
        x += hint.width + _EDGE + 2

        self._dot.removeAnimationForKey_(_PULSE_KEY)
        if not _reduce_motion():
            pulse = CABasicAnimation.animationWithKeyPath_("opacity")
            pulse.setFromValue_(1.0)
            pulse.setToValue_(0.35)
            pulse.setDuration_(0.8)
            pulse.setAutoreverses_(True)
            pulse.setRepeatCount_(float("inf"))
            self._dot.addAnimation_forKey_(pulse, _PULSE_KEY)
        self._place(x)

    def set_level(self, level: float) -> None:
        """Newest microphone level, 0 to 1. Ignored unless recording."""
        if not self._recording:
            return
        self._levels.appendleft(level)
        CATransaction.begin()
        if _reduce_motion():
            CATransaction.setDisableActions_(True)
        else:
            CATransaction.setAnimationDuration_(0.12)
        self._draw_bars()
        CATransaction.commit()

    def hide(self) -> None:
        self._recording = False
        self._spinner.stopAnimation_(None)
        self._dot.removeAnimationForKey_(_PULSE_KEY)
        self._panel.orderOut_(None)

    # -- internals ---------------------------------------------------------
    def _show_parts(self, recording: bool, busy: bool) -> None:
        self._dot.setHidden_(not recording)
        for bar in self._bars:
            bar.setHidden_(not recording)
        self._hint.setHidden_(not recording)
        self._spinner.setHidden_(not busy)

    def _draw_bars(self) -> None:
        x = self._bars_x
        for bar, h in zip(self._bars, bar_heights(self._levels), strict=True):
            bar.setFrame_(((x, (_H - h) / 2), (_BAR_W, h)))
            x += _BAR_W + _BAR_GAP

    def _place(self, w: float) -> None:
        visible = NSScreen.mainScreen().visibleFrame()
        x = visible.origin.x + (visible.size.width - w) / 2
        y = visible.origin.y + visible.size.height - _H - _MARGIN
        self._panel.setFrame_display_(NSMakeRect(x, y, w, _H), True)
        self._panel.orderFrontRegardless()
