"""Battery monitoring and receiver settings for the GravaStar Mercury M1."""

from contextlib import suppress
from dataclasses import dataclass, replace
from enum import IntEnum
import secrets
import time

from . import winhid
from .battery import Reading


DEVICE_NAME = "GravaStar Mercury M1"
LIGHT_ADDRESS = 0xA0
MAX_BRIGHTNESS = 10
DPI_STEP = 50
MAX_DPI = 26000
DPI_STAGE_COUNT_ADDRESS = 2
DPI_VALUES_ADDRESS = 12


@dataclass(frozen=True)
class DpiStage:
    index: int
    dpi: int


class LightMode(IntEnum):
    OFF = 0
    RAINBOW = 1
    BREATH = 2
    FIXED = 3
    NEON = 4
    RAINBOW_BREATH = 5
    FIXED_RAINBOW = 6

    @property
    def uses_rgb(self):
        return self in (LightMode.BREATH, LightMode.FIXED)


@dataclass(frozen=True)
class Lighting:
    mode: LightMode
    rgb: bytes
    brightness: int  # Control Hub displays levels 1–10; the mouse stores 0–9.

    def __post_init__(self):
        if not isinstance(self.mode, LightMode) or not isinstance(self.rgb, bytes) or len(self.rgb) != 3:
            raise ValueError("Invalid mouse lighting selection")
        if type(self.brightness) is not int or not 1 <= self.brightness <= MAX_BRIGHTNESS:
            raise ValueError("Invalid lighting brightness")

    @classmethod
    def from_block(cls, block):
        stored_mode = LightMode(block[0])
        return cls(stored_mode if block[7] else LightMode.OFF, block[1:4], min(block[5] + 1, MAX_BRIGHTNESS))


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
    processed = reply[10] == 1
    percent = reply[11] if processed else reply[6]
    if reply[5] < 2 or percent > 100 or reply[7] not in (0, 1):
        raise ValueError("Invalid battery report")
    mv = int.from_bytes(reply[8:10], "big")
    return Reading(percent, bool(reply[7]), mv if not processed and 2500 <= mv <= 4500 else None)


class Receiver:
    def __init__(self):
        self.handle = None
        self.path = None
        self.selected_path = None
        self.mouse_address = None
        self.cable_removed = False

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
        address = online[7:10]
        if address in (bytes(3), b"\xff" * 3):
            address = None
        return ("live" if online[6] else "offline"), address

    def _probe(self, path):
        device = winhid.device_info(path)
        if not device or (device["usage_page"], device["usage"], device["input_length"],
                          device["output_length"]) != ("FF02", "0002", 17, 17):
            return "missing", None
        handle = winhid.open_file(path, 0xC0000000, 3, None, 3, 0x40000000, None)
        if handle == winhid.INVALID:
            raise winhid.C.WinError(winhid.C.get_last_error())
        self.handle, self.path = handle, path
        identity = self.exchange(1, secrets.token_bytes(4) + bytes(4))
        if identity[10:12] != bytes((0x12, 1)):
            return "unsupported", None
        return self._online_state()

    def _select_receiver(self, candidates, *, address, read_battery=False):
        preferred = self.path or self.selected_path
        candidates = sorted(candidates, key=lambda path: (winhid.path_kind(path) != "wired", path != preferred))
        states = set()
        replacements = []
        selected_present = False
        for path in candidates:
            try:
                if path == self.path:
                    state, found_address = self._online_state()
                else:
                    self.close()
                    state, found_address = self._probe(path)
                if state in ("live", "offline") and address is not None:
                    if found_address == address:
                        # Keep this mouse even if it sleeps or the battery read fails.
                        selected_present = True
                    else:
                        if found_address is not None:
                            replacements.append(path)
                        state = "unavailable" if found_address is None else "missing"
                if state == "live":
                    reading = battery_level(self.exchange(4)) if read_battery else None
                    self.selected_path, self.mouse_address = path, found_address
                    return state, reading
            except (OSError, ValueError, RuntimeError):
                state = "unavailable"
            if path == self.selected_path and state == "unavailable":
                selected_present = True
            self.close()
            states.add(state)
        self.close()  # The selected device may have disappeared between polls.
        if read_battery and replacements and not selected_present:
            # Only the monitor can follow a different mouse. Retry its verified
            # receiver paths after checking every interface for the original.
            return self._select_receiver(replacements, address=None, read_battery=True)
        state = next((s for s in ("offline", "unavailable", "unsupported") if s in states), "missing")
        return state, None

    def bind_settings(self, monitor):
        if monitor.selected_path is None:
            # The menu can open before the monitor's first poll. Keep the
            # identity, but leave ownership of long-lived handles to the monitor.
            try:
                state, _ = monitor.poll()
            finally:
                monitor.close()
            if state != "live":
                raise SettingUnavailable(state)
        self.selected_path, self.mouse_address = monitor.selected_path, monitor.mouse_address

    def connection_state(self):
        # Once selected, a settings session can only address this open HID handle.
        if self.handle is not None:
            state, address = self._online_state()
            if state == "live" and self.mouse_address is not None and address != self.mouse_address:
                return "unavailable"
            return state
        paths = [p for p in winhid.target_paths() if winhid.path_kind(p) != "wired"]
        if self.mouse_address is None and self.selected_path is not None:
            paths = [p for p in paths if p == self.selected_path]
        state, _ = self._select_receiver(paths, address=self.mouse_address)
        return state

    def poll(self):
        # A cable can appear even while the current receiver is still responding.
        paths = winhid.target_paths()
        self.cable_removed = (self.selected_path is not None and winhid.path_kind(self.selected_path) == "wired"
                              and self.selected_path not in paths)
        state, reading = self._select_receiver(paths, address=self.mouse_address, read_battery=True)
        if reading is not None:
            self.cable_removed = False
        return state, reading

    def _read_config(self, address, length):
        reply = self._exchange_report(request(8, address=address, read_length=length))
        return reply[6:6 + length]

    def _write_config(self, address, block):
        if self.mouse_address is not None:
            state = self.connection_state()
            if state != "live":
                raise SettingUnavailable(state)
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
        if (len(block) != 9 or sum(block[:7]) % 256 != 0x55 or sum(block[7:]) % 256 != 0x55
                or block[7] not in (0, 1)):
            raise ValueError("Invalid lighting configuration")
        return block

    def lighting(self):
        return Lighting.from_block(self._lighting_block())

    def _write_lighting_part(self, address, payload, expected):
        self._write_config(address, payload)
        if self._lighting_block() != expected:
            raise ValueError("Lighting read-back did not match the requested setting")

    def set_lighting(self, original, selected):
        block = self._lighting_block()
        current = Lighting.from_block(block)
        if current == selected:
            return
        if current != original:
            raise LightingUnavailable("lighting_changed")
        if selected.mode == LightMode.OFF:
            flag = bytes((0, 0x55))
            self._write_lighting_part(LIGHT_ADDRESS + 7, flag, block[:7] + flag)
            return

        rgb = selected.rgb if selected.mode.uses_rgb else current.rgb
        brightness = block[5] if selected.brightness == current.brightness else selected.brightness - 1
        data = bytes([selected.mode]) + rgb + bytes((block[4], brightness))
        params = data + bytes([(0x55 - sum(data)) & 0xFF])
        flag = bytes((1, 0x54))
        switched_on = block[7] == 0
        try:
            # Control Hub enables the lights before sending the selected effect.
            if switched_on:
                self._write_lighting_part(LIGHT_ADDRESS + 7, flag, block[:7] + flag)
            if params != block[:7]:
                self._write_lighting_part(LIGHT_ADDRESS, params, params + flag)
        except (OSError, RuntimeError, ValueError, SettingUnavailable):
            # Restore Off only if this mouse still reports exactly the intermediate state.
            if switched_on:
                with suppress(OSError, RuntimeError, ValueError, SettingUnavailable):
                    if self._lighting_block() == block[:7] + flag:
                        self._write_lighting_part(LIGHT_ADDRESS + 7, block[7:], block)
            raise

    def light_color(self):
        current = self.lighting()
        if not current.mode.uses_rgb:
            raise LightingUnavailable("single_color_mode")
        return current.rgb

    def set_light_color(self, rgb):
        current = self.lighting()
        if not current.mode.uses_rgb:
            raise LightingUnavailable("single_color_mode")
        self.set_lighting(current, replace(current, rgb=rgb))


class SettingUnavailable(Exception):
    """A device setting cannot currently be edited."""


class LightingUnavailable(SettingUnavailable):
    """The device state or lighting effect prevents the requested lighting edit."""
