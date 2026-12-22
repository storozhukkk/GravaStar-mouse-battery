import unittest

from PIL import Image

from mousebattery.artwork import tray_image


def small_icon_mask(level):
    image = tray_image(level, (248, 248, 248))
    return image.getchannel("A").resize((16, 16), Image.Resampling.LANCZOS)


class TrayArtworkTest(unittest.TestCase):
    def test_percentage_sign_is_visible_at_tray_size(self):
        for level in (0, 5, 10, 55, 99, 100):
            with self.subTest(level=level):
                mask = small_icon_mask(level)
                ink = mask.point(lambda alpha: 255 if alpha >= 100 else 0)
                _, _, right, bottom = ink.getbbox()
                suffix = ink.crop((right - 5, bottom - 6, right, bottom))
                # Both dots and the rising slash must survive at 16 px, with
                # clear space between the dots and the middle of the slash.
                for point in ((1, 0), (3, 0), (2, 2), (1, 3), (3, 4)):
                    self.assertEqual(suffix.getpixel(point), 255, point)
                for point in ((2, 0), (0, 2), (4, 2), (2, 4)):
                    self.assertEqual(suffix.getpixel(point), 0, point)

    def test_missing_reading_shows_only_a_dash(self):
        ink = small_icon_mask(None).point(lambda alpha: 255 if alpha >= 100 else 0)
        dash = ink.crop(ink.getbbox())
        self.assertGreater(dash.width, 2 * dash.height)
        self.assertEqual(dash.getextrema(), (255, 255))

    def test_full_charge_keeps_digits_and_percent_on_one_baseline(self):
        mask = small_icon_mask(100).point(lambda alpha: 255 if alpha >= 100 else 0)
        digits = mask.crop((0, 0, 10, 16)).getbbox()
        suffix = mask.crop((11, 0, 16, 16)).getbbox()
        self.assertIsNotNone(digits)
        self.assertIsNotNone(suffix)
        self.assertLessEqual(abs(digits[3] - suffix[3]), 1)
        self.assertLess(suffix[1], digits[3])
