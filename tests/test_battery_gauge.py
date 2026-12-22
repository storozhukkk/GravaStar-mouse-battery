import unittest

from mousebattery.battery import BatteryGauge, Reading, voltage_percent
from mousebattery.gravastar import battery_level, request


class BatteryGaugeTest(unittest.TestCase):
    def test_higher_wireless_readings_after_sleep_recover_at_the_display_rate(self):
        gauge = BatteryGauge()
        gauge.observe(Reading(10, False, 3480), "M1", 0)
        gauge.pause()
        sample = Reading(35, False, 3760)
        gauge.observe(sample, "M1", 1200)
        self.assertEqual(gauge.percent_at(1229), 10)
        gauge.observe(sample, "M1", 1230)
        self.assertEqual(gauge.percent_at(1230), 10)
        self.assertEqual(gauge.percent_at(1240), 11)
        for now in range(1260, 1531, 30):
            gauge.observe(sample, "M1", now)
        self.assertEqual(gauge.percent_at(1530), 35)

    def test_usb_formats_and_absent_voltage(self):
        def report(payload):
            return battery_level(request(4, bytes.fromhex(payload)))

        self.assertEqual(report("50 00 0f ba"), Reading(80, False, 4026))
        self.assertEqual(report("5f 01 10 1e"), Reading(95, True, 4126))
        for payload in ("50 00", "50 00 ff ff", "50 00 00 01", "00 00 0f ba 01 50"):
            with self.subTest(payload=payload):
                self.assertEqual(report(payload), Reading(80, False))

    def test_voltage_curve_interpolation_and_endpoints(self):
        for mv, expected in ((3000, 0), (3050, 0), (3420, 5), (3450, 8), (3980, 70),
                             (3984, 71), (4026, 82), (4042, 86), (4110, 100), (4130, 100)):
            with self.subTest(millivolts=mv):
                self.assertEqual(voltage_percent(mv, False), expected)
        self.assertEqual(voltage_percent(4130, True), 99)

    def test_refresh_does_not_speed_up_discharge_or_bank_idle_time(self):
        gauge = BatteryGauge()
        gauge.observe(Reading(95, True, 4130), "M1", 0)
        gauge.observe(Reading(70, False, 3984), "M1", 300)
        for t in range(301, 310):
            gauge.observe(Reading(70, False, 3984), "M1", t)
            self.assertEqual(gauge.percent_at(t), 99)
        self.assertFalse(gauge.charging)
        self.assertEqual(gauge.percent_at(310), 98)
        self.assertEqual(gauge.percent_at(400), 89)
        self.assertEqual(gauge.percent_at(750), 71)

    def test_slow_charge_near_full_and_confirmed_full(self):
        gauge = BatteryGauge()
        gauge.observe(Reading(85, False, 4040), "M1", 0)
        gauge.observe(Reading(95, True, 4130), "M1", 1)
        self.assertEqual(gauge.percent_at(60), 85)
        self.assertEqual(gauge.percent_at(61), 86)
        self.assertEqual(gauge.percent_at(1000), 99)
        for i in range(8):
            gauge.observe(Reading(100, True, 4130), "M1", 1000 + i * 30)
            self.assertEqual(gauge.percent_at(1000 + i * 30), 100 if i == 7 else 99)

    def test_high_voltage_on_first_wireless_report_cannot_raise_the_display(self):
        gauge = BatteryGauge()
        gauge.observe(Reading(70, False, 3980), "M1", 0)
        gauge.observe(Reading(95, True, 4130), "M1", 5)
        gauge.observe(Reading(100, False, 4110), "M1", 18)
        self.assertEqual(gauge.percent_at(18), 71)
        self.assertFalse(gauge.charging)

    def test_low_battery_and_processed_percent_take_effect_immediately(self):
        gauge = BatteryGauge()
        gauge.observe(Reading(95, True, 4130), "M1", 0)
        for t, level in enumerate((10, 5, 0), start=1):
            gauge.observe(Reading(level, False, 3500), "M1", t)
            self.assertEqual(gauge.percent_at(t), level)
        gauge.observe(Reading(68, False), "M1", 4)
        self.assertEqual(gauge.percent_at(4), 68)

    def test_sleep_reconnection_and_switching_to_a_different_mouse(self):
        gauge = BatteryGauge()
        gauge.observe(Reading(95, True, 4130), "A", 0)
        gauge.observe(Reading(70, False, 3984), "A", 1)
        self.assertEqual(gauge.percent_at(11), 98)
        gauge.pause()
        gauge.observe(Reading(70, False, 3984), "A", 120)
        self.assertEqual(gauge.percent_at(120), 98)
        gauge.observe(Reading(70, False, 3984), "A", 2000)
        self.assertEqual(gauge.percent_at(2000), 71)
        gauge.observe(Reading(30, False, 3720), "B", 2001)
        self.assertEqual(gauge.percent_at(2001), 30)
