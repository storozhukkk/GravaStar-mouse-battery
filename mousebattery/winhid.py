"""Windows HID enumeration and bounded I/O for the GravaStar mouse and receiver."""

import ctypes as C
from ctypes import wintypes as W


class GUID(C.Structure):
    _fields_ = [("Data1", W.DWORD), ("Data2", W.WORD), ("Data3", W.WORD), ("Data4", W.BYTE * 8)]


class INTERFACE(C.Structure):
    _fields_ = [("cbSize", W.DWORD), ("guid", GUID), ("flags", W.DWORD), ("reserved", C.c_size_t)]


class ATTRIBUTES(C.Structure):
    _fields_ = [("Size", W.DWORD), ("VendorID", W.WORD), ("ProductID", W.WORD), ("VersionNumber", W.WORD)]


class CAPS(C.Structure):
    _fields_ = [(n, W.WORD) for n in ("Usage", "UsagePage", "InputLength", "OutputLength", "FeatureLength")]
    _fields_ += [("Reserved", W.WORD * 17)]
    _fields_ += [(n, W.WORD) for n in (
        "LinkNodes", "InputButtons", "InputValues", "InputData", "OutputButtons", "OutputValues", "OutputData",
        "FeatureButtons", "FeatureValues", "FeatureData")]


class OVERLAPPED(C.Structure):
    _fields_ = [("Internal", C.c_size_t), ("InternalHigh", C.c_size_t),
                ("Offset", W.DWORD), ("OffsetHigh", W.DWORD), ("hEvent", W.HANDLE)]


def bind(dll, name, result, *args):
    fn = getattr(dll, name)
    fn.restype, fn.argtypes = result, args
    return fn


kernel = C.WinDLL("kernel32", use_last_error=True)
setup = C.WinDLL("setupapi", use_last_error=True)
hid = C.WinDLL("hid", use_last_error=True)
P = C.POINTER
get_guid = bind(hid, "HidD_GetHidGuid", None, P(GUID))
get_set = bind(setup, "SetupDiGetClassDevsW", W.HANDLE, P(GUID), W.LPCWSTR, W.HWND, W.DWORD)
enum_interface = bind(setup, "SetupDiEnumDeviceInterfaces", W.BOOL, W.HANDLE, C.c_void_p, P(GUID), W.DWORD, P(INTERFACE))
get_detail = bind(setup, "SetupDiGetDeviceInterfaceDetailW", W.BOOL, W.HANDLE, P(INTERFACE), C.c_void_p, W.DWORD, P(W.DWORD), C.c_void_p)
destroy_set = bind(setup, "SetupDiDestroyDeviceInfoList", W.BOOL, W.HANDLE)
open_file = bind(kernel, "CreateFileW", W.HANDLE, W.LPCWSTR, W.DWORD, W.DWORD, C.c_void_p, W.DWORD, W.DWORD, W.HANDLE)
close = bind(kernel, "CloseHandle", W.BOOL, W.HANDLE)
get_attributes = bind(hid, "HidD_GetAttributes", W.BOOLEAN, W.HANDLE, P(ATTRIBUTES))
get_product = bind(hid, "HidD_GetProductString", W.BOOLEAN, W.HANDLE, C.c_void_p, W.ULONG)
get_preparsed = bind(hid, "HidD_GetPreparsedData", W.BOOLEAN, W.HANDLE, P(C.c_void_p))
free_preparsed = bind(hid, "HidD_FreePreparsedData", W.BOOLEAN, C.c_void_p)
get_caps = bind(hid, "HidP_GetCaps", W.LONG, C.c_void_p, P(CAPS))
flush = bind(hid, "HidD_FlushQueue", W.BOOLEAN, W.HANDLE)
create_event = bind(kernel, "CreateEventW", W.HANDLE, C.c_void_p, W.BOOL, W.BOOL, W.LPCWSTR)
read_file = bind(kernel, "ReadFile", W.BOOL, W.HANDLE, C.c_void_p, W.DWORD, P(W.DWORD), P(OVERLAPPED))
write_file = bind(kernel, "WriteFile", W.BOOL, W.HANDLE, C.c_void_p, W.DWORD, P(W.DWORD), P(OVERLAPPED))
wait = bind(kernel, "WaitForSingleObject", W.DWORD, W.HANDLE, W.DWORD)
get_result = bind(kernel, "GetOverlappedResult", W.BOOL, W.HANDLE, P(OVERLAPPED), P(W.DWORD), W.BOOL)
cancel = bind(kernel, "CancelIoEx", W.BOOL, W.HANDLE, P(OVERLAPPED))
INVALID = C.c_void_p(-1).value
TARGETS = {(0x3554, 0xF548): "mouse", (0x3554, 0xF549): "wired"}


def device_info(path):
    handle = open_file(path, 0, 3, None, 3, 0, None)
    if handle == INVALID:
        raise C.WinError(C.get_last_error())
    try:
        attrs = ATTRIBUTES()
        attrs.Size = C.sizeof(attrs)
        if not get_attributes(handle, C.byref(attrs)):
            raise C.WinError(C.get_last_error())
        if (attrs.VendorID, attrs.ProductID) not in TARGETS:
            return None
        product = C.create_unicode_buffer(256)
        get_product(handle, product, C.sizeof(product))
        pp = C.c_void_p()
        if not get_preparsed(handle, C.byref(pp)):
            raise C.WinError(C.get_last_error())
        try:
            caps = CAPS()
            if get_caps(pp, C.byref(caps)) != 0x00110000:
                raise RuntimeError("HidP_GetCaps failed")
        finally:
            free_preparsed(pp)
        return dict(path=path, kind=TARGETS[(attrs.VendorID, attrs.ProductID)],
                    vid=f"{attrs.VendorID:04X}", pid=f"{attrs.ProductID:04X}", name=product.value,
                    usage_page=f"{caps.UsagePage:04X}", usage=f"{caps.Usage:04X}",
                    input_length=caps.InputLength, output_length=caps.OutputLength,
                    feature_length=caps.FeatureLength)
    finally:
        close(handle)


def path_kind(path):
    path = path.lower()
    for (vid, pid), kind in TARGETS.items():
        if f"vid_{vid:04x}&pid_{pid:04x}" in path:
            return kind
    return None


def target_paths():
    guid = GUID()
    get_guid(C.byref(guid))
    devices = get_set(C.byref(guid), None, None, 0x12)
    if devices == INVALID:
        raise C.WinError(C.get_last_error())
    found = []
    try:
        i = 0
        while True:
            item = INTERFACE()
            item.cbSize = C.sizeof(item)
            if not enum_interface(devices, None, C.byref(guid), i, C.byref(item)):
                if C.get_last_error() == 259:
                    break
                raise C.WinError(C.get_last_error())
            i += 1
            needed = W.DWORD()
            get_detail(devices, C.byref(item), None, 0, C.byref(needed), None)
            if not needed.value:
                raise C.WinError(C.get_last_error())
            detail = C.create_string_buffer(needed.value)
            C.cast(detail, P(W.DWORD))[0] = 8 if C.sizeof(C.c_void_p) == 8 else 6
            if not get_detail(devices, C.byref(item), detail, needed, None, None):
                raise C.WinError(C.get_last_error())
            path = C.wstring_at(C.addressof(detail) + 4)
            if path_kind(path) is not None:
                found.append(path)
        return found
    finally:
        destroy_set(devices)


def enumerate_targets():
    return [info for path in target_paths() if (info := device_info(path))]


def transfer(handle, data=None, length=0, timeout_ms=1500):
    """Overlapped I/O with cancellation completed before buffers are released."""
    writing = data is not None
    buffer = C.create_string_buffer(data, len(data)) if writing else C.create_string_buffer(length)
    event = create_event(None, True, False, None)
    if not event:
        raise C.WinError(C.get_last_error())
    ov = OVERLAPPED()
    ov.hEvent = event
    count = W.DWORD()
    try:
        fn = write_file if writing else read_file
        ok = fn(handle, buffer, len(buffer), C.byref(count), C.byref(ov))
        if not ok:
            error = C.get_last_error()
            if error != 997:
                raise C.WinError(error)
            outcome = wait(event, timeout_ms)
            if outcome != 0:
                cancel(handle, C.byref(ov))
                get_result(handle, C.byref(ov), C.byref(count), True)
                if outcome == 258:
                    raise TimeoutError("HID I/O timed out")
                raise RuntimeError(f"WaitForSingleObject returned {outcome}")
        if not get_result(handle, C.byref(ov), C.byref(count), False):
            raise C.WinError(C.get_last_error())
        if writing and count.value != len(data):
            raise RuntimeError("Incomplete HID write")
        return count.value if writing else buffer.raw[:count.value]
    finally:
        close(event)
