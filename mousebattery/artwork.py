"""Transparent tray numerals and application artwork for Windows."""

from functools import lru_cache
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


@lru_cache(maxsize=1)
def tray_font():
    fonts = Path(os.environ["WINDIR"]) / "Fonts"
    for name in ("seguisb.ttf", "segoeui.ttf"):
        try:
            return ImageFont.truetype(str(fonts / name), 80)
        except OSError:
            continue
    return ImageFont.load_default(size=80)


def tray_image(percent, ink):
    label = str(percent) if percent is not None else "–"
    font = tray_font()
    left, top, right, bottom = font.getbbox(label)
    mask = Image.new("L", (right - left, bottom - top))
    ImageDraw.Draw(mask).text((-left, -top), label, font=font, fill=255)
    mask = mask.crop(mask.getbbox())
    alpha = Image.new("L", (64, 64))
    if percent is None:
        alpha.paste(mask.resize((32, 5), Image.Resampling.LANCZOS), (16, 29))
    else:
        if percent == 100:
            # Stagger four characters instead of squeezing them into a 16 px row.
            size, origin = (54, 36), (1, 2)
            x, y = 43, 38
        else:
            # Align the suffix on a whole pixel in the 16 px tray icon.
            x, y = (36 if percent < 10 else 44), 27
            width = min(x - 4, round(mask.width * 40 / mask.height))
            size, origin = (width, 40), (x - 4 - width, 12)
        alpha.paste(mask.resize(size, Image.Resampling.LANCZOS), origin)

        # Two dots and a diagonal survive downsampling better than a tiny font glyph.
        draw = ImageDraw.Draw(alpha)
        draw.line((x + 2, y + 22, x + 17, y + 1), fill=255, width=4)
        draw.ellipse((x, y, x + 7, y + 7), fill=255)
        draw.ellipse((x + 12, y + 17, x + 19, y + 24), fill=255)
    image = Image.new("RGBA", alpha.size, (*ink, 255))
    image.putalpha(alpha)
    return image


def app_image():
    image = Image.new("RGBA", (128, 128))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((6, 6, 121, 121), radius=28, fill="#24282C")
    draw.rounded_rectangle((35, 17, 92, 110), radius=28, fill="#EFF2F4")
    draw.rounded_rectangle((59, 30, 68, 52), radius=4, fill="#24282C")
    return image
