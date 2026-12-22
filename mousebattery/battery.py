"""Convert Mercury M1 battery telemetry to a stable percentage for display."""

from bisect import bisect_right
from dataclasses import dataclass


@dataclass(frozen=True)
class Reading:
    percent: int
    charging: bool
    millivolts: int | None = None


# GravaStar Control Hub's voltage curve, in 5% increments from empty to full.
VOLTAGE_CURVE = (
    3050, 3420, 3480, 3540, 3600, 3660, 3720, 3760, 3800, 3840, 3880,
    3920, 3940, 3960, 3980, 4000, 4020, 4040, 4060, 4080, 4110,
)


def voltage_percent(millivolts, charging):
    upper = bisect_right(VOLTAGE_CURVE, millivolts)
    ceiling = 99 if charging else 100
    if upper == 0:
        return 0
    if upper == len(VOLTAGE_CURVE):
        return ceiling
    low, high = VOLTAGE_CURVE[upper - 1:upper + 1]
    fraction = (millivolts - low) / (high - low)
    return min(ceiling, 5 * (upper - 1) + int(5 * fraction + 0.5))


class BatteryGauge:
    def __init__(self):
        self.level = 0
        self.target = 0
        self.charging = False
        self.device = None
        self.last_sample = None
        self.last_step = None
        self.full_reports = 0
        self.above_since = None

    def pause(self):
        # Keep the last estimate, but don't count time spent asleep as discharge.
        self.last_step = None
        self.full_reports = 0
        self.above_since = None

    def observe(self, sample, device, now):
        if sample.millivolts is None:
            # Some firmware provides its own final percentage without a voltage.
            self.level = sample.percent
            self.charging = sample.charging
            self.last_sample = None
            self.pause()
            return

        target = voltage_percent(sample.millivolts, sample.charging)
        if self.last_sample is None or device != self.device or now - self.last_sample >= 1800:
            self.level = target
            self.last_step = now
            self.full_reports = 0
            self.above_since = None
        else:
            self.percent_at(now)
            if self.last_step is None or self.charging != sample.charging:
                self.last_step = now

        self.device = device
        self.last_sample = now
        self.target = target
        self.charging = sample.charging
        if sample.charging and sample.percent == 100:
            self.full_reports = min(8, self.full_reports + 1)
            if self.full_reports == 8:
                self.level = 100
        else:
            self.full_reports = 0
            if not sample.charging and sample.percent <= 15:
                # Preserve immediate low-battery warnings, including empty.
                self.level = min(self.level, sample.percent)
                self.target = min(self.target, sample.percent)

        # Charging can take place between observations. Require fresh readings
        # spanning a normal poll interval before raising a wireless estimate.
        if sample.charging or self.target <= self.level:
            self.above_since = None
        elif self.above_since is None:
            self.above_since = now

    def percent_at(self, now):
        while self.last_step is not None:
            if not self.charging:
                if self.target <= self.level:
                    self.above_since = None
                rising = self.above_since is not None and self.last_sample - self.above_since >= 30
                goal, direction, seconds = self.target, 1 if rising else -1, 10
            elif self.level >= 85 and self.target >= 95:
                goal, direction, seconds = 99, 1, 60
            else:
                # Control Hub leaves ten points of headroom on the rising voltage.
                goal, direction, seconds = min(85, self.target - 10), 1, 10
            if (goal - self.level) * direction <= 0:
                self.last_step = now
                break
            if now - self.last_step < seconds:
                break
            self.level += direction
            self.last_step += seconds
        return self.level
