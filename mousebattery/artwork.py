"""Battery tray icons and application artwork for Windows."""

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
        width = min(59, round(mask.width * 32 / mask.height))
        digits = mask.resize((width, 32), Image.Resampling.LANCZOS)
        alpha.paste(digits, ((64 - width) // 2, 3))

        draw = ImageDraw.Draw(alpha)
        draw.rounded_rectangle((6, 41, 52, 59), radius=5, outline=255, width=4)
        draw.rounded_rectangle((54, 46, 58, 54), radius=2, fill=255)
        if percent > 0:
            # Keep a sliver visible for a low but nonzero reading at tray size.
            fill_width = max(3, round(33 * percent / 100))
            draw.rectangle((13, 48, 13 + fill_width - 1, 52), fill=255)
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
