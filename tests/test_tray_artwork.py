import unittest
from unittest.mock import patch

from PIL import Image, ImageFont

from mousebattery.artwork import tray_image


def small_icon_mask(level):
    image = tray_image(level, (248, 248, 248))
    return image.getchannel("A").resize((16, 16), Image.Resampling.LANCZOS)


class TrayArtworkTest(unittest.TestCase):
    def test_every_reading_has_a_distinct_number_above_the_gauge(self):
        numbers = set()
        for level in range(101):
            mask = small_icon_mask(level).point(lambda alpha: 255 if alpha >= 100 else 0)
            number = mask.crop((0, 0, 16, 9))
            self.assertIsNotNone(number.getbbox(), level)
            self.assertIsNone(mask.crop((0, 9, 16, 10)).getbbox(), level)
            numbers.add(number.tobytes())
        self.assertEqual(len(numbers), 101)

    def test_battery_fills_from_left_to_right_at_tray_size(self):
        for level, expected_fill in ((0, (False, False, False)),
                                     (50, (True, False, False)),
                                     (100, (True, True, True))):
            with self.subTest(level=level):
                mask = small_icon_mask(level)
                # Sample the interior and the terminal of the battery at 16 px.
                self.assertEqual(tuple(mask.getpixel((x, 12)) >= 100 for x in (4, 8, 10)),
                                 expected_fill)
                self.assertGreaterEqual(mask.getpixel((14, 12)), 100)

    def test_missing_reading_shows_only_a_dash_even_with_the_fallback_font(self):
        with patch("mousebattery.artwork.tray_font", return_value=ImageFont.load_default(size=80)):
            ink = small_icon_mask(None).point(lambda alpha: 255 if alpha >= 100 else 0)
        dash = ink.crop(ink.getbbox())
        self.assertGreater(dash.width, 2 * dash.height)
        self.assertEqual(dash.getextrema(), (255, 255))
