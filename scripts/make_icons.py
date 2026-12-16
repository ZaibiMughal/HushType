"""Generate the HushType logo, app icon and status-bar template icons.

The logo is the Hexspire hexagon with a voice waveform inside. Its shapes
are defined once below (in the SVG's coordinates) and drawn into every
output.

Outputs:
  docs/logo.svg                     - the mark alone
  docs/icon.png                     - the app icon for the project page
  docs/social-preview.png           - 1280 x 640 image for GitHub's link preview
  hushtype/resources/mic.png        - idle (template, adapts to menu bar theme)
  hushtype/resources/mic_rec.png    - recording (red dot, not template)
  hushtype/resources/mic_busy.png   - transcribing (template)
  hushtype/resources/mic_warn.png   - error (template)
  hushtype/resources/AppIcon.icns   - app bundle icon (dark square + mark)
"""

import subprocess
from pathlib import Path

from AppKit import (
    NSAttributedString,
    NSBezierPath,
    NSBitmapImageRep,
    NSColor,
    NSFont,
    NSFontAttributeName,
    NSForegroundColorAttributeName,
    NSGradient,
    NSGraphicsContext,
    NSImage,
    NSImageSymbolConfiguration,
    NSMakeRect,
    NSPNGFileType,
)
from Foundation import NSMakeSize

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "hushtype" / "resources"
DOCS = ROOT / "docs"
RES.mkdir(parents=True, exist_ok=True)

# The mark, in SVG coordinates (y grows downward), viewBox below.
VIEWBOX = (18, 13, 64, 74)  # x, y, width, height
HEXAGON = [(50, 16), (79.4, 33), (79.4, 67), (50, 84), (20.6, 67), (20.6, 33)]
HEX_STROKE, HEX_WIDTH = "#4c4c9e", 4
GRADIENT = ("#6366f1", "#a78bfa")  # top left to bottom right
# five rounded bars, short, tall, tallest, tall, short: (centre x, height)
BAR_WIDTH = 6
BARS = [(31, 12), (40.5, 24), (50, 34), (59.5, 24), (69, 12)]
APP_BACKGROUND = "#0d1114"


def hex_color(value: str, alpha: float = 1.0):
    r, g, b = (int(value[i : i + 2], 16) / 255 for i in (1, 3, 5))
    return NSColor.colorWithCalibratedRed_green_blue_alpha_(r, g, b, alpha)


def bar_rects() -> list[tuple[float, float, float, float]]:
    """(x, y, width, height) of each bar, centred on y = 50."""
    return [(cx - BAR_WIDTH / 2, 50 - h / 2, BAR_WIDTH, h) for cx, h in BARS]


def write_logo_svg(path: Path) -> None:
    x0, y0, w, h = VIEWBOX
    points = " ".join(f"{x},{y}" for x, y in HEXAGON)
    bars = "\n".join(
        f'  <rect x="{x:g}" y="{y:g}" width="{bw:g}" height="{bh:g}" '
        f'rx="{BAR_WIDTH / 2:g}" fill="url(#wave)"/>'
        for x, y, bw, bh in bar_rects()
    )
    path.write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0} {y0} {w} {h}" '
        f'role="img" aria-label="HushType">\n'
        f'  <defs><linearGradient id="wave" gradientUnits="userSpaceOnUse" '
        f'x1="28" y1="33" x2="72" y2="67">'
        f'<stop offset="0" stop-color="{GRADIENT[0]}"/>'
        f'<stop offset="1" stop-color="{GRADIENT[1]}"/></linearGradient></defs>\n'
        f'  <polygon points="{points}" fill="none" stroke="{HEX_STROKE}" '
        f'stroke-width="{HEX_WIDTH}"/>\n'
        f"{bars}\n</svg>\n"
    )


def draw_mark(left: float, bottom: float, height: float, template: bool = False):
    """Draw the mark into the current AppKit context, height points tall.
    template: solid black, with thicker lines so it reads at menu bar size."""
    x0, y0, _, h = VIEWBOX
    s = height / h

    def pt(x, y):  # SVG coordinates to AppKit (y grows upward)
        return left + (x - x0) * s, bottom + (y0 + h - y) * s

    hexagon = NSBezierPath.bezierPath()
    hexagon.moveToPoint_(pt(*HEXAGON[0]))
    for p in HEXAGON[1:]:
        hexagon.lineToPoint_(pt(*p))
    hexagon.closePath()
    hexagon.setLineWidth_(HEX_WIDTH * s * (1.6 if template else 1.0))
    hexagon.setLineJoinStyle_(1 if template else 0)  # round when small
    (NSColor.blackColor() if template else hex_color(HEX_STROKE)).set()
    hexagon.stroke()

    bars = NSBezierPath.bezierPath()
    for x, y, bw, bh in bar_rects():
        if template:  # wider bars, same centres
            x, bw = x - bw * 0.15, bw * 1.3
        bx, by = pt(x, y + bh)
        radius = bw * s / 2
        bars.appendBezierPath_(
            NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
                NSMakeRect(bx, by, bw * s, bh * s), radius, radius
            )
        )
    if template:
        NSColor.blackColor().set()
        bars.fill()
    else:
        grad = NSGradient.alloc().initWithStartingColor_endingColor_(
            hex_color(GRADIENT[0]), hex_color(GRADIENT[1])
        )
        grad.drawInBezierPath_angle_(bars, -45.0)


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


def app_icon_image(size: int) -> NSImage:
    """A macOS style rounded square, very dark, with the mark centred."""
    canvas = NSImage.alloc().initWithSize_(NSMakeSize(size, size))
    canvas.lockFocus()
    radius = size * 0.22
    rect = NSMakeRect(size * 0.04, size * 0.04, size * 0.92, size * 0.92)
    hex_color(APP_BACKGROUND).set()
    NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(rect, radius, radius).fill()
    mark_h = size * 0.62
    mark_w = mark_h * VIEWBOX[2] / VIEWBOX[3]
    draw_mark((size - mark_w) / 2, (size - mark_h) / 2, mark_h)
    canvas.unlockFocus()
    return canvas


def make_app_icon() -> None:
    iconset = RES / "AppIcon.iconset"
    iconset.mkdir(exist_ok=True)
    for size in [16, 32, 64, 128, 256, 512, 1024]:
        canvas = app_icon_image(size)
        save_png(canvas, iconset / f"icon_{size}x{size}.png", size)
        if size <= 512:
            save_png(canvas, iconset / f"icon_{size // 2}x{size // 2}@2x.png", size)
    subprocess.run(
        ["iconutil", "-c", "icns", str(iconset), "-o", str(RES / "AppIcon.icns")],
        check=True,
    )
    save_png(app_icon_image(128), DOCS / "icon.png", 128)


def make_template_mark_png(out: Path, size: int = 44) -> None:
    canvas = NSImage.alloc().initWithSize_(NSMakeSize(size, size))
    canvas.lockFocus()
    mark_h = size * 0.9
    mark_w = mark_h * VIEWBOX[2] / VIEWBOX[3]
    draw_mark((size - mark_w) / 2, (size - mark_h) / 2, mark_h, template=True)
    canvas.unlockFocus()
    save_png(canvas, out, size)


def make_social_preview(out: Path, width: int = 1280, height: int = 640) -> None:
    canvas = NSImage.alloc().initWithSize_(NSMakeSize(width, height))
    canvas.lockFocus()
    hex_color(APP_BACKGROUND).set()
    NSBezierPath.fillRect_(NSMakeRect(0, 0, width, height))
    mark_h = 250
    mark_w = mark_h * VIEWBOX[2] / VIEWBOX[3]
    draw_mark((width - mark_w) / 2, 300, mark_h)

    def text(value: str, size: float, color: str, weight: float, y: float) -> None:
        attrs = {
            NSFontAttributeName: NSFont.systemFontOfSize_weight_(size, weight),
            NSForegroundColorAttributeName: hex_color(color),
        }
        line = NSAttributedString.alloc().initWithString_attributes_(value, attrs)
        line.drawAtPoint_(((width - line.size().width) / 2, y))

    text("HushType", 84, "#f2f2f4", 0.4, 175)
    text(
        "Private dictation for Mac. Whisper runs on your Mac.", 36, "#a1a1a8", 0.0, 115
    )
    canvas.unlockFocus()
    rep = NSBitmapImageRep.alloc().initWithBitmapDataPlanes_pixelsWide_pixelsHigh_bitsPerSample_samplesPerPixel_hasAlpha_isPlanar_colorSpaceName_bytesPerRow_bitsPerPixel_(  # noqa: E501 (PyObjC selector)
        None, width, height, 8, 4, True, False, "NSCalibratedRGBColorSpace", 0, 0
    )
    ctx = NSGraphicsContext.graphicsContextWithBitmapImageRep_(rep)
    NSGraphicsContext.setCurrentContext_(ctx)
    canvas.drawInRect_(NSMakeRect(0, 0, width, height))
    ctx.flushGraphics()
    rep.representationUsingType_properties_(
        NSPNGFileType, None
    ).writeToFile_atomically_(str(out), True)


if __name__ == "__main__":
    make_symbol_png("mic", RES / "mic.png")
    make_symbol_png("hourglass", RES / "mic_busy.png")
    make_symbol_png("exclamationmark.triangle", RES / "mic_warn.png")
    make_recording_png(RES / "mic_rec.png")
    make_app_icon()
    write_logo_svg(DOCS / "logo.svg")
    make_social_preview(DOCS / "social-preview.png")
    print("icons written to", RES, "and", DOCS)
