"""Battery and lighting for the 3554:F548 receiver tested with the Mercury M1."""

from dataclasses import dataclass
import secrets
import time

from . import winhid


DEVICE_NAME = "GravaStar Mercury M1"
LIGHT_ADDRESS = 0xA0
DPI_STEP = 50
MAX_DPI = 26000
DPI_STAGE_COUNT_ADDRESS = 2
DPI_VALUES_ADDRESS = 12


@dataclass(frozen=True)
class Reading:
    percent: int
    charging: bool


@dataclass(frozen=True)
class DpiStage:
    index: int
    dpi: int


def valid_dpi(value):
    return type(value) is int and DPI_STEP <= value <= MAX_DPI and value % DPI_STEP == 0


def request(command, payload=b"", *, address=0, read_length=None):
    frame = bytearray(17)
    frame[0], frame[1] = 8, command
    frame[3:5] = address.to_bytes(2, "big")
    frame[5] = len(payload) if read_length is None else read_length
    frame[6:6 + len(payload)] = payload
    frame[-1] = (0x55 - sum(frame)) & 0xFF
    return bytes(frame)


def decode_reply(frame, sent):
    if (len(frame) != 17 or frame[:2] != sent[:2] or frame == sent
            or frame[2] != 0 or sum(frame) % 256 != 0x55):
        return None
    return frame


def battery_level(reply):
    # Both encodings occur in GravaStar Control Hub. The receiver tested
    # locally uses byte 6 for the level and reports its voltage in bytes 8–9.
    percent = reply[11] if reply[10] == 1 else reply[6]
    if reply[5] < 2 or percent > 100 or reply[7] not in (0, 1):
        raise ValueError("Invalid battery report")
    return Reading(percent, bool(reply[7]))


class Receiver:
    def __init__(self):
        self.handle = None
        self.path = None
        self.preferred_path = None

    def close(self):
        if self.handle is not None:
            winhid.close(self.handle)
            self.handle = None
            self.path = None

    def exchange(self, command, payload=b""):
        return self._exchange_report(request(command, payload))

    def _exchange_report(self, sent):
        # Each open HID handle also queues replies to the widget's other handle.
        # Discard those before sending, while the caller owns the device lock.
        if not winhid.flush(self.handle):
            raise winhid.C.WinError(winhid.C.get_last_error())
        winhid.transfer(self.handle, data=sent, timeout_ms=1000)
        deadline = time.monotonic() + 1.2
        while (remaining := deadline - time.monotonic()) > 0:
            raw = winhid.transfer(self.handle, length=17, timeout_ms=max(1, int(remaining * 1000)))
            if sent[1] == 7 and raw == sent:
                return raw  # Some receivers echo writes. Read-back verifies the result.
            if sent[1] in (7, 8) and raw[3:6] != sent[3:6]:
                continue
            if decode_reply(raw, sent) is not None:
                return raw
        raise TimeoutError("No matching reply")

    def _online_state(self):
        online = self.exchange(3)
        if online[5] < 1 or online[6] not in (0, 1):
            raise ValueError("Invalid online report")
        return "live" if online[6] else "offline"

    def _probe(self, path):
        device = winhid.device_info(path)
        if not device or (device["usage_page"], device["usage"], device["input_length"],
                          device["output_length"]) != ("FF02", "0002", 17, 17):
            return "missing"
        handle = winhid.open_file(path, 0xC0000000, 3, None, 3, 0x40000000, None)
        if handle == winhid.INVALID:
            raise winhid.C.WinError(winhid.C.get_last_error())
        self.handle, self.path = handle, path
        identity = self.exchange(1, secrets.token_bytes(4) + bytes(4))
        if identity[10:12] != bytes((0x12, 1)):
            return "unsupported"
        return self._online_state()

    def _select_receiver(self, *, read_battery=False, previous_path=None, previous_state=None):
        candidates = sorted(winhid.target_paths(), key=lambda path: path != self.preferred_path)
        states = set()
        for path in candidates:
            if path == previous_path:
                states.add(previous_state)
                continue
            try:
                state = self._probe(path)
                if state == "live":
                    reading = battery_level(self.exchange(4)) if read_battery else None
                    return state, reading
            except (OSError, ValueError, RuntimeError):
                state = "unavailable"
            self.close()
            states.add(state)
        state = next((s for s in ("offline", "unavailable", "unsupported") if s in states), "missing")
        return state, None

    def connection_state(self):
        # Once selected, a settings session can only address this open HID handle.
        if self.handle is not None:
            return self._online_state()
        state, _ = self._select_receiver()
        return state

    def poll(self):
        if self.handle is None:
            return self._select_receiver(read_battery=True)
        try:
            state = self._online_state()
            if state == "live":
                return state, battery_level(self.exchange(4))
        except (OSError, ValueError, RuntimeError):
            state = "unavailable"
        previous_path = self.path
        self.close()
        # Only the battery monitor can switch to another receiver during use.
        return self._select_receiver(read_battery=True, previous_path=previous_path, previous_state=state)

    def _read_config(self, address, length):
        reply = self._exchange_report(request(8, address=address, read_length=length))
        return reply[6:6 + length]

    def _write_config(self, address, block):
        try:
            self._exchange_report(request(7, block, address=address))
        except TimeoutError:
            pass  # Both callers read back the setting even if the acknowledgement was lost.

    def dpi_stage(self):
        state = self.connection_state()
        if state != "live":
            raise SettingUnavailable(state)
        # Control Hub stores the number of enabled stages and the zero-based active
        # index as two independently checked pairs, followed by a separate DPI table.
        count, count_check, index, index_check = self._read_config(DPI_STAGE_COUNT_ADDRESS, 4)
        if ((count + count_check) & 255 != 0x55 or (index + index_check) & 255 != 0x55
                or not 0 <= index < count <= 8):
            raise ValueError("Invalid DPI stage")
        block = self._read_config(DPI_VALUES_ADDRESS + 4 * index, 4)
        x, y, flags, _ = block
        if (sum(block) & 255 != 0x55 or x != y or flags & 0x33
                or flags >> 4 != flags & 0x0f):
            raise ValueError("Unexpected DPI data for Mercury M1")
        dpi = (1 + x + ((flags >> 2 & 3) << 8)) * DPI_STEP
        if dpi > MAX_DPI:
            raise ValueError("DPI outside sensor range")
        return DpiStage(index, dpi)

    def set_dpi(self, original, dpi):
        if not valid_dpi(dpi):
            raise ValueError("Invalid DPI")
        if self.dpi_stage() != original:
            raise SettingUnavailable("dpi_changed")
        if original.dpi == dpi:
            return
        # PAW3395 uses the same 10-bit count for X and Y, split across three bytes.
        high, low = divmod(dpi // DPI_STEP - 1, 256)
        data = bytes((low, low, (high << 6) | (high << 2)))
        block = data + bytes(((0x55 - sum(data)) & 255,))
        address = DPI_VALUES_ADDRESS + 4 * original.index
        self._write_config(address, block)
        if self._read_config(address, 4) != block:
            raise ValueError("DPI read-back did not match the requested value")

    def _lighting_block(self):
        state = self.connection_state()
        if state != "live":
            raise LightingUnavailable(state)
        block = self._read_config(LIGHT_ADDRESS, 9)
        if sum(block[:7]) % 256 != 0x55 or sum(block[7:]) % 256 != 0x55:
            raise ValueError("Invalid lighting configuration")
        if block[7] != 1 or block[0] not in (2, 3):
            raise LightingUnavailable("single_color_mode")
        return block[:7]

    def light_color(self):
        return self._lighting_block()[1:4]

    def set_light_color(self, rgb):
        if not isinstance(rgb, bytes) or len(rgb) != 3:
            raise ValueError("Expected three RGB bytes")
        block = self._lighting_block()
        if rgb == block[1:4]:
            return
        # Control Hub writes mode, RGB, speed, brightness and their checksum.
        data = block[:1] + rgb + block[4:6]
        updated = data + bytes([(0x55 - sum(data)) & 0xFF])
        self._write_config(LIGHT_ADDRESS, updated)
        if self._lighting_block() != updated:
            raise ValueError("Lighting read-back did not match the requested color")


class SettingUnavailable(Exception):
    """A device setting cannot currently be edited."""


class LightingUnavailable(SettingUnavailable):
    """The device state or lighting effect prevents choosing a single color."""
