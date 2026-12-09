"""Device-specific XPAD Consumer Mute detector (not suppressor)."""
import ctypes
import logging
import time
import sys
from pathlib import Path
from ctypes import wintypes as w

LOG = Path(__file__).with_name("xpad_raw_input.log")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s",
                    handlers=[logging.FileHandler(LOG, encoding="utf-8"),
                              logging.StreamHandler(sys.stdout)])

USER32 = ctypes.WinDLL("user32", use_last_error=True)
KERNEL32 = ctypes.WinDLL("kernel32", use_last_error=True)
KERNEL32.GetModuleHandleW.argtypes = [w.LPCWSTR]
KERNEL32.GetModuleHandleW.restype = w.HMODULE
LRESULT = ctypes.c_ssize_t
WM_INPUT = 0x00FF
WM_DESTROY = 0x0002
RID_INPUT = 0x10000003
RIDI_DEVICENAME = 0x20000007
RIDEV_INPUTSINK = 0x00000100
RIM_TYPEHID = 2

class RAWINPUTDEVICE(ctypes.Structure):
    _fields_ = [("usUsagePage", w.USHORT), ("usUsage", w.USHORT),
                ("dwFlags", w.DWORD), ("hwndTarget", w.HWND)]

class RAWINPUTHEADER(ctypes.Structure):
    _fields_ = [("dwType", w.DWORD), ("dwSize", w.DWORD),
                ("hDevice", w.HANDLE), ("wParam", w.WPARAM)]

WNDPROC = ctypes.WINFUNCTYPE(LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM)

class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", w.UINT), ("lpfnWndProc", WNDPROC),
                ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                ("hInstance", w.HINSTANCE), ("hIcon", w.HANDLE),
                ("hCursor", w.HANDLE), ("hbrBackground", w.HANDLE),
                ("lpszMenuName", w.LPCWSTR), ("lpszClassName", w.LPCWSTR)]

USER32.DefWindowProcW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
USER32.DefWindowProcW.restype = LRESULT
USER32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
USER32.RegisterClassW.restype = w.ATOM
USER32.CreateWindowExW.argtypes = [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD,
                                  ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                  w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID]
USER32.CreateWindowExW.restype = w.HWND
USER32.RegisterRawInputDevices.argtypes = [ctypes.POINTER(RAWINPUTDEVICE), w.UINT, w.UINT]
USER32.RegisterRawInputDevices.restype = w.BOOL
USER32.GetRawInputData.argtypes = [w.HANDLE, w.UINT, w.LPVOID,
                                  ctypes.POINTER(w.UINT), w.UINT]
USER32.GetRawInputData.restype = w.UINT
USER32.GetRawInputDeviceInfoW.argtypes = [w.HANDLE, w.UINT, w.LPVOID,
                                         ctypes.POINTER(w.UINT)]
USER32.GetRawInputDeviceInfoW.restype = w.UINT
USER32.PeekMessageW.argtypes = [ctypes.POINTER(w.MSG), w.HWND, w.UINT, w.UINT, w.UINT]
USER32.PeekMessageW.restype = w.BOOL
USER32.DestroyWindow.argtypes = [w.HWND]
USER32.DestroyWindow.restype = w.BOOL

device_cache = {}
_on_press = None
_stop = None
pressed = False
last_press = 0.0

def device_path(handle):
    key = int(handle or 0)
    if key in device_cache:
        return device_cache[key]
    length = w.UINT(0)
    USER32.GetRawInputDeviceInfoW(handle, RIDI_DEVICENAME, None, ctypes.byref(length))
    if not length.value or length.value > 8192:
        return ""
    buffer = ctypes.create_unicode_buffer(length.value + 1)
    result = USER32.GetRawInputDeviceInfoW(handle, RIDI_DEVICENAME,
                                           ctypes.cast(buffer, w.LPVOID),
                                           ctypes.byref(length))
    path = buffer.value if result != 0xFFFFFFFF else ""
    device_cache[key] = path
    return path

@WNDPROC
def window_proc(hwnd, msg, wp, lp):
    if msg == WM_INPUT:
        size = w.UINT(0)
        header_size = ctypes.sizeof(RAWINPUTHEADER)
        if USER32.GetRawInputData(w.HANDLE(lp), RID_INPUT, None,
                                  ctypes.byref(size), header_size) == 0 and 0 < size.value <= 65536:
            buffer = ctypes.create_string_buffer(size.value)
            got = USER32.GetRawInputData(w.HANDLE(lp), RID_INPUT,
                                         ctypes.cast(buffer, w.LPVOID),
                                         ctypes.byref(size), header_size)
            if got != 0xFFFFFFFF and got >= header_size + 8:
                header = RAWINPUTHEADER.from_buffer_copy(buffer.raw)
                if header.dwType == RIM_TYPEHID:
                    path = device_path(header.hDevice)
                    name = path.upper()
                    if ("VID_3710" in name and "PID_2507" in name
                            and "COL05" in name):
                        offset = header_size
                        report_size = int.from_bytes(buffer.raw[offset:offset+4], "little")
                        count = int.from_bytes(buffer.raw[offset+4:offset+8], "little")
                        start = offset + 8
                        if 0 < report_size <= 128 and 0 < count <= 64:
                            for i in range(count):
                                report = buffer.raw[start+i*report_size:start+(i+1)*report_size]
                                if len(report) != report_size:
                                    continue
        
                                global pressed, last_press
                                if report == bytes((0x04, 0xE2, 0x00)):
                                    if not pressed and time.monotonic()-last_press >= 0.20:
                                        last_press = time.monotonic()
                                        pressed = True
                                        logging.info("XPAD_RAW_MUTE_PRESS")
                                        if _on_press:
                                            try:
                                                _on_press()
                                            except Exception:
                                                logging.exception("XPAD_RAW_MUTE_CALLBACK_FAILED")
                                elif report == bytes((0x04, 0x00, 0x00)):
                                    pressed = False
        return USER32.DefWindowProcW(hwnd, msg, wp, lp)
    if msg == WM_DESTROY:
        USER32.PostQuitMessage(0)
        return 0
    return USER32.DefWindowProcW(hwnd, msg, wp, lp)

def run(on_press,stop_event):
    global _on_press, _stop
    _on_press, _stop = on_press, stop_event
    hinstance = KERNEL32.GetModuleHandleW(None)
    cls = WNDCLASSW()
    cls.lpfnWndProc = window_proc
    cls.hInstance = hinstance
    cls.lpszClassName = "XPADSpotifyRawProbe"
    atom = USER32.RegisterClassW(ctypes.byref(cls))
    if not atom:
        raise ctypes.WinError(ctypes.get_last_error())
    hwnd = USER32.CreateWindowExW(0, cls.lpszClassName, "XPAD input probe", 0,
                                 0, 0, 0, 0, None, None, hinstance, None)
    if not hwnd:
        raise ctypes.WinError(ctypes.get_last_error())
    rid = RAWINPUTDEVICE(0x0C, 0x01, RIDEV_INPUTSINK, hwnd)
    if not USER32.RegisterRawInputDevices(ctypes.byref(rid), 1,
                                          ctypes.sizeof(rid)):
        raise ctypes.WinError(ctypes.get_last_error())
    logging.info("XPAD_RAW_LISTENER_READY")
    msg = w.MSG()
    while not stop_event.is_set():
        while USER32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
            USER32.TranslateMessage(ctypes.byref(msg))
            USER32.DispatchMessageW(ctypes.byref(msg))
        stop_event.wait(0.01)
    USER32.DestroyWindow(hwnd)
