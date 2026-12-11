"""Generate status-bar template icons (SF Symbols) and the HushType app icon.

Outputs:
  hushtype/resources/mic.png        - idle (template, adapts to menu bar theme)
  hushtype/resources/mic_rec.png    - recording (red dot, not template)
  hushtype/resources/mic_busy.png   - transcribing (template)
  hushtype/resources/mic_warn.png   - error (template)
  hushtype/resources/AppIcon.icns   - app bundle icon (gradient + mic)
"""

import subprocess
from pathlib import Path

from AppKit import (
    NSBezierPath,
    NSBitmapImageRep,
    NSColor,
    NSGraphicsContext,
    NSImage,
    NSImageSymbolConfiguration,
    NSMakeRect,
    NSPNGFileType,
)
from Foundation import NSMakeSize

RES = Path(__file__).resolve().parent.parent / "hushtype" / "resources"
RES.mkdir(parents=True, exist_ok=True)


def save_png(image: NSImage, path: Path, size: int) -> None:
    rep = NSBitmapImageRep.alloc().initWithBitmapDataPlanes_pixelsWide_pixelsHigh_bitsPerSample_samplesPerPixel_hasAlpha_isPlanar_colorSpaceName_bytesPerRow_bitsPerPixel_(  # noqa: E501 (PyObjC selector)
        None, size, size, 8, 4, True, False, "NSCalibratedRGBColorSpace", 0, 0
    )
    ctx = NSGraphicsContext.graphicsContextWithBitmapImageRep_(rep)
    NSGraphicsContext.setCurrentContext_(ctx)
    image.drawInRect_(NSMakeRect(0, 0, size, size))
    ctx.flushGraphics()
    rep.representationUsingType_properties_(
        NSPNGFileType, None
    ).writeToFile_atomically_(str(path), True)


def symbol_image(name: str, point_size: float) -> NSImage:
    cfg = NSImageSymbolConfiguration.configurationWithPointSize_weight_(point_size, 5)
    img = NSImage.imageWithSystemSymbolName_accessibilityDescription_(name, None)
    img = img.imageWithSymbolConfiguration_(cfg)
    return img


def make_symbol_png(name: str, out: Path, size: int = 44) -> None:
    img = symbol_image(name, size * 0.6)
    canvas = NSImage.alloc().initWithSize_(NSMakeSize(size, size))
    canvas.lockFocus()
    NSColor.blackColor().set()
    w, h = img.size().width, img.size().height
    scale = min((size * 0.82) / w, (size * 0.82) / h)
    dw, dh = w * scale, h * scale
    img.drawInRect_(NSMakeRect((size - dw) / 2, (size - dh) / 2, dw, dh))
    canvas.unlockFocus()
    save_png(canvas, out, size)


def make_recording_png(out: Path, size: int = 44) -> None:
    canvas = NSImage.alloc().initWithSize_(NSMakeSize(size, size))
    canvas.lockFocus()
    NSColor.colorWithCalibratedRed_green_blue_alpha_(0.93, 0.20, 0.20, 1.0).set()
    pad = size * 0.16
    NSBezierPath.bezierPathWithOvalInRect_(
        NSMakeRect(pad, pad, size - 2 * pad, size - 2 * pad)
    ).fill()
    canvas.unlockFocus()
    save_png(canvas, out, size)


def make_app_icon() -> None:
    iconset = RES / "AppIcon.iconset"
    iconset.mkdir(exist_ok=True)
    for size in [16, 32, 64, 128, 256, 512, 1024]:
        canvas = NSImage.alloc().initWithSize_(NSMakeSize(size, size))
        canvas.lockFocus()
        # rounded-rect indigo->violet vertical gradient background
        radius = size * 0.22
        rect = NSMakeRect(size * 0.04, size * 0.04, size * 0.92, size * 0.92)
        path = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
            rect, radius, radius
        )
        from AppKit import NSGradient

        grad = NSGradient.alloc().initWithStartingColor_endingColor_(
            NSColor.colorWithCalibratedRed_green_blue_alpha_(0.35, 0.20, 0.95, 1.0),
            NSColor.colorWithCalibratedRed_green_blue_alpha_(0.62, 0.30, 0.98, 1.0),
        )
        grad.drawInBezierPath_angle_(path, 90.0)
        # white mic symbol
        img = symbol_image("mic.fill", size * 0.5)
        white = NSImage.alloc().initWithSize_(img.size())
        white.lockFocus()
        NSColor.whiteColor().set()
        NSMakeRect(0, 0, img.size().width, img.size().height)
        img.drawInRect_(NSMakeRect(0, 0, img.size().width, img.size().height))
        from AppKit import NSCompositingOperationSourceIn, NSRectFillUsingOperation

        NSRectFillUsingOperation(
            NSMakeRect(0, 0, img.size().width, img.size().height),
            NSCompositingOperationSourceIn,
        )
        white.unlockFocus()
        w, h = white.size().width, white.size().height
        scale = min((size * 0.52) / w, (size * 0.52) / h)
        dw, dh = w * scale, h * scale
        white.drawInRect_(NSMakeRect((size - dw) / 2, (size - dh) / 2, dw, dh))
        canvas.unlockFocus()
        save_png(canvas, iconset / f"icon_{size}x{size}.png", size)
        if size <= 512:
            save_png(canvas, iconset / f"icon_{size // 2}x{size // 2}@2x.png", size)
    subprocess.run(
        ["iconutil", "-c", "icns", str(iconset), "-o", str(RES / "AppIcon.icns")],
        check=True,
    )


if __name__ == "__main__":
    make_symbol_png("mic", RES / "mic.png")
    make_symbol_png("hourglass", RES / "mic_busy.png")
    make_symbol_png("exclamationmark.triangle", RES / "mic_warn.png")
    make_recording_png(RES / "mic_rec.png")
    make_app_icon()
    print("icons written to", RES)
