from dataclasses import replace
import unittest
from unittest.mock import patch

from mousebattery.gravastar import Lighting, LightMode, LightingUnavailable, Receiver


class LightingTest(unittest.TestCase):
    def setUp(self):
        self.receiver = Receiver()
        # Lighting block captured from the Mercury M1, including the enable flag.
        self.block = bytes.fromhex("02 E6 71 AD 02 04 49 01 54")
        self.writes = []
        self.ignored_addresses = set()
        self.state = patch.object(self.receiver, "connection_state", return_value="live").start()
        patch("mousebattery.winhid.flush", return_value=True).start()
        patch("mousebattery.winhid.transfer", side_effect=self.transfer).start()
        self.addCleanup(patch.stopall)

    def transfer(self, handle, *, data=None, length=0, timeout_ms):
        if data is None:
            return self.reply
        self.assertEqual(len(data), 17)
        self.assertEqual(sum(data) & 255, 0x55)
        address = int.from_bytes(data[3:5], "big")
        self.assertIn(address, (0xa0, 0xa7))
        response = bytearray(data)
        if data[1] == 8:
            self.assertEqual(address, 0xa0)
            self.assertEqual(data[5], 9)
            response[6:15] = self.block
        else:
            length = 7 if address == 0xa0 else 2
            self.assertEqual((data[1], data[5]), (7, length))
            payload = data[6:6 + length]
            self.assertEqual(sum(payload) % 256, 0x55)
            self.writes.append(payload)
            if address not in self.ignored_addresses:
                self.block = payload + self.block[7:] if address == 0xa0 else self.block[:7] + payload
        response[-1] = (0x55 - sum(response[:-1])) & 255
        self.reply = bytes(response)
        return len(data)

    def test_change_only_rgb_and_read_back(self):
        self.assertEqual(self.receiver.light_color().hex(), "e671ad")
        self.receiver.set_light_color(bytes.fromhex("0870fe"))
        self.assertEqual(len(self.writes), 1)
        self.assertEqual(self.block[:6].hex(), "020870fe0204")
        self.assertEqual(self.block[7:], bytes.fromhex("0154"))
        self.assertEqual(self.receiver.light_color().hex(), "0870fe")

    def test_echoed_write_is_not_enough(self):
        self.ignored_addresses.add(0xa0)
        with self.assertRaises(ValueError):
            self.receiver.set_light_color(bytes(3))

    def test_no_write_for_existing_color_or_unavailable_mouse(self):
        self.receiver.set_light_color(bytes.fromhex("e671ad"))
        for state in ["missing", "offline", "unsupported"]:
            self.state.return_value = state
            with self.assertRaises(LightingUnavailable):
                self.receiver.set_light_color(bytes(3))
        self.assertEqual(self.writes, [])

    def test_effects_off_and_on_preserve_dormant_color_and_speed(self):
        original = self.receiver.lighting()
        self.assertEqual(original, Lighting(LightMode.BREATH, bytes.fromhex("e671ad"), 5))
        original_block = self.block
        self.receiver.set_lighting(original, replace(original, mode=LightMode.OFF))
        self.assertEqual(self.block, original_block[:7] + bytes.fromhex("00 55"))
        self.assertEqual(self.writes, [bytes.fromhex("00 55")])
        for mode in (LightMode.RAINBOW, LightMode.NEON, LightMode.RAINBOW_BREATH,
                     LightMode.FIXED_RAINBOW, LightMode.BREATH, LightMode.FIXED):
            with self.subTest(mode=mode):
                current = self.receiver.lighting()
                rgb = bytes.fromhex("112233") if mode.uses_rgb else original.rgb
                selected = replace(current, mode=mode, rgb=rgb)
                self.receiver.set_lighting(current, selected)
                self.assertEqual(self.receiver.lighting(), selected)
                self.assertEqual(self.block[4:6], original_block[4:6])
                self.assertEqual(self.block[7:], bytes.fromhex("01 54"))
                count = len(self.writes)
                self.receiver.set_lighting(current, selected)
                self.assertEqual(len(self.writes), count)

    def test_stale_mode_and_failed_flag_verification(self):
        current = self.receiver.lighting()
        with self.assertRaises(LightingUnavailable):
            self.receiver.set_lighting(replace(current, mode=LightMode.NEON), replace(current, mode=LightMode.FIXED))
        self.assertEqual(self.writes, [])
        self.ignored_addresses.add(0xa7)
        with self.assertRaises(ValueError):
            self.receiver.set_lighting(current, replace(current, mode=LightMode.OFF))
        self.assertEqual(self.receiver.lighting(), current)

    def test_failed_effect_after_enabling_restores_off_and_allows_retry(self):
        self.block = self.block[:7] + bytes.fromhex("00 55")
        original_block = self.block
        current = self.receiver.lighting()
        selected = replace(current, mode=LightMode.FIXED, rgb=bytes.fromhex("123456"))
        self.ignored_addresses.add(0xa0)
        with self.assertRaises(ValueError):
            self.receiver.set_lighting(current, selected)
        self.assertEqual(self.block, original_block)
        self.assertEqual([len(payload) for payload in self.writes], [2, 7, 2])
        self.ignored_addresses.clear()
        self.receiver.set_lighting(current, selected)
        self.assertEqual(self.receiver.lighting(), selected)

    def test_invalid_block_and_incompatible_effect(self):
        self.block = bytes.fromhex("01 E6 71 AD 02 04 4A 01 54")
        with self.assertRaises(LightingUnavailable):
            self.receiver.set_light_color(bytes(3))
        self.block = bytes.fromhex("02 E6 71 AD 02 04 00 01 54")
        with self.assertRaises(ValueError):
            self.receiver.set_light_color(bytes(3))
        self.assertEqual(self.writes, [])

    def test_incomplete_effect_write_restores_off_and_can_be_retried(self):
        self.block = self.block[:7] + bytes.fromhex("00 55")
        original_block = self.block
        original = self.receiver.lighting()
        selected = replace(original, mode=LightMode.FIXED, rgb=bytes.fromhex("123456"))

        def short_write(handle, *, data=None, length=0, timeout_ms):
            if data and data[1] == 7 and data[3:5] == bytes.fromhex("00 a0"):
                raise RuntimeError("Incomplete HID write")
            return self.transfer(handle, data=data, length=length, timeout_ms=timeout_ms)

        with patch("mousebattery.winhid.transfer", side_effect=short_write):
            with self.assertRaisesRegex(RuntimeError, "Incomplete HID write"):
                self.receiver.set_lighting(original, selected)
        self.assertEqual(self.block, original_block)
        self.receiver.set_lighting(original, selected)
        self.assertEqual(self.receiver.lighting(), selected)

    def test_brightness_changes_only_level_and_checksum_in_a_multicolor_effect(self):
        self.block = bytes.fromhex("04 E6 71 AD 02 04 47 01 54")
        for level in (1, 10, 6):
            current = self.receiver.lighting()
            selected = replace(current, brightness=level)
            self.receiver.set_lighting(current, selected)
            self.assertEqual(self.receiver.lighting(), selected)
            self.assertEqual(self.block[:6], bytes.fromhex("04 E6 71 AD 02") + bytes([level - 1]))
            self.assertEqual(self.block[7:], bytes.fromhex("01 54"))

    def test_stale_brightness_and_unconfirmed_write(self):
        original = self.receiver.lighting()
        external = replace(original, brightness=8)
        self.receiver.set_lighting(original, external)
        with self.assertRaisesRegex(LightingUnavailable, "lighting_changed"):
            self.receiver.set_lighting(original, replace(original, brightness=2))
        self.assertEqual(len(self.writes), 1)
        self.ignored_addresses.add(0xa0)
        with self.assertRaisesRegex(ValueError, "read-back"):
            self.receiver.set_lighting(external, replace(external, brightness=2))
        self.assertEqual(self.receiver.lighting(), external)

    def test_color_edit_preserves_nonstandard_brightness_byte(self):
        self.block = bytes.fromhex("02 E6 71 AD 02 FF 4E 01 54")
        self.assertEqual(self.receiver.lighting().brightness, 10)
        self.receiver.set_light_color(bytes.fromhex("112233"))
        self.assertEqual(self.block[5], 255)
