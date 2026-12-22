import unittest
from unittest.mock import patch

from mousebattery.gravastar import Reading, Receiver, request


class ReceiverTest(unittest.TestCase):
    def test_poll_uses_new_status_and_battery(self):
        receiver = Receiver()
        receiver.handle = 42
        receiver.path = "receiver"
        queue = [request(3, b"\x00"), request(4, bytes([99, 1]))]

        def flush(handle):
            self.assertEqual(handle, receiver.handle)
            queue.clear()
            return True

        def transfer(handle, *, data=None, length=0, timeout_ms):
            if data is None:
                return queue.pop(0)
            if data[1] == 3:
                queue.append(request(3, b"\x01"))
                # An earlier battery response is still waiting when the app
                # moves from querying status to querying the level.
                queue.append(request(4, bytes([82, 1])))
            else:
                self.assertEqual(data[1], 4)
                queue.append(request(4, bytes([55, 0])))
            return len(data)

        with (patch("mousebattery.winhid.target_paths", return_value=[receiver.path]),
              patch("mousebattery.winhid.flush", side_effect=flush),
              patch("mousebattery.winhid.transfer", side_effect=transfer)):
            self.assertEqual(receiver.poll(), ("live", Reading(55, False)))

    def test_poll_detects_charging_change_at_same_percentage(self):
        receiver = Receiver()
        receiver.handle = 42
        receiver.path = "receiver"
        online = request(3, b"\x01")
        usb_reads = iter((
            online, request(4, bytes([5, 0])),
            online, request(4, bytes([5, 1])),
        ))

        def transfer(handle, *, data=None, length=0, timeout_ms):
            return len(data) if data is not None else next(usb_reads)

        with patch("mousebattery.gravastar.winhid") as hid:
            hid.target_paths.return_value = [receiver.path]
            hid.flush.return_value = True
            hid.transfer.side_effect = transfer
            self.assertEqual(receiver.poll(), ("live", Reading(5, False)))
            self.assertEqual(receiver.poll(), ("live", Reading(5, True)))

    def test_flush_failure_does_not_send_request(self):
        receiver = Receiver()
        receiver.handle = 42
        with patch("mousebattery.winhid.flush", return_value=False), patch("mousebattery.winhid.transfer") as transfer:
            with self.assertRaises(OSError):
                receiver.exchange(3)
        transfer.assert_not_called()
