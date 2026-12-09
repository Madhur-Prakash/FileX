"""Annotations drawn onto an image with Pillow, for ``filex annotate``: the marks of the
desktop app's Annotate editor (arrow, box, ellipse, highlighter, line, text), in the same
colours and proportions."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from PIL import Image, ImageColor, ImageDraw, ImageFont

# The editor's palette, by name, so the command line can say "--color red".
COLORS = {"red": "#e8412f", "orange": "#f4602c", "yellow": "#ffd166", "green": "#06d6a0", "blue": "#118ab2",
          "purple": "#8338ec", "black": "#1b1b1f", "white": "#ffffff"}
TOOLS = ("arrow", "rect", "ellipse", "highlight", "line", "text")


@dataclass
class Mark:
    tool: str
    color: str
    width: float
    points: list[tuple[float, float]] = field(default_factory=list)
    text: str = ""


def default_width(size: tuple[int, int]) -> float:
    """The editor's starting stroke: thicker on bigger pictures."""
    return max(2.0, max(size) / 250)


def resolve_color(value: str) -> str:
    color = COLORS.get(value.strip().lower(), value.strip())
    try:
        ImageColor.getrgb(color)
    except ValueError as exc:
        raise ValueError(f"Unknown colour {value!r}: use a name ({', '.join(COLORS)}) or #rrggbb") from exc
    return color


def _font(pixels: int) -> ImageFont.ImageFont:
    for name in ("segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf", "Arial Bold.ttf"):
        try:
            return ImageFont.truetype(name, pixels)
        except OSError:
            continue
    return ImageFont.load_default(pixels)


def draw_marks(image: Image.Image, marks: list[Mark]) -> Image.Image:
    """``image`` with ``marks`` drawn on it, at full resolution. Highlighter marks are
    see-through, as in the editor."""
    base = image.convert("RGBA")
    for mark in marks:
        if not mark.points:
            continue
        layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(layer)
        rgb = ImageColor.getrgb(mark.color)[:3]
        color = (*rgb, 110 if mark.tool == "highlight" else 255)
        width = max(1, round(mark.width * (4 if mark.tool == "highlight" else 1)))
        (x1, y1), (x2, y2) = mark.points[0], mark.points[-1]
        if mark.tool in ("line", "highlight"):
            draw.line([(x1, y1), (x2, y2)], fill=color, width=width)
            if mark.tool == "line":  # round ends, like the pen
                for x, y in ((x1, y1), (x2, y2)):
                    draw.ellipse((x - width / 2, y - width / 2, x + width / 2, y + width / 2), fill=color)
        elif mark.tool == "rect":
            draw.rectangle((min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)), outline=color, width=width)
        elif mark.tool == "ellipse":
            draw.ellipse((min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)), outline=color, width=width)
        elif mark.tool == "arrow":
            angle = math.atan2(y2 - y1, x2 - x1)
            head = max(10.0, mark.width * 4)
            wing = math.radians(26)
            # stop the shaft inside the head so its end doesn't poke out of the tip
            shaft_end = (x2 - head * 0.6 * math.cos(angle), y2 - head * 0.6 * math.sin(angle))
            draw.line([(x1, y1), shaft_end], fill=color, width=width)
            draw.polygon([(x2, y2),
                          (x2 - head * math.cos(angle - wing), y2 - head * math.sin(angle - wing)),
                          (x2 - head * math.cos(angle + wing), y2 - head * math.sin(angle + wing))], fill=color)
        elif mark.tool == "text" and mark.text:
            font = _font(max(8, round(mark.width * 6)))
            # the editor draws text from its baseline at the point clicked
            draw.text((x1, y1), mark.text, fill=color, font=font, anchor="ls")
        base = Image.alpha_composite(base, layer)
    return base if image.mode == "RGBA" else base.convert(image.mode if image.mode in ("RGB", "L") else "RGB")
