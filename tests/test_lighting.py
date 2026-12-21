import unittest
from unittest.mock import patch

from mousebattery.gravastar import LightingUnavailable, Receiver


class LightingTest(unittest.TestCase):
    def setUp(self):
        self.receiver = Receiver()
        # Lighting block captured from the Mercury M1, including the enable flag.
        self.block = bytes.fromhex("02 E6 71 AD 02 04 49 01 54")
        self.writes = []
        self.accept_writes = True
        self.state = patch.object(self.receiver, "connection_state", return_value="live").start()
        patch("mousebattery.winhid.flush", return_value=True).start()
        patch("mousebattery.winhid.transfer", side_effect=self.transfer).start()
        self.addCleanup(patch.stopall)

    def transfer(self, handle, *, data=None, length=0, timeout_ms):
        if data is None:
            return self.reply
        self.assertEqual(len(data), 17)
        self.assertEqual(sum(data) & 255, 0x55)
        self.assertEqual(data[:1] + data[2:5], bytes.fromhex("08 00 00 A0"))
        response = bytearray(data)
        if data[1] == 8:
            self.assertEqual(data[5], 9)
            response[6:15] = self.block
        else:
            self.assertEqual((data[1], data[5]), (7, 7))
            self.writes.append(data[6:13])
            if self.accept_writes:
                self.block = data[6:13] + self.block[7:]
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
        self.accept_writes = False
        with self.assertRaises(ValueError):
            self.receiver.set_light_color(bytes(3))

    def test_no_write_for_existing_color_or_unavailable_mouse(self):
        self.receiver.set_light_color(bytes.fromhex("e671ad"))
        for state in ["missing", "offline", "unsupported"]:
            self.state.return_value = state
            with self.assertRaises(LightingUnavailable):
                self.receiver.set_light_color(bytes(3))
        self.assertEqual(self.writes, [])

    def test_invalid_block_and_incompatible_effect(self):
        self.block = bytes.fromhex("01 E6 71 AD 02 04 4A 01 54")
        with self.assertRaises(LightingUnavailable):
            self.receiver.set_light_color(bytes(3))
        self.block = bytes.fromhex("02 E6 71 AD 02 04 00 01 54")
        with self.assertRaises(ValueError):
            self.receiver.set_light_color(bytes(3))
        self.assertEqual(self.writes, [])
